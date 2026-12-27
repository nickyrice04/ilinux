/* Query results written into a buffer (ARB_query_buffer_object, pipe_context::get_query_result_resource) through
 * the installed d1c183b2c39 agx_get_query_result_resource ("orig") and the patched one, verbatim from
 * orig-d1c/agx_query.c and patched/agx_query.c (gen_q.c, made by extract_q.py). The driver around them is
 * modelled in mock_q.h. EXPERIMENTAL: a CPU model, not the GPU.
 *
 * expect() is the oracle, written from the GL rules and d1c's own clamps, not from either version: the result in
 * the requested type at offset, every other byte untouched, nothing at all for a request outside the buffer.
 * For a no-wait request on an unavailable result ARB_query_buffer_object allows two outcomes: the CPU path
 * leaves the buffer untouched, a GPU copy queued behind the writers stores the final value. Off M5 the GPU copy
 * is the installed behaviour and is accepted; the CPU path (all of M5 after the patch) must leave it untouched. */
#include "mock_q.h"
#include "gen_q.c"

typedef void (*entry_fn)(struct pipe_context *, struct pipe_query *, enum pipe_query_flags,
                         enum pipe_query_value_type, int, struct pipe_resource *, unsigned);

#define W 64u     /* width0 of the destination */
#define GUARD 32u /* host bytes after width0, to see stray stores */
#define FILL 0xA5

struct req {
   enum agx_chip chip;
   enum pipe_query_type type;
   uint64_t value;
   bool busy;
   unsigned flags;
   int rt; /* enum pipe_query_value_type; 4 is deliberately invalid */
   int index;
   unsigned offset;
   enum pipe_texture_target target;
};

struct out {
   uint8_t buf[W + GUARD];
   int kernel, cpu_writes, oob, unaligned, waits, submits, flushes, rejected;
};

static struct out run(entry_fn f, struct req r)
{
   static uint8_t mem[W + GUARD];
   memset(mem, FILL, sizeof mem);
   struct pipe_screen screen = {.chip = r.chip};
   struct agx_context ctx = {.base = {.screen = &screen}};
   struct pipe_resource res = {.target = r.target, .width0 = W, .data = mem, .alloc = W + GUARD};
   struct agx_query q = {.type = r.type, .value = r.value, .busy = r.busy};
   q.ptr.gpu = 0x10000;
   g_kernel = g_cpu_writes = g_oob = g_unaligned = 0;
   g_query = &q;
   g_res = &res;
   g_dev.chip = r.chip;
   f(&ctx.base, &q.base, (enum pipe_query_flags)r.flags, (enum pipe_query_value_type)r.rt, r.index, &res,
     r.offset);
   struct out o;
   memset(&o, 0, sizeof o);
   memcpy(o.buf, mem, sizeof mem);
   o.kernel = g_kernel, o.cpu_writes = g_cpu_writes, o.oob = g_oob, o.unaligned = g_unaligned;
   o.waits = q.waits, o.submits = q.submits, o.flushes = q.flushes, o.rejected = ctx.batch.rejected;
   return o;
}

static unsigned rt_size(int rt) { return rt <= PIPE_QUERY_TYPE_U32 ? 4 : 8; }
static bool is_timer(enum pipe_query_type t) { return t == PIPE_QUERY_TIMESTAMP || t == PIPE_QUERY_TIME_ELAPSED; }

static bool valid(struct req r)
{
   return r.target == PIPE_BUFFER && r.rt >= 0 && r.rt <= PIPE_QUERY_TYPE_U64 && r.offset <= W &&
          rt_size(r.rt) <= W - r.offset;
}

enum { NOTHING, EXACT, EXACT_OR_UNTOUCHED };

/* Fills e with the buffer the application must find; returns NOTHING (e untouched), EXACT, or
 * EXACT_OR_UNTOUCHED for no-wait on an unavailable result. */
