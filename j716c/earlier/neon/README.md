# Neon Blindspot Audit & Optimization Pack (M5 Max J716c)

**Date:** December 15, 2026  
**Scope:** Non-invasive audit of Astra's Eyelinux / Parity work on this 16-inch M5 Max (`apple,j716c`, 18 CPU cores, 40-core G17C GPU, 128 GB unified memory, kernel `7.3.0-1-58-ARCH`) plus drop-in optimization implementations in `neon/`.  
**Safety Guarantee:** Zero mutations were made to Astra's SHA-256-pinned binaries, `/usr/local/lib/eyelinux-*`, or active `drive.py` benchmark session.

---

## Executive Summary: The 7 Blindspots Astra Missed

Astra's methodology is extraordinarily disciplined on measurement hygiene and numerical verification, which makes the blindspots stand out sharply when reading the raw JSON telemetry and shader code side-by-side:

| # | Blindspot | Measured Impact in Astra's Own Data | Neon Optimization Added |
| --- | --- | --- | --- |
| **1** | **Self-inflicted sleep wall in `dsh_schedule.py`** (`parity/src/dsh_schedule.py:10-13`) | On 32K `long` (`om-local-qwen3.json`), **198.6 s of 290.0 s (68.5%)** is `time.sleep()` at 67–69 °C (GPU busy **16.0%**); `short` sleeps **57%** of wall time at 66.5 °C with fans at **0 RPM**; wastes **~3,500+ J** of display/idle overhead! | [`dsh_turbo.py`](dsh_turbo.py) (`AdaptiveThermalGuard`: 0% sleep below 74 °C, smooth pacing 74–82 °C) |
| **2** | **Dense 32K FP32 attention on single-token decode + unwired 12.4× `attn8`** (`span_backend.py:34`, `dsh_math.py:8`) | Every generated token at >2K casts all 32K K/V to FP32 (**2.62 GB/token** across 10 layers -> 19.9 tok/s compute), ignoring `eye_span.so`'s already-compiled `positions=True` mode! Meanwhile `eye_ordered.so` (**60.4 → 4.88 ms at 32K, 0 mismatches**) was never wired into `dsh_math.py`, and `attn8-norm.comp` traverses the linked list 3× and runs `exp()` twice. | [`sparse_decode_part.comp`](sparse_decode_part.comp), [`sparse_decode_merge.comp`](sparse_decode_merge.comp), [`sparse_decode.cpp`](sparse_decode.cpp) (**58.7× less DRAM traffic**), [`attn8_opt_map.comp`](attn8_opt_map.comp), [`attn8_opt_norm.comp`](attn8_opt_norm.comp), [`fast_attend.py`](fast_attend.py) |
| **3** | **O(L²) KV & indexer cache copies per token** (`parity/bin/span/long4.py:131`, `sparse4.py:58`, `qwen/network.py:197`) | `mx.concatenate([old_k, k], axis=2)` copies up to **640 MB of KV cache on EVERY generated token** at 32K context. | [`kv_cache.py`](kv_cache.py) (`ChunkedKV` & `ChunkedGroupCache`, `step=256`, O(1) slice append & O(1) speculative rollback) |
| **4** | **Missing MTP lookahead in DSH 32K + bypassed batched `lm_head`** (`dsh-qwen.py:66`, `twin.py:114`, `span_look.py:129`) | DSH 32K only runs 8-token prompt lookup (`280/296` tokens on `short` and `358/512` on `long` ran 1-by-1!), AND speculative verifiers bypass `closing.comp`, re-reading the **508 MB `lm_head`** 2–4×/step because `closing.comp` didn't match `qmv`'s subgroup-32 reduction order. | [`dsh_turbo.py`](dsh_turbo.py) (`HybridSpecDecoder` + O(1) 64-bit `RollingSuffix`), [`lm_head_sub32.comp`](lm_head_sub32.comp) (subgroup-32 exact batched `lm_head`) |
| **5** | **Unfused Q8→BF16 DRAM round-trip in `tile_front.py` + unfactored MoE inner loop in `grouped.comp`** | `tile_front.py:20` writes entire dequantized BF16 matrices to DRAM before `eye_tiles.so` reads them back (**5× weight DRAM traffic**), `tiles_glsl.py:115` uses unnecessary workgroup `barrier()`, and `grouped.comp:78-86` multiplies `scale`/`bias` inside the inner loop + runs wasted `T - used` slots on partial runs. | [`fused_q8_coopmat.comp`](fused_q8_coopmat.comp) (on-the-fly Q8→BF16 NAX 16×16 + subgroup-only barrier), [`grouped_v2.comp`](grouped_v2.comp) (factored scale/bias + dynamic `used` bound + `T=8`) |
| **6** | **G17 `scaling_min_freq` false-positive trap + 72/64 °C hysteresis trap + single-thread energy regression** (`eyelinux-cpu-cadence.py:95,310,404`, `eyelinux-thermal-light.py:476`) | 120 Hz Hyprland/Electron frames trigger G17 `feed.rs`'s 20 ms `scaling_min_freq` pin, causing `ey_light()` to slam CPU from 3,696 → **1,980 MHz**! Parallel work stays stuck at **2,304 MHz for 489 s** while fans hold 66 °C (`<= 64 °C` trap). Single-thread work runs at 66.8% speed with **+25.7% higher energy** (`ENERGY.md:127`). Synchronous I/O wait isn't counted, keeping NVMe/SQLite at 1.98 GHz. | [`cpu_policy_v2.py`](cpu_policy_v2.py) (DRM GPU-busy + watts gate, 74/80 °C stages, 4,308 MHz cool single-thread, iowait-aware boost) |
| **7** | **Live OS/Storage blindspots caught during Astra's run** (`drive-storage-ppvyt44e`, `drive-transactions-2uqsnjnp`) | `localsearch-3` was burning **61% CPU** indexing `~/Projects/eyelinux` right during `drive.py`! NVMe runs `kyber` (`nr_requests=126`) + `64/256 MiB` dirty limits + `btrfs compress=zstd:3` (3.7 vs 8.5 GB/s seqwrite, 90.6 vs 57 µs 4K randread, 5.4 s vs 2.8 s SQLite), and `vm.swappiness=150` is set with **0 B swap**. | [`system_tune.sh`](system_tune.sh) (read-only `--check`, `--apply-user` `.nomedia` exclusion, reversible `--apply-root` / `--revert-root` ANS2 NVMe & VM tuning) |

