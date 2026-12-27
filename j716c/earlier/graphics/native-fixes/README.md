# native-fixes: silent buffer-clear and query-copy failures of native GL on M5 (G17C)

Orca task_b43d9f5dc928, 2026-12-21. Research on the read-only Mesa clone `summit/graphics/dist/mesa` (read with
`git show REV:path`, never checked out or built), a prepared patch, a CPU-only test fixture and a recommendation.
Follow-up task_39beadc0fec3, same day: the query recommendation became patch 0002 with its own fixture. A compile
check of both patches against the installed d1c183b2c39 sources ran in a private tmpfs. Both patches are
EXPERIMENTAL. Nothing was installed, built in the shared tree, run on the GPU or posted upstream.

## The failures (from GRAPHICS-EXT.md, glmatrix on native GL, G17C, 09:08 and 09:16)

| Scene | GL call | Observed | Driver log | GL error |
|---|---|---|---|---|
| `copies` | `glClearBufferSubData(GL_COPY_WRITE_BUFFER, GL_R32UI, 256, 512, GL_RED_INTEGER, GL_UNSIGNED_INT, &0xA5C3E10F)` on 256 words `0x9E3779B9 * (i + 1)` | words 64..191 unchanged (`clear_buffer_bad_words: 128`) | "asahi: precompiled compute program has no proven native descriptor encoding on G17C"; "asahi: dropping work: batch 1 used state with no proven native encoding on G17C; nothing was submitted" | none |
| `queries_sync` | occlusion query (800 samples) read into a `GL_QUERY_BUFFER` | 0 instead of 800 (`samples_via_query_buffer: 0`) | the same two lines | none |

Zink on the same GPU and the CPU reference return the expected data in both scenes.

## Decision chain at the installed revision (d1c183b2c39, mesa-aurora 26.3.0_devel)

Both failures go through the same decision.

1. Entry points:
   - Buffer clear: `src/gallium/drivers/asahi/agx_pipe.c:2938-2975` `asahi_clear_buffer()` (`pctx->clear_buffer`,
     3116). A clear whose value size is a power of two up to 16 bytes and whose offset and size are 16-byte aligned
     records `libagx_fill_uint4()` on a compute batch (2955-2962); 4-byte aligned with a value up to 4 bytes records
     `libagx_fill()` (2963-2969). Everything else calls `u_default_clear_buffer()` (2973), a CPU map-and-fill. The
     failing clear is 16-byte aligned, so it takes the kernel.
   - Query buffer: `src/gallium/drivers/asahi/agx_query.c:692-708` tries `agx_get_query_result_resource_gpu()`
     (654-689) first, which records `libagx_copy_query_gl()` for every query except availability and timers; those
     two use the CPU path `agx_get_query_result_resource_cpu()` (623-651).
2. The decision: `src/gallium/drivers/asahi/agx_state.c:11672-11679`, in `agx_launch_precomp()` (11502). For an M5 chip
   (`agx_chip_g17_m5`: G17G, G17S, G17C, G17D) a precompiled kernel runs only if
   `agx_m5_precomp_admitted()` (11319-11339) lists it. The list holds the tessellation kernels and two
   tessellation-geometry prefix kernels. Fill and query-copy kernels fall to `default: return false`, so the batch
   goes to `agx_native_descriptor_reject_batch(batch, "precompiled compute program")` (agx_state.c:868-886). That
   logs once and sets `batch->native_rejected`.
3. The drop: `src/gallium/drivers/asahi/agx_batch.c:1805-1815`, in `agx_batch_submit()` (1757). A rejected batch
   is marked submitted and cleaned up without reaching the kernel: "dropping work ... nothing was submitted". The
   same check repeats at 1900-1910. Nothing reports the drop through GL, so the application sees an unwritten
   buffer. The comment at agx_state.c:868-874 states this is intended ("the application observes wrong output").