static int expect(struct req r, uint8_t *e)
{
   memset(e, FILL, W + GUARD);
   if (!valid(r))
      return NOTHING;
   uint64_t v;
   int x = EXACT;
   if (r.index < 0) {
      v = !r.busy;
   } else {
      if (r.busy && !(r.flags & PIPE_QUERY_WAIT))
         x = EXACT_OR_UNTOUCHED;
      v = r.value;
      if (r.type == PIPE_QUERY_OCCLUSION_PREDICATE || r.type == PIPE_QUERY_OCCLUSION_PREDICATE_CONSERVATIVE)
         v = (uint32_t)v != 0;
      else if (r.type == PIPE_QUERY_SO_OVERFLOW_PREDICATE || r.type == PIPE_QUERY_SO_OVERFLOW_ANY_PREDICATE)
         v = v != 0;
   }
   if (r.rt == PIPE_QUERY_TYPE_U32) {
      v = v > UINT32_MAX ? UINT32_MAX : v;
   } else if (r.rt == PIPE_QUERY_TYPE_I32) {
      int64_t sv = (int64_t)v;
      v = (uint32_t)(int32_t)(sv > INT32_MAX ? INT32_MAX : sv < INT32_MIN ? INT32_MIN : sv);
   }
   memcpy(e + r.offset, &v, rt_size(r.rt)); /* little-endian, like AGX and this host */
   return x;
}

static bool same(const struct out *a, const struct out *b) { return memcmp(a, b, sizeof *a) == 0; }
static bool untouched(const struct out *o)
{
   for (unsigned i = 0; i < W + GUARD; i++)
      if (o->buf[i] != FILL)
         return false;
   return true;
}

/* The buffer is acceptable; strict: an unavailable no-wait result must leave it untouched (the CPU path). */
static bool acceptable(const struct out *o, const uint8_t *e, int x, bool strict)
{
   if (x == EXACT_OR_UNTOUCHED)
      return untouched(o) || (!strict && memcmp(o->buf, e, W + GUARD) == 0);
   return memcmp(o->buf, e, W + GUARD) == 0;
}

static int failures;
static void check(bool ok, const char *what)
{
   if (!ok) {
      failures++;
      printf("  FAIL %s\n", what);
   }
}

static const char *chip_name(enum agx_chip c)
{
   static const char *n[] = {"G13G", "G14G", "G17G", "G17S", "G17C", "G17D"};
   return n[c];
}

/* One named control: orig and patched on the chip, measured against the oracle. */
static void control(const char *name, struct req r)
{
   uint8_t e[W + GUARD];
   int x = expect(r, e);
   bool m5 = agx_chip_g17_m5(r.chip);
   struct out o = run(orig_agx_get_query_result_resource, r);
   struct out p = run(patched_agx_get_query_result_resource, r);
   bool oe = acceptable(&o, e, x, false), pe = acceptable(&p, e, x, m5);
   printf("%-44s %s  orig %-7s kern %d rej %d cpu %d oob %d unal %d | patched %-7s kern %d cpu %d oob %d wait %d "
          "submit %d\n",
          name, chip_name(r.chip), oe ? (untouched(&o) ? "kept" : "exact") : (untouched(&o) ? "LOST" : "WRONG"),
          o.kernel, o.rejected, o.cpu_writes, o.oob, o.unaligned,
          pe ? (untouched(&p) ? "kept" : "exact") : "WRONG", p.kernel, p.cpu_writes, p.oob, p.waits, p.submits);
   check(pe, "patched result differs from the oracle");
   check(p.oob == 0 && p.unaligned == 0 && p.rejected == 0, "patched stored outside the buffer, unaligned, or was rejected");
   if (m5)
      check(p.kernel == 0, "patched launched libagx_copy_query_gl on M5");
}