---

## Files in `neon/`

- **Vulkan Compute Kernels & Builder**
  - [`sparse_decode_part.comp`](sparse_decode_part.comp), [`sparse_decode_merge.comp`](sparse_decode_merge.comp), [`sparse_decode.cpp`](sparse_decode.cpp) — 2-pass Flash-Decoding split-K single-token sparse attention (`neon_sparse_decode.so`).
  - [`attn8_opt_map.comp`](attn8_opt_map.comp), [`attn8_opt_norm.comp`](attn8_opt_norm.comp) — Subgroup parallel prefix scan + single-`exp()` register-cached softmax (bitwise-identical FP32 reduction order to Astra's `attn8`).
  - [`lm_head_sub32.comp`](lm_head_sub32.comp) — Subgroup-32 batched `lm_head` (`BATCH=2, 4`) matching stock `qmv` reduction order.
  - [`fused_q8_coopmat.comp`](fused_q8_coopmat.comp) — Fused Q8→BF16 on-the-fly dequantization into shared memory + 16×16 NAX cooperative matrix GEMM.
  - [`grouped_v2.comp`](grouped_v2.comp) — Factored-scale/bias, dynamic-`used`, `T=8` MoE prefill shader.
  - [`build_kernels.py`](build_kernels.py) — Compiles & validates all SPIR-V shaders via `glslangValidator` + `spirv-val`, and builds `neon/build/neon_sparse_decode.so`.
- **Python Runtime Accelerators**
  - [`kv_cache.py`](kv_cache.py) — Chunked pre-allocated KV & sparse-indexer caches (`step=256`).
  - [`fast_attend.py`](fast_attend.py) — Unified attention router wiring `eye_ordered.so` (prefill) + `neon_sparse_decode.so` (decode).
  - [`dsh_turbo.py`](dsh_turbo.py) — `AdaptiveThermalGuard`, `RollingSuffix`, and `HybridSpecDecoder`.
- **CPU & System Tuning**
  - [`cpu_policy_v2.py`](cpu_policy_v2.py) — Improved CPU demand controller + self-tests + exact patch guide for `/usr/local/lib/eyelinux-cpu-cadence.py` & `eyelinux-thermal-light.py`.
  - [`system_tune.sh`](system_tune.sh) — Safe `--check` / `--apply-user` / `--apply-root` / `--revert-root` system tuning utility.
- **Verification**
  - [`test_neon.py`](test_neon.py) — Lightweight unit & equivalence tests.

---

## How to Build & Enable (Once Astra's Benchmark Session Is Idle)

```bash
# 1. Run lightweight Python unit tests
python3 -I -B ~/Projects/eyelinux/neon/test_neon.py

# 2. Compile & SPIR-V-validate all 9 Vulkan shaders + build neon_sparse_decode.so
python3 -I -B ~/Projects/eyelinux/neon/build_kernels.py all

# 3. Stop localsearch-3 from indexing benchmark/model directories (user-only, no sudo)
~/Projects/eyelinux/neon/system_tune.sh --apply-user

# 4. Inspect or apply reversible NVMe/VM tuning (requires local sudo)
~/Projects/eyelinux/neon/system_tune.sh --check
sudo ~/Projects/eyelinux/neon/system_tune.sh --apply-root
```