4. The driver already works around the same gap elsewhere: `agx_pipe.c:1373-1375`, in `agx_stage_buffer_write()`
   (1359):
   "G17G copies buffers on the CPU (no precompiled kernels)". That keeps M5 buffer uploads on the CPU. The fill
   and query paths have no such check, which is the gap.

Upstream work (same clone):
- At `6ef90e98042` (candidate, 27.0.0_devel) the admission list is unchanged. The M5 branch
  (`src/gallium/drivers/aurora/agx_state.c:13085-13093`) adds only the AVD video-decode kernels, and
  `asahi_clear_buffer` (`src/gallium/drivers/aurora/agx_pipe.c:3362-3407`) still records the fill kernels.
- `origin/aurora-wip` `5c1919ef6b2` has the same admission list.
- 6ef's query path gained a CPU fallback for availability, no-wait and unaligned cases
  (`agx_query.c:925-968`), but a waiting occlusion query still records the rejected kernel.
- So there is no upstream fix to backport. Both failures are expected to persist at 6ef and wip on M5. This is an
  inference from the source; it was not run.

## Prepared: patches/0001-asahi-clear-buffer-on-the-CPU-on-M5.patch (buffer clear)

The patch is one condition in `asahi_clear_buffer()`. On M5 it skips the two kernel branches and uses
`u_default_clear_buffer()`, the CPU path that unaligned clears already take on every chip, M5 included.

Why this is sound:
- The predicate is exact for these kernels. On every M5 chip, fills are never admitted, whatever
  `agx_m5_gpu_tess` or `in_tess` is, so on M5 the patched branch replaces a clear that never happens.
- Off M5 the routing is unchanged.
- The CPU path maps with `PIPE_MAP_WRITE | DISCARD_RANGE` (or `DISCARD_WHOLE_RESOURCE` for the whole buffer). On
  M5, `agx_stage_buffer_write()` declines staging, so this is the same synchronous map that glBufferSubData already
  uses there. The glmatrix and pace uploads exercise it on G17C.

Applies to: d1c183b2c39 `src/gallium/drivers/asahi/agx_pipe.c`. The same hunk goes by hand into 6ef and wip
`src/gallium/drivers/aurora/agx_pipe.c` (the function is the same apart from the batch NULL checks).

Cost:
- An M5 clear now waits for GPU work that uses the buffer and writes through the CPU.
- That is slower than a kernel, but before the patch it did nothing at all.
- Large clears (megabytes) cost CPU time proportional to their size.

## Test fixture (CPU only): tests/

`tests/run.sh` does the following:
- `extract.py` copies the code under test verbatim: `asahi_clear_buffer()` from the installed file
  (`orig-d1c/agx_pipe.c`) and from the patched copy (`patched/agx_pipe.c`), and `u_default_clear_buffer()` from
  `orig-d1c/u_transfer.c`. The fixture therefore compiles the real function text, not a retyped copy.
- `mock.h` gives minimal Gallium and asahi stand-ins. The kernel launch is a model of the decision above: on M5
  the batch is rejected and nothing is written; off M5 the fill happens.
- `test_clear_buffer.c` runs:
  1. The failing data from `copies`:
     - the installed code on G17C must reproduce exactly 128 unwritten words with a rejected batch;
     - the patched code on G17C must write words 64..191 on the CPU with `WRITE|DISCARD_RANGE` and launch no
       kernel;
     - the patched code on G14G must keep the kernel.
  2. A sweep over 6 modelled chips, value sizes 1, 2, 3, 4, 8, 12 and 16, offsets 0, 3, 4, 16 and 256, and sizes
     7, 16, 64, 512 and 1020. Every patched result must equal an independent byte-by-byte reference. On M5 no
     kernel may launch; off M5 the routing must equal the original's.
  3. A whole-buffer clear on G17C, which must use `DISCARD_WHOLE_RESOURCE`.
- It is built with `cc -std=c11 -O1`, at nice 19 and pinned to one CPU with `taskset -c 0`.

Result (`tests/result-0925.txt`, 09:25:01, under a second including the compile): all expectations met.