int main(void)
{
   const struct req base = {.chip = AGX_CHIP_G17C, .type = PIPE_QUERY_OCCLUSION_COUNTER, .value = 800,
                            .flags = PIPE_QUERY_WAIT, .rt = PIPE_QUERY_TYPE_U32, .target = PIPE_BUFFER};
   const enum agx_chip both[] = {AGX_CHIP_G17C, AGX_CHIP_G14G};
   char name[64];
   struct req r;

   printf("== controls (oracle: GL rules; LOST = buffer never written)\n");
   for (unsigned c = 0; c < 2; c++) {
      r = base, r.chip = both[c];
      control("failing data: samples 800 U32 wait idle", r);
      r.busy = true;
      control("waiting: busy U32 wait", r);
      r.flags = 0;
      control("no-wait: busy (must stay untouched)", r);
      r.busy = false;
      control("no-wait: idle (must be written)", r);
      for (int rt = 0; rt <= 3; rt++)
         for (int busy = 0; busy <= 1; busy++) {
            r = base, r.chip = both[c], r.index = -1, r.rt = rt, r.busy = busy, r.flags = 0;
            snprintf(name, sizeof name, "availability rt %d %s", rt, busy ? "busy" : "idle");
            control(name, r);
         }
      for (int rt = 0; rt <= 3; rt++) {
         r = base, r.chip = both[c], r.value = 5000000000ull, r.rt = rt;
         snprintf(name, sizeof name, "clamp: samples 5e9 rt %d", rt);
         control(name, r);
      }
      r = base, r.chip = both[c], r.type = PIPE_QUERY_OCCLUSION_PREDICATE, r.value = 5, r.rt = PIPE_QUERY_TYPE_U64;
      control("bool32 predicate 5 -> 1", r);
      r.value = 0x100000000ull;
      control("bool32 predicate 2^32 -> 0 (low word)", r);
      r.type = PIPE_QUERY_SO_OVERFLOW_PREDICATE;
      control("bool64 predicate 2^32 -> 1", r);
      for (int rt = PIPE_QUERY_TYPE_U32; rt <= PIPE_QUERY_TYPE_U64; rt += 2)
         for (unsigned off = 1; off <= 7; off++) {
            if (off == 4 && rt == PIPE_QUERY_TYPE_U32)
               continue;
            r = base, r.chip = both[c], r.value = 0x0102030405060708ull, r.rt = rt, r.offset = off;
            snprintf(name, sizeof name, "unaligned: rt %d offset %u", rt, off);
            control(name, r);
         }
      const unsigned u32_offs[] = {W - 4, W - 3, W - 1, W, W + 4, 0xFFFFFFFCu};
      const unsigned u64_offs[] = {W - 8, W - 7, W - 4, W};
      for (unsigned i = 0; i < 6; i++) {
         r = base, r.chip = both[c], r.offset = u32_offs[i];
         snprintf(name, sizeof name, "bounds: U32 at %u of %u", r.offset, W);
         control(name, r);
      }
      for (unsigned i = 0; i < 4; i++) {
         r = base, r.chip = both[c], r.rt = PIPE_QUERY_TYPE_U64, r.offset = u64_offs[i];
         snprintf(name, sizeof name, "bounds: U64 at %u of %u", r.offset, W);
         control(name, r);
      }
      r = base, r.chip = both[c], r.index = -1, r.offset = W - 2;
      control("bounds: availability U32 at 62 of 64", r);
      r = base, r.chip = both[c], r.target = PIPE_TEXTURE_2D;
      control("not a buffer", r);
      r = base, r.chip = both[c], r.rt = 4;
      control("invalid result type 4", r);
      r = base, r.chip = both[c], r.type = PIPE_QUERY_TIME_ELAPSED, r.rt = PIPE_QUERY_TYPE_U64;
      control("timer: time elapsed (CPU on every chip)", r);
      r.type = PIPE_QUERY_TIMESTAMP;
      control("timer: timestamp (CPU on every chip)", r);
   }

   /* Sweep: every chip, query kind, value, result type, flag, state, availability index and offset. */
   static const enum agx_chip chips[] = {AGX_CHIP_G13G, AGX_CHIP_G14G, AGX_CHIP_G17G,
                                         AGX_CHIP_G17S, AGX_CHIP_G17C, AGX_CHIP_G17D};
   static const enum pipe_query_type types[] = {
      PIPE_QUERY_OCCLUSION_COUNTER,     PIPE_QUERY_OCCLUSION_PREDICATE, PIPE_QUERY_OCCLUSION_PREDICATE_CONSERVATIVE,
      PIPE_QUERY_PRIMITIVES_GENERATED,  PIPE_QUERY_SO_OVERFLOW_PREDICATE, PIPE_QUERY_SO_OVERFLOW_ANY_PREDICATE,
      PIPE_QUERY_TIMESTAMP,             PIPE_QUERY_TIME_ELAPSED};
   static const uint64_t values[] = {0, 1, 800, 0xFFFFFFFFull, 0x100000000ull, 5000000000ull,
                                     (uint64_t)INT64_MAX, UINT64_MAX};
   static const unsigned offsets[] = {0, 1, 2, 3, 4, 5, 6, 7, 8, W - 8, W - 7, W - 4, W - 3, W - 1, W, W + 4,
                                      0xFFFFFFFCu};
   long n = 0, m5_valid = 0, m5_bad = 0, invalid = 0, invalid_bad = 0, off_same = 0, off_diff = 0,
        off_unal = 0, off_unal_bad = 0, orig_m5_due = 0, orig_m5_lost = 0, orig_oob = 0, orig_unal = 0,
        cross = 0, cross_bad = 0, nowait_busy_m5 = 0, nowait_unsubmitted = 0, off_oracle_bad = 0;

   for (unsigned ci = 0; ci < 6; ci++)
      for (unsigned ti = 0; ti < 8; ti++)
         for (unsigned vi = 0; vi < 8; vi++)
            for (int rt = 0; rt <= 4; rt++)
               for (unsigned flags = 0; flags <= PIPE_QUERY_WAIT; flags++)
                  for (int busy = 0; busy <= 1; busy++)
                     for (int index = -1; index <= 0; index++)
                        for (unsigned oi = 0; oi < sizeof offsets / sizeof offsets[0]; oi++) {
                           r = (struct req){chips[ci], types[ti], values[vi], busy, flags, rt, index, offsets[oi],
                                            PIPE_BUFFER};
                           uint8_t e[W + GUARD];
                           int x = expect(r, e);
                           struct out o = run(orig_agx_get_query_result_resource, r);
                           struct out p = run(patched_agx_get_query_result_resource, r);
                           bool m5 = agx_chip_g17_m5(r.chip), v = valid(r);
                           bool gpu_kind = index >= 0 && !is_timer(r.type);
                           bool aligned = rt <= 4 && (r.offset & (rt_size(rt) - 1)) == 0;
                           n++;
                           if (o.oob)
                              orig_oob++;
                           if (o.unaligned)
                              orig_unal++;
                           if (!v) {
                              invalid++;
                              if (!untouched(&p) || p.kernel || p.cpu_writes || p.oob)
                                 invalid_bad++;
                              continue;
                           }
                           if (m5) {
                              m5_valid++;
                              if (!acceptable(&p, e, x, true) || p.kernel || p.oob || p.rejected)
                                 m5_bad++;
                              if (gpu_kind && x == EXACT) {
                                 orig_m5_due++;
                                 if (memcmp(o.buf, e, sizeof e))
                                    orig_m5_lost++;
                              }
                              if (gpu_kind && busy && !(flags & PIPE_QUERY_WAIT)) {
                                 nowait_busy_m5++;
                                 if (p.submits == 0)
                                    nowait_unsubmitted++;
                              }
                              if (r.chip == AGX_CHIP_G17C && gpu_kind && x == EXACT && aligned) {
                                 struct req g = r;
                                 g.chip = AGX_CHIP_G14G;
                                 struct out k = run(orig_agx_get_query_result_resource, g);
                                 cross++;
                                 if (memcmp(k.buf, p.buf, sizeof k.buf) || k.kernel != 1)
                                    cross_bad++;
                              }
                           } else if (aligned || !gpu_kind) {
                              if (!acceptable(&p, e, x, false))
                                 off_oracle_bad++;
                              if (same(&o, &p))
                                 off_same++;
                              else
                                 off_diff++;
                           } else {
                              off_unal++;
                              if (!acceptable(&p, e, x, true) || p.kernel || p.oob)
                                 off_unal_bad++;
                           }
                        }

   printf("== sweep: %ld requests, each through orig and patched\n", n);
   printf("M5 valid requests: %ld, patched wrong, kernel or rejected: %ld\n", m5_valid, m5_bad);
   printf("M5 requests owed a write: %ld, orig lost: %ld\n", orig_m5_due, orig_m5_lost);
   printf("M5 no-wait while busy: %ld, patched did not submit the writers: %ld\n", nowait_busy_m5,
          nowait_unsubmitted);
   printf("out of range or invalid type: %ld, patched wrote or launched anything: %ld\n", invalid, invalid_bad);
   printf("orig requests that stored outside the buffer: %ld\n", orig_oob);
   printf("off M5, aligned or CPU-only: %ld identical to orig, %ld differ, %ld outside the oracle\n", off_same,
          off_diff, off_oracle_bad);
   printf("off M5, unaligned copies: %ld, patched wrong or kernel: %ld\n", off_unal, off_unal_bad);
   printf("orig requests with an unaligned kernel store: %ld\n", orig_unal);
   printf("values: patched G17C CPU vs orig G14G kernel model, %ld compared, %ld differ\n", cross, cross_bad);

   check(m5_bad == 0 && invalid_bad == 0 && off_diff == 0 && off_unal_bad == 0 && cross_bad == 0 &&
            nowait_unsubmitted == 0 && off_oracle_bad == 0,
         "sweep");
   check(orig_m5_lost > 0, "the failing data did not reproduce with orig");
   printf("%s (%d failures)\n", failures ? "FAIL" : "PASS", failures);
   return failures ? 1 : 0;
}
