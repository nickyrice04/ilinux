# Query buffer objects on M5: source-based recommendation

Update (task_39beadc0fec3, same day): this recommendation is now `patches/0002-asahi-query-buffer-results-on-the-CPU-on-M5.patch`
(`patched/agx_query.c`). The patch adds the M5 condition below, plus two 6ef90e98042 guards (unaligned
destination to the CPU path, nothing written outside the destination). It is EXPERIMENTAL: CPU fixture
`tests/query/` and the compile check `tests/compile_test.sh` only, no GPU run. See README.md for the results. The text
below is the original recommendation, kept as written.

Failing data: glmatrix `queries_sync` on G17C native GL (2026-12-21 09:08 and 09:16): an occlusion query that
counts exactly 800 samples, read with glGetQueryObjectuiv into a bound GL_QUERY_BUFFER (ARB_query_buffer_object),
leaves 0 in the buffer (`samples_via_query_buffer: 0`); the same query read on the CPU returns 800. Driver log:
"asahi: precompiled compute program has no proven native descriptor encoding on G17C", then "asahi: dropping work:
batch 1 used state with no proven native encoding on G17C; nothing was submitted". No GL error.

Decision chain at the installed revision d1c183b2c39:
1. `src/gallium/drivers/asahi/agx_query.c:692` `agx_get_query_result_resource()` first tries the GPU copy.
2. `agx_query.c:654-689` `agx_get_query_result_resource_gpu()` returns false only for availability
   (`index < 0`) and timer queries; for occlusion it records `libagx_copy_query_gl()` on a compute batch.
3. `src/gallium/drivers/asahi/agx_state.c:11672-11679` `agx_launch_precomp()` (11502), M5 branch: the program is not in
   `agx_m5_precomp_admitted()` (11319-11339: tessellation and geometry prefix kernels only), so
   `agx_native_descriptor_reject_batch(batch, "precompiled compute program")` marks the batch rejected.
4. `src/gallium/drivers/asahi/agx_batch.c:1807` / `1902`: the rejected batch is dropped at submit.

Upstream status: unchanged at 6ef90e98042 and origin/aurora-wip 5c1919ef6b2 (same admission list; 6ef only adds
the AVD video-decode kernels). 6ef did improve the GPU path elsewhere (CPU path for availability and no-wait
queries, unaligned offsets, query reader tracking: `src/gallium/drivers/aurora/agx_query.c:925-968`), but on M5
the wait path still reaches the rejected kernel.

Recommendation: the same narrow shape as patches/0001. At the top of `agx_get_query_result_resource_gpu()`:

```c
   /* M5 does not admit libagx_copy_query_gl (agx_m5_precomp_admitted): the batch
    * would be rejected and dropped at submit. Use the CPU path below. */
   if (agx_chip_g17_m5(agx_device(ctx->base.screen)->chip))
      return false;
```

The CPU path it falls back to (`agx_get_query_result_resource_cpu`, agx_query.c:623-651) already serves
availability and timer queries on every chip, M5 included: it waits only with PIPE_QUERY_WAIT, writes nothing
when the result is unavailable (the ARB_query_buffer_object rule 6ef had to add to the GPU path), clamps to the
32-bit types and writes with `tc_buffer_write`. Cost: a CPU wait for the query's batch instead of a GPU-side
copy, i.e. a stall where applications use QBOs to avoid one.

Why it is not prepared as a patch here: it changes when the query's batch is flushed and waited on (the GPU path
records a reader; the CPU path calls `agx_get_query_result_inner(..., wait)`), and a threaded-context interaction
(`tc_buffer_write` from inside the driver callback) should be checked on the hardware with piglit
`arb_query_buffer_object-qbo` before relying on it. The buffer-clear fallback has no such ordering change: it maps
the buffer synchronously, the path unaligned clears already use on M5.