| Case | Code | Chip | Words wrong | Fill kernel launched | Batch rejected | CPU map |
|---|---|---|---|---|---|---|
| `copies` failing data | installed d1c183b2c39 | G17C | 128 (as observed on the GPU) | 1 | yes | 0 |
| `copies` failing data | patched | G17C | 0 | 0 | no | 1 (`WRITE\|DISCARD_RANGE`) |
| `copies` failing data | patched | G14G | 0 | 1 | no | 0 |
| Whole buffer | patched | G17C | 0 | 0 | no | 1 (`WRITE\|DISCARD_WHOLE_RESOURCE`) |

In the sweep of 1050 clears:
- The model of the installed code lost data in 264, all on M5: every clear that takes a kernel branch.
- The patched code was byte-exact in all 1050.
- The patched code launched no kernel on M5.
- Off M5, the patched code routed exactly as before.

The compiler printed two `-Wsign-compare` warnings inside the extracted `u_default_clear_buffer`. They come from
`MIN2(int, unsigned)`, the same macro Mesa uses, and are harmless here.

Patch application (dry run, 09:25:30):
- The patch applies exactly to d1c183b2c39.
- After renaming the path to `src/gallium/drivers/aurora/agx_pipe.c`, it applies to 6ef90e98042 (hunk offset 424
  lines).
- `asahi_clear_buffer` is identical in 6ef and origin/aurora-wip, and `agx_chip_g17_m5` is already used in that
  file there (lines 826, 896, 1662).

What it does not show:
- At first (task_b43d9f5dc928) the patched driver was not compiled. Since then the follow-up compiled
  `agx_pipe.c`, original and patched, to objects in the d1c source with headers generated from d1c: 0 errors,
  and 0 warnings at `-O2`. See "Compile check" below. It was not linked into a driver.
- The patch was not run on the GPU. The real `agx_transfer_map` behaviour on M5 is taken from source reading, not
  executed.
- A hardware check (glmatrix `copies` on native GL with a driver built with the patch) and piglit
  `arb_clear_buffer_object-*` are the next steps. Both need a build and a GPU slot.

## Prepared, experimental: patches/0002-asahi-query-buffer-results-on-the-CPU-on-M5.patch (query buffer)

Follow-up task_39beadc0fec3. The recommendation in `query-copy-recommendation.md` became a patch. EXPERIMENTAL:
CPU fixture and compile check only (results below); it has not run on the GPU.

The patch changes `src/gallium/drivers/asahi/agx_query.c` (`patched/agx_query.c`) in two places:
1. `agx_get_query_result_resource_gpu()`, after the availability and timer checks:
   - On M5 (`agx_chip_g17_m5`) it returns false. That routes the request to
     `agx_get_query_result_resource_cpu()` (623-651), the path availability and timer queries already take on
     every chip, M5 included.
   - On every chip, an unaligned destination (`offset & (size - 1)`) returns false too. `libagx_copy_query_gl`
     stores 4 or 8 bytes through a pointer of that type (`src/asahi/libagx/query.cl:116-137`). 6ef90e98042 has
     the same check.
2. `agx_get_query_result_resource()`, on entry: it writes nothing if the request is outside the destination, is
   not a `PIPE_BUFFER`, or has an unknown result type. 6ef90e98042 has the same checks. The GL front end already
   rejects an out-of-range offset (`src/mesa/main/queryobj.c:1145-1153`, `GL_INVALID_OPERATION` or
   `GL_INVALID_VALUE`), but neither driver path checked it.

Aligned, in-range requests on other chips route exactly as before.

What the CPU path does on M5 (source, d1c):
- With `PIPE_QUERY_WAIT` it calls `sync_query_writers()` and waits for the query's batches, then writes.
- Without it, a busy query submits its still-active writers once (`is_query_busy(..., true)`, 244-265) and leaves
  the buffer untouched. ARB_query_buffer_object allows that: a no-wait result that is not available is not
  written.
