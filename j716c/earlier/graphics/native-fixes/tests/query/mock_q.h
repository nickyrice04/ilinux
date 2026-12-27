/* Stand-ins for what the extracted query-buffer functions touch. MODELS, not the driver:
 * - libagx_copy_query_gl on M5: d1c183b2c39 agx_state.c 11672-11679 rejects the batch, agx_batch.c 1805-1815 drops
 *   it; elsewhere the model follows d1c src/asahi/libagx/query.cl 116-137 and counts unaligned stores.
 * - agx_get_query_result_inner / is_query_busy (d1c agx_query.c 244 and 467): wait syncs the writers; without
 *   wait a busy query returns false and, when asked to, submits its active writers. Timer values stay raw.
 * - tc_buffer_write: the CPU write (u_default_buffer_subdata; on M5 agx_stage_buffer_write keeps it on the CPU).
 * Stores outside [0, width0) are counted; they land in a guard area so the test can see them. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MIN2(a, b) ((a) < (b) ? (a) : (b))
#define MAX2(a, b) ((a) > (b) ? (a) : (b))
static inline uint64_t u_uintN_max(unsigned n) { return n >= 64 ? UINT64_MAX : (UINT64_C(1) << n) - 1; }
static inline int64_t u_intN_max(unsigned n) { return (int64_t)(u_uintN_max(n) >> 1); }
static inline int64_t u_intN_min(unsigned n) { return -u_intN_max(n) - 1; }

enum pipe_texture_target { PIPE_BUFFER, PIPE_TEXTURE_2D };
enum pipe_query_flags { PIPE_QUERY_WAIT = (1 << 0), PIPE_QUERY_PARTIAL = (1 << 1) };
enum pipe_query_value_type { PIPE_QUERY_TYPE_I32, PIPE_QUERY_TYPE_U32, PIPE_QUERY_TYPE_I64, PIPE_QUERY_TYPE_U64 };
enum pipe_query_type {
   PIPE_QUERY_OCCLUSION_COUNTER, PIPE_QUERY_OCCLUSION_PREDICATE, PIPE_QUERY_OCCLUSION_PREDICATE_CONSERVATIVE,
   PIPE_QUERY_TIMESTAMP, PIPE_QUERY_TIME_ELAPSED, PIPE_QUERY_PRIMITIVES_GENERATED,
   PIPE_QUERY_SO_OVERFLOW_PREDICATE, PIPE_QUERY_SO_OVERFLOW_ANY_PREDICATE,
};
union pipe_query_result { bool b; uint32_t u32; uint64_t u64; };
struct pipe_query { int unused; };
struct pipe_screen { int chip; };
struct pipe_resource { enum pipe_texture_target target; unsigned width0; uint8_t *data; unsigned alloc; };
struct pipe_context { struct pipe_screen *screen; };

enum agx_chip { AGX_CHIP_G13G, AGX_CHIP_G14G, AGX_CHIP_G17G, AGX_CHIP_G17S, AGX_CHIP_G17C, AGX_CHIP_G17D };
static inline bool agx_chip_g17_m5(enum agx_chip c)
{
   return c == AGX_CHIP_G17G || c == AGX_CHIP_G17S || c == AGX_CHIP_G17C || c == AGX_CHIP_G17D;
}
struct agx_device { enum agx_chip chip; };
static struct agx_device g_dev;
static inline struct agx_device *agx_device(struct pipe_screen *s) { g_dev.chip = (enum agx_chip)s->chip; return &g_dev; }

struct agx_batch { int rejected; };
struct agx_context { struct pipe_context base; struct agx_batch batch; };
static inline struct agx_context *agx_context(struct pipe_context *p) { return (struct agx_context *)p; }
struct agx_query {
   struct pipe_query base;
   enum pipe_query_type type;
   struct { uint64_t gpu; void *cpu; } ptr;
   /* model state */
   uint64_t value;
   bool busy;
   int waits, submits, flushes;
};
struct agx_resource { struct pipe_resource b; };
static inline struct agx_resource *agx_resource(struct pipe_resource *r) { return (struct agx_resource *)r; }
static inline struct agx_batch *agx_get_compute_batch(struct agx_context *c) { return &c->batch; }
static inline void agx_batch_init_state(struct agx_batch *b) { (void)b; }
static inline void agx_dirty_all(struct agx_context *c) { (void)c; }
static inline void agx_batch_writes_range(struct agx_batch *b, struct agx_resource *r, unsigned o, unsigned s)
{ (void)b; (void)r; (void)o; (void)s; }
static inline uint64_t agx_map_gpu(struct agx_resource *r) { return (uint64_t)(uintptr_t)r->b.data; }
struct agx_grid { unsigned x, y, z; };
static inline struct agx_grid agx_1d(unsigned x) { return (struct agx_grid){x, 1, 1}; }
enum agx_barrier { AGX_BARRIER_ALL = 1 };
static inline const char *util_str_query_type(enum pipe_query_type t, bool s) { (void)t; (void)s; return "query"; }

