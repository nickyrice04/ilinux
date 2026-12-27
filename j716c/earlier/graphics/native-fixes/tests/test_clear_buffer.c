/* CPU-only fixture for patches/0001: runs the verbatim asahi_clear_buffer() from the installed revision
 * (clear_orig) and from the patch (clear_patched), and the verbatim u_default_clear_buffer(), on host memory.
 * Case 1 is the failing data from glmatrix `copies` on G17C (native GL, 2026-12-21 09:08 and 09:16):
 * 256 words src[i] = 0x9E3779B9 * (i + 1), glClearBufferSubData(GL_R32UI, offset 256, size 512, 0xA5C3E10F),
 * observed on the GPU: clear_buffer_bad_words 128. */
#include "mock.h"
#include "gen.c"

static void *mock_map(struct pipe_context *p, struct pipe_resource *r, unsigned level, unsigned usage,
                      const struct pipe_box *box, struct pipe_transfer **out)
{
   static struct pipe_transfer t;
   (void)p; (void)level;
   t.resource = r; t.usage = usage; t.box = *box;
   *out = &t;
   g_cpu_maps++;
   g_last_usage = usage;
   return r->data + box->x;
}
static void mock_unmap(struct pipe_context *p, struct pipe_transfer *t) { (void)p; (void)t; }

typedef void (*clear_fn)(struct pipe_context *, struct pipe_resource *, unsigned, unsigned, const void *, int);

struct outcome { unsigned bad_words, bad_bytes; int gpu_fills, cpu_maps, rejected; unsigned usage; };

static const char *chip_name(enum agx_chip c)
{
   static const char *n[] = {"G13G", "G14G", "G17G", "G17S", "G17C", "G17D"};
   return n[c];
}

static struct outcome run(clear_fn fn, enum agx_chip chip, unsigned width, unsigned offset, unsigned size,
                          const uint8_t *val, int vsize)
{
   uint8_t *buf = aligned_alloc(64, (width + 63) / 64 * 64), *ref = malloc(width);
   for (unsigned i = 0; i < width / 4; i++) {
      uint32_t w = 0x9E3779B9u * (i + 1);
      memcpy(buf + 4 * i, &w, 4);
   }
   for (unsigned i = width / 4 * 4; i < width; i++) buf[i] = (uint8_t)(0x5A ^ i);
   memcpy(ref, buf, width);
   for (unsigned off = 0; off < size; off++) ref[offset + off] = val[off % (unsigned)vsize];   /* independent reference */

   struct pipe_screen screen = {.chip = chip};
   struct pipe_context pipe = {.screen = &screen, .buffer_map = mock_map, .buffer_unmap = mock_unmap};
   struct pipe_resource res = {.width0 = width, .data = buf};
   g_dev.chip = chip; g_ctx.batch.rejected = 0; g_gpu_fills = g_cpu_maps = 0; g_last_usage = 0;
   fn(&pipe, &res, offset, size, val, vsize);

   struct outcome o = {0, 0, g_gpu_fills, g_cpu_maps, g_ctx.batch.rejected, g_last_usage};
   for (unsigned i = 0; i < width; i++) o.bad_bytes += buf[i] != ref[i];
   for (unsigned i = 0; i < width / 4; i++) o.bad_words += memcmp(buf + 4 * i, ref + 4 * i, 4) != 0;
   free(buf); free(ref);
   return o;
}

static int failures;
static void expect(bool ok, const char *what)
{
   if (!ok) { failures++; printf("FAIL: %s\n", what); }
}