- Availability (`index < 0`) writes 0 or 1 at once, as before.
- It clamps to the 32-bit types exactly as `query.cl` does and writes with `tc_buffer_write()`, which is
  `u_default_buffer_subdata` (agx_pipe.c:3115). On M5 `agx_stage_buffer_write()` (1373-1375) declines staging, so
  no kernel runs there either. This is the same write availability results already take on M5.

Cost and remaining risk:
- A waiting query on M5 now stalls the CPU until the query's batch finishes. Applications use query buffers to
  avoid exactly that stall, so this is slower than a working GPU copy. Before the patch the buffer was never
  written at all.
- Off M5, an unaligned destination now takes the CPU path too, which waits when `PIPE_QUERY_WAIT` is set. 6ef
  made the same trade.
- Not checked: GPU ordering against later commands that read the query buffer (for example indirect draws or
  conditional rendering from it) on the hardware. Source reading says the CPU write happens when the driver
  executes the call, before it processes any later command. piglit `arb_query_buffer_object-qbo` and glmatrix
  `queries_sync` on a patched build are the hardware checks.

Applies to: d1c183b2c39 `src/gallium/drivers/asahi/agx_query.c`. At 6ef and wip
(`src/gallium/drivers/aurora/agx_query.c`) only the M5 hunk is new: the alignment and range checks are already
there.

### Query fixture (tests/query/)

`tests/query/run_q.sh WORKDIR` builds and runs it (`cc -std=c11 -O1`, nice 19, `taskset -c 0`):
- `extract_q.py` copies `result_type_size`, `classify_query_type`, `agx_get_query_result_resource_cpu`,
  `agx_get_query_result_resource_gpu` and `agx_get_query_result_resource` verbatim from `orig-d1c/agx_query.c`
  and `patched/agx_query.c`, with `#line` markers.
- `mock_q.h` models the rest:
  - the kernel: rejected and dropped on M5; elsewhere it follows `query.cl` and counts unaligned stores;
  - `sync_query_writers` and `is_query_busy`;
  - `tc_buffer_write`, which records every store outside `[0, width0)`. Those stores land in a guard area after
    the buffer, so the test sees them.
- `test_q.c` has an oracle written from the GL rules and d1c's clamps, not from either version. It expects:
  - the result in the requested type at the offset;
  - every other byte untouched;
  - nothing for a request outside the buffer.
- For a no-wait request on a busy query, both untouched and the final value are valid GL. The CPU path, so M5
  after the patch, must leave the buffer untouched. Off M5 the installed GPU copy, which runs behind the writers,
  is accepted.
- It runs named controls on G17C and G14G, then a sweep.
  - The controls cover the failing data, waiting, no-wait, availability, clamps, unaligned offsets, bounds, type
    and target, and timers.
  - The sweep covers 6 chips × 8 query kinds × 8 values × 5 result types × wait or not × busy or idle ×
    availability or value × 17 offsets.

Result (`tests/result-0955.txt`, run at 09:55:00 inside `tests/job-0955.sh`): PASS, 0 failures, under a second
including the compile. The compiler printed two `-Wunused-parameter` warnings for `flags` in the extracted GPU
function, which does not use it at d1c.

Controls on G17C:

| Control | Installed d1c183b2c39 | Patched |
|---|---|---|
| Failing data: 800 samples, U32, wait, idle | LOST: kernel recorded, batch rejected, buffer unwritten | 800, written on the CPU, no kernel |
| Busy, wait | LOST | waits once, then writes |
| Busy, no-wait | untouched, only because the batch was dropped | untouched; the active writers are submitted once |
| Idle, no-wait | LOST | written |
| Availability, 4 result types, busy and idle | 0 or 1, CPU path (already used) | same |
| 5e9 samples into I32, U32, I64, U64 | LOST | 0x7FFFFFFF, 0xFFFFFFFF, 5e9, 5e9 |
| Predicates: 5, 2^32 as bool32, 2^32 as bool64 | LOST | 1, 0 (low word, as query.cl), 1 |
| Unaligned offsets (U32: 1-3 and 5-7; U64: 1-7) | LOST | exact bytes, neighbours untouched |
| Last valid offset (U32 at 60, U64 at 56 of 64) | LOST | written |
| Past the end (U32 at 61, 63, 64, 68, 2^32-4; U64 at 57, 60, 64) | kernel recorded, then dropped | nothing written or recorded |
| Availability U32 at 62 of 64 | 2 bytes written past the end (CPU path) | nothing written |
| Non-buffer resource, result type 4 | kernel recorded, then dropped | nothing written |
| Timer queries | CPU path | CPU path |

