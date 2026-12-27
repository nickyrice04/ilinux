/* Minimal stand-ins for the Gallium and asahi types that asahi_clear_buffer() and u_default_clear_buffer()
 * touch. The GPU fill is a MODEL of the installed driver's decision, not the driver:
 *   d1c183b2c39 src/gallium/drivers/asahi/agx_state.c 11670-11678 (agx_launch_precomp, M5 branch): a libagx
 *   program that agx_m5_precomp_admitted() (11319-11339) does not list -> agx_native_descriptor_reject_batch();
 *   agx_batch.c 1807/1902: the rejected batch is dropped at submit, nothing reaches the GPU.
 * Off M5 the model performs the fill the kernel would do, so routing and data can be compared. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MIN2(a, b) ((a) < (b) ? (a) : (b))
#define unlikely(x) (x)

enum { PIPE_MAP_READ = 1u << 0, PIPE_MAP_WRITE = 1u << 1, PIPE_MAP_DISCARD_RANGE = 1u << 8,
       PIPE_MAP_DISCARD_WHOLE_RESOURCE = 1u << 12 };
struct pipe_box { int x, y, z, width, height, depth; };
static inline void u_box_1d(unsigned x, unsigned w, struct pipe_box *box)
{
   memset(box, 0, sizeof *box);
   box->x = (int)x; box->width = (int)w; box->height = 1; box->depth = 1;
}
struct pipe_resource { unsigned width0; uint8_t *data; };
struct pipe_transfer { struct pipe_resource *resource; unsigned usage; struct pipe_box box; };
struct pipe_screen { int chip; };
struct pipe_context {
   struct pipe_screen *screen;
   void *(*buffer_map)(struct pipe_context *, struct pipe_resource *, unsigned level, unsigned usage,
                       const struct pipe_box *, struct pipe_transfer **);
   void (*buffer_unmap)(struct pipe_context *, struct pipe_transfer *);
};
static inline void pipe_buffer_unmap(struct pipe_context *pipe, struct pipe_transfer *t) { pipe->buffer_unmap(pipe, t); }
union pipe_color_union { float f[4]; int i[4]; unsigned int ui[4]; };
static inline bool util_is_aligned(uintptr_t n, uintptr_t a) { return (n & (a - 1)) == 0; }
static inline bool util_is_power_of_two_nonzero(unsigned v) { return v && !(v & (v - 1)); }

/* agx_chip_g17_m5(): AGX3C encoding with HAL300 compute (src/aurora/lib/agx_chip.h), i.e. G17G, G17S, G17C, G17D */
enum agx_chip { AGX_CHIP_G13G, AGX_CHIP_G14G, AGX_CHIP_G17G, AGX_CHIP_G17S, AGX_CHIP_G17C, AGX_CHIP_G17D };
static inline bool agx_chip_g17_m5(enum agx_chip c)
{
   return c == AGX_CHIP_G17G || c == AGX_CHIP_G17S || c == AGX_CHIP_G17C || c == AGX_CHIP_G17D;
}
struct agx_device { enum agx_chip chip; };
static struct agx_device g_dev;
static inline struct agx_device *agx_device(struct pipe_screen *s) { g_dev.chip = (enum agx_chip)s->chip; return &g_dev; }

struct agx_batch { int rejected; };
struct agx_context { struct agx_batch batch; };
static struct agx_context g_ctx;
struct agx_resource { struct pipe_resource b; };
static inline struct agx_context *agx_context(struct pipe_context *p) { (void)p; return &g_ctx; }
static inline struct agx_batch *agx_get_compute_batch(struct agx_context *c) { return &c->batch; }
static inline void agx_batch_init_state(struct agx_batch *b) { (void)b; }
static inline struct agx_resource *agx_resource(struct pipe_resource *r) { return (struct agx_resource *)r; }
static inline void agx_batch_writes_range(struct agx_batch *b, struct agx_resource *r, unsigned o, unsigned s)
{ (void)b; (void)r; (void)o; (void)s; }
static inline uint64_t agx_map_gpu(struct agx_resource *r) { return (uint64_t)(uintptr_t)r->b.data; }
struct agx_grid { unsigned x, y, z; };
static inline struct agx_grid agx_1d(unsigned x) { return (struct agx_grid){x, 1, 1}; }
static inline struct agx_grid agx_2d(unsigned x, unsigned y) { return (struct agx_grid){x, y, 1}; }
enum agx_barrier { AGX_BARRIER_ALL = 1 };

static int g_gpu_fills, g_cpu_maps;
static unsigned g_last_usage;

static void model_precomp_fill(struct agx_batch *b, uint64_t addr, unsigned count, const uint32_t *v, unsigned nv)
{
   g_gpu_fills++;
   if (agx_chip_g17_m5(g_dev.chip)) {   /* not admitted on M5: batch rejected, dropped at submit */
      b->rejected = 1;
      return;
   }
   uint8_t *p = (uint8_t *)(uintptr_t)addr;
   for (unsigned i = 0; i < count; i++) memcpy(p + (size_t)i * nv * 4, v, nv * 4);
}
static void libagx_fill_uint4(struct agx_batch *b, struct agx_grid g, enum agx_barrier bar, uint64_t addr,
                              unsigned stride, uint32_t c0, uint32_t c1, uint32_t c2, uint32_t c3)
{
   (void)bar; assert(stride == 16);
   const uint32_t v[4] = {c0, c1, c2, c3};
   model_precomp_fill(b, addr, g.x * g.y * g.z, v, 4);
}
static void libagx_fill(struct agx_batch *b, struct agx_grid g, enum agx_barrier bar, uint64_t addr, uint32_t c0)
{
   (void)bar;
   model_precomp_fill(b, addr, g.x * g.y * g.z, &c0, 1);
}
void u_default_clear_buffer(struct pipe_context *pipe, struct pipe_resource *resource, unsigned offset,
                            unsigned size, const void *clear_value, int clear_value_size);