int main(void)
{
   /* 1: the failing data */
   const uint32_t pat = 0xA5C3E10Fu;
   uint8_t val[16];
   memcpy(val, &pat, 4);
   struct outcome o = run(clear_orig, AGX_CHIP_G17C, 1024, 256, 512, val, 4);
   printf("{\"case\":\"copies-failing-data\",\"code\":\"d1c183b2c39\",\"chip\":\"G17C\",\"bad_words\":%u,\"gpu_fills\":%d,\"batch_rejected\":%d,\"cpu_maps\":%d}\n",
          o.bad_words, o.gpu_fills, o.rejected, o.cpu_maps);
   expect(o.bad_words == 128 && o.rejected == 1 && o.cpu_maps == 0, "original code on G17C reproduces 128 unwritten words");
   o = run(clear_patched, AGX_CHIP_G17C, 1024, 256, 512, val, 4);
   printf("{\"case\":\"copies-failing-data\",\"code\":\"patched\",\"chip\":\"G17C\",\"bad_words\":%u,\"gpu_fills\":%d,\"batch_rejected\":%d,\"cpu_maps\":%d,\"map_usage\":\"0x%x\"}\n",
          o.bad_words, o.gpu_fills, o.rejected, o.cpu_maps, o.usage);
   expect(o.bad_words == 0 && o.gpu_fills == 0 && o.cpu_maps == 1 && o.usage == (PIPE_MAP_WRITE | PIPE_MAP_DISCARD_RANGE),
          "patched code on G17C clears words 64..191 on the CPU with WRITE|DISCARD_RANGE");
   o = run(clear_patched, AGX_CHIP_G14G, 1024, 256, 512, val, 4);
   printf("{\"case\":\"copies-failing-data\",\"code\":\"patched\",\"chip\":\"G14G\",\"bad_words\":%u,\"gpu_fills\":%d,\"cpu_maps\":%d}\n",
          o.bad_words, o.gpu_fills, o.cpu_maps);
   expect(o.bad_words == 0 && o.gpu_fills == 1 && o.cpu_maps == 0, "patched code off M5 keeps the GPU fill");

   /* 2: sweep of value sizes, alignments and sizes on every modelled chip */
   static const int vsizes[] = {1, 2, 3, 4, 8, 12, 16};
   static const unsigned offs[] = {0, 3, 4, 16, 256};
   static const unsigned sizes[] = {7, 16, 64, 512, 1020};
   int cases = 0, orig_lost = 0, routing_changed_off_m5 = 0, patched_bad = 0, patched_gpu_on_m5 = 0;
   for (int c = AGX_CHIP_G13G; c <= AGX_CHIP_G17D; c++)
      for (unsigned vi = 0; vi < sizeof vsizes / sizeof *vsizes; vi++)
         for (unsigned oi = 0; oi < sizeof offs / sizeof *offs; oi++)
            for (unsigned si = 0; si < sizeof sizes / sizeof *sizes; si++) {
               unsigned off = offs[oi], size = sizes[si];
               if (off + size > 1280) continue;
               for (int k = 0; k < 16; k++) val[k] = (uint8_t)(0xC1 + 17 * k);
               struct outcome a = run(clear_orig, (enum agx_chip)c, 1280, off, size, val, vsizes[vi]);
               struct outcome b = run(clear_patched, (enum agx_chip)c, 1280, off, size, val, vsizes[vi]);
               cases++;
               orig_lost += a.bad_bytes != 0;
               patched_bad += b.bad_bytes != 0;
               if (agx_chip_g17_m5((enum agx_chip)c)) patched_gpu_on_m5 += b.gpu_fills != 0;
               else routing_changed_off_m5 += a.gpu_fills != b.gpu_fills || a.cpu_maps != b.cpu_maps;
            }
   /* whole-buffer clear: the CPU path asks for DISCARD_WHOLE_RESOURCE */
   memcpy(val, &pat, 4);
   o = run(clear_patched, AGX_CHIP_G17C, 1024, 0, 1024, val, 4);
   expect(o.bad_words == 0 && o.usage == (PIPE_MAP_WRITE | PIPE_MAP_DISCARD_WHOLE_RESOURCE), "whole-buffer clear on G17C");
   printf("{\"case\":\"sweep\",\"clears\":%d,\"original_lost_data\":%d,\"patched_wrong\":%d,\"patched_gpu_fill_on_m5\":%d,\"routing_changed_off_m5\":%d}\n",
          cases, orig_lost, patched_bad, patched_gpu_on_m5, routing_changed_off_m5);
   expect(patched_bad == 0, "patched code writes the exact bytes in every case");
   expect(patched_gpu_on_m5 == 0, "patched code never launches the fill kernel on M5");
   expect(routing_changed_off_m5 == 0, "patched code routes exactly as before off M5");
   expect(orig_lost > 0, "the model of the original code loses data on M5 (the fixture can see the bug)");
   printf("%s: %d failed expectations (%s)\n", failures ? "FAIL" : "PASS", failures, chip_name(AGX_CHIP_G17C));
   return failures ? 1 : 0;
}