On G14G (off M5):
- Aligned, in-range requests run exactly as before: same kernel and same bytes.
- Unaligned destinations now take the CPU path. The installed code had recorded a kernel store at an unaligned
  address.
- Past-the-end, non-buffer and invalid-type requests now write nothing. The installed code wrote past the end,
  or wrote anyway.
- A no-wait request on a busy query still gets the GPU copy's final value. That is valid GL, and it was the
  behaviour before the patch.

Sweep, 261120 requests, each run through both versions:
- M5, 90112 valid requests: patched results wrong, kernel recorded or batch rejected: 0.
- M5, 25344 requests that must write: the installed code lost all 25344.
- M5, 8448 no-wait requests on a busy query: patched left the buffer untouched and submitted the writers in every
  one.
- 125952 requests out of range or with an invalid type: patched wrote or recorded nothing in any of them. Across
  the whole sweep the installed code stored outside the buffer in 68448 requests.
- Off M5, aligned or CPU-only requests: 34304 identical to the installed code, 0 different, 0 outside the oracle.
- Off M5, 10752 unaligned copies: now on the CPU, 0 wrong. The installed code made an unaligned kernel store in
  21888 requests.
- Values: in all 2304 aligned comparisons, the patched G17C CPU result equals the installed G14G kernel model.

What it does not show:
- The busy/wait machinery and the kernel are models.
- The real threaded-context ordering, the hardware, and piglit were not exercised.

## Compile check of both patches against d1c183b2c39 (tests/compile_test.sh)

Method. It used no meson, wrote nothing under `dist/`, and ran in the 09:55 job (`tests/job-0955.sh`) at nice 19 on
CPU 0, with a 2 GiB address-space cap and a deadline of 09:59:30:
- Sources: `git archive d1c183b2c39` of what the driver includes into a private tmpfs directory under
  `/run/user/1000`, removed afterwards. That is `src/asahi`, `src/compiler`, `src/gallium/{auxiliary,include}`,
  `src/gallium/drivers/asahi`, `src/util`, `src/c11`, `src/virtio`, `src/poly` and `include`, 67 MiB.
- Generated headers from d1c's own generators: `agx_pack.h` (`gen_pack.py`), `nir_opcodes.h`,
  `nir_builder_opcodes.h`, `nir_intrinsics.h`, `nir_intrinsics_indices.h`, `builtin_types.h` and `u_format_gen.h`.
  Mako came from `dist/build/deps`.
- Three headers are built from the libagx and libpoly SPIR-V: `libagx_shaders.h` (asahi_clc), `libagx.h`
  (vtn_bindgen2) and `libpoly.h`. They need a d1c mesa_clc and asahi_clc, and only 27.0.0-devel builds of those
  tools exist here (`dist/build/out`).
  - Stage 1 uses the 27.0.0-devel headers as stand-ins.
  - Stage 2, if time allowed, ran the 27.0.0-devel tools over the d1c kernels.
- Flags: the `-D`/`-W`/`-f`/`-std` flags of this machine's real build, taken from
  `dist/build/out/compile_commands.json` with the version strings set to 26.3.0. Include directories are those of
  `libasahi` in d1c's `src/gallium/drivers/asahi/meson.build`.