static int g_kernel, g_cpu_writes, g_oob;
static struct agx_query *g_query;   /* the query the model kernel copies from */
static struct pipe_resource *g_res;

static void flush_query_writers(struct agx_context *ctx, struct agx_query *q, const char *why)
{ (void)ctx; (void)why; q->flushes++; }

static bool is_query_busy(struct agx_context *ctx, struct agx_query *q, bool submit)
{
   (void)ctx;
   if (q->busy && submit) q->submits++;
   return q->busy;
}

static int g_unaligned;   /* kernel stores at an address not aligned to their size */

/* One store into the destination: counts attempts outside [0, width0) and lets the bytes land in the guard
 * area after width0 (but never outside the host allocation), so a test can see them. */
static void model_store(uint64_t addr, const void *src, unsigned size)
{
   const uint64_t base = (uintptr_t)g_res->data;
   const uint64_t off = addr - base;
   if (addr < base || off > g_res->width0 || size > g_res->width0 - off) g_oob++;
   if (addr >= base && off <= g_res->alloc && size <= g_res->alloc - off) memcpy(g_res->data + off, src, size);
}

static void tc_buffer_write(struct pipe_context *pipe, struct pipe_resource *buf, unsigned offset, unsigned size,
                            const void *data)
{
   (void)pipe;
   g_cpu_writes++;
   model_store((uintptr_t)buf->data + offset, data, size);
}

enum query_copy_type { QUERY_COPY_NORMAL, QUERY_COPY_BOOL32, QUERY_COPY_BOOL64, QUERY_COPY_TIMESTAMP, QUERY_COPY_TIME_ELAPSED };
static enum query_copy_type orig_classify_query_type(enum pipe_query_type type);

static bool agx_get_query_result_inner(struct pipe_context *pctx, struct pipe_query *pq, bool wait, bool submit,
                                       union pipe_query_result *v)
{
   struct agx_query *q = (struct agx_query *)pq;
   if (wait) {
      q->waits++;
      q->busy = false;                  /* sync_query_writers: the writers finished */
   } else if (is_query_busy(agx_context(pctx), q, submit)) {
      return false;
   }
   enum query_copy_type t = orig_classify_query_type(q->type);
   v->u64 = (t == QUERY_COPY_BOOL32) ? ((uint32_t)q->value != 0) : (t == QUERY_COPY_BOOL64) ? (q->value != 0) : q->value;
   return true;
}

static void libagx_copy_query_gl(struct agx_batch *b, struct agx_grid g, enum agx_barrier bar, uint64_t src,
                                 uint64_t dst, enum pipe_query_value_type type, unsigned bool_size)
{
   (void)g; (void)bar; (void)src;
   g_kernel++;
   if (agx_chip_g17_m5(g_dev.chip)) {   /* not admitted on M5: batch rejected, dropped at submit */
      b->rejected = 1;
      return;
   }
   /* d1c183b2c39 src/asahi/libagx/query.cl 116-137 */
   uint64_t v = g_query->value;
   if (bool_size == 4) v = (uint32_t)v;
   if (bool_size) v = v != 0;
   unsigned size = type <= PIPE_QUERY_TYPE_U32 ? 4 : 8;
   if (type == PIPE_QUERY_TYPE_U32) v = MIN2(v, u_uintN_max(32));                              /* convert_uint_sat */
   else if (type == PIPE_QUERY_TYPE_I32) v = (uint32_t)MAX2(MIN2((int64_t)v, u_intN_max(32)), u_intN_min(32)); /* convert_int_sat */
   if (dst & (size - 1)) g_unaligned++;
   model_store(dst, &v, size);
}