- `agx_pipe.c` and `agx_query.c` were each compiled original and patched (`cc -c`, at `-O0`, and at `-O2` in
  the third attempt). Diagnostics were compared
  with line numbers dropped, and any diagnostic on a line the patch adds is listed.

Results:
- First attempt, 09:55:00 inside `job-0955.sh` (`tests/result-0955.txt`). It stopped early:
  - `util/shader_stats.h`, a generated header the script did not list, was missing, so all four compiles stopped
    at that include;
  - stage 2 could not start mesa_clc, because `libLLVMSPIRVLib.so.23.1` is in
    `dist/build/deps/spirv-llvm-translator` and that directory was not on the library path.
- Second attempt, 09:55:28, `-O0` (`tests/result-compile-2.txt`, logs in `tests/compile-logs-O0/`). The script
  now ran `process_shader_stats.py` and had that library directory on the path.
  - Stage 1, stand-ins:
    - `agx_query.c` compiled to an object, original and patched.
    - `agx_pipe.c` failed the same way in both. The 27.0.0 stand-in `libagx_fill_uint4` takes 10 arguments
      (27.0.0 adds `count_uint4`); d1c passes 9.
    - No diagnostic appeared only in the patched file, and none pointed at an added line.
  - Stage 2: the 27.0.0-devel tools ran on the d1c kernels:
    - mesa_clc built `libagx.spv` (2.0 s);
    - vtn_bindgen2 made `libagx.h` (0.2 s);
    - asahi_clc made `libagx_shaders.h` (16 s).
  - With those headers all four objects compiled: `agx_pipe.c` and `agx_query.c`, original and patched, 0 errors.
    The only warning was glibc's `_FORTIFY_SOURCE` note, which appears at `-O0`.
- Third attempt, 09:56:08, `OPT=-O2` (`tests/result-compile-3-O2.txt`, logs in `tests/compile-logs-O2/`).
  - Stage 2: all four objects, 0 errors, 0 warnings.
  - Stage 1: as before.
- Run conditions:
  - The three attempts ran one after another, never at the same time, each at nice 19 on CPU 0.
  - All work ended at 09:56:34.
  - The tmpfs work directories (120 MiB at most) were removed. No process was left running.
  - Nothing under `dist/` or `~/.cache` changed during the runs (checked by modification time).

What this shows:
- Both patches compile to objects in the installed d1c183b2c39 driver source, with no warnings at `-O2`.
- The build used this machine's real build flags and d1c's own generated headers. The precompiled-kernel headers
  were made from d1c's kernels.

What is not d1c:
- the 27.0.0-devel builds of mesa_clc, vtn_bindgen2 and asahi_clc;
- the `libpoly.h` stand-in, still on the include path in stage 2;
- the C flags, taken from the 27.0.0 build database.

Not shown: a link, a whole driver, any run.

## Files

- `orig-d1c/`: exact copies of the installed revision's files (`REVISION` holds the full hash) and excerpts of
  agx_state.c (11300-11700) and agx_batch.c (1790-1910).
- `patched/agx_pipe.c`, `patched/agx_query.c`: the patched files.
- `patches/0001-...patch` (buffer clear) and `patches/0002-...patch` (query buffer): unified diffs against
  d1c183b2c39 with commit messages. Not posted anywhere.
- `tests/`: the clear fixture (`extract.py`, `mock.h`, `test_clear_buffer.c`, `run.sh`, `result-0925.txt`).
- `tests/query/`: the query fixture (`extract_q.py`, `mock_q.h`, `test_q.c`, `run_q.sh`).
- `tests/compile_test.sh` and `tests/job-0955.sh`: the compile check and the 09:55 job that ran the query
  fixture and the first compile attempt.
- `tests/result-0955.txt`, `tests/result-compile-2.txt` and `tests/result-compile-3-O2.txt`: the outputs.
- `tests/compile-logs-O0/` and `tests/compile-logs-O2/`: trimmed logs.
- `query-copy-recommendation.md`: the original query recommendation, now pointing to 0002.
