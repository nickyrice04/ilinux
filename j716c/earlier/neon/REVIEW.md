# Read-Only Review of `neon/` Against Saved Eyelinux Traces

**Date:** December 15, 2026  
**Mode:** Strictly read-only audit of `neon/` against saved logs, traces, and sources under `~/Projects/eyelinux`. No builds, benchmarks, live setting changes, or integrations were executed.

---

## 1. Proof of the CPU Minimum-Frequency Issue During Single-Thread Work

### 1.1 Direct Proof from Inotify `witness` Snapshots (Resolving `ENERGY.md:50`)

In `parity/ENERGY.md` (line 50), Astra inspected the ~85 ms polled rows of `one-fma-pair-dkoqttkr` via `parity/src/floors.py` and found elevated CPU minima (`max(low) > 300`) in only **3 of 10** preceding poll windows, cautiously noting that polled minima alone could not assign all 10 stock holds to GPU activity.

However, `adaptive/decline.py` (lines 26–39) also captured an **inotify-triggered `witness` snapshot** at the exact moment `thermal.json` was replaced with `requested_khz == 2100000`. Inspecting those `witness` records across all three saved `one-fma-*` traces proves the root cause directly:

| Saved trace | Stock-hold starts | `witness.low == [1992, 1992, 1980]` | `witness` or prev poll `low > 300` | Genuine `die_c >= 66 °C` cutoff | `when % 1.0` for all `die_c < 66 °C` holds | `min(when - start)` | `max(when - sent)` |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| `one-fma-pair-dkoqttkr` | 10 | **10 / 10 (100%)** | **10 / 10** | 0 / 10 (`48.7–54.3 °C`) | `0.0154–0.0421 s` (10/10) | `2.571 s` | `0.0759 s` |
| `one-fma-pilot-wag8m8l9` | 10 | **8 / 10** | **9 / 10** | 0 / 10 (`49.2–60.4 °C`) | `0.0152–0.0536 s` (10/10) | `2.734 s` | `0.0803 s` |
| `one-fma-four-8gcn7_1j` | 13 | **8 / 13** | **10 / 13** | 1 / 13 (row 2537, `67.24 °C`, `when % 1.0 = 0.6855`) | `0.0244–0.0574 s` (12/12) | `2.650 s` | `0.0979 s` |

Every other rejection condition in `/usr/local/lib/eyelinux-thermal-light.py:ey_light()` (lines 459–478) is ruled out for all 32 cool holds:
- `temp < 66` holds (`48.7–65.4 °C`),
- `when - sent < 0.35 s` holds (`<= 0.0979 s`),
- `when - start < 7.1 s` holds (`2.571–6.546 s`),
- `ey_enabled()` and `ey_guarded()` hold (confirmed by `adaptive/decline.py:confirm()`).

That leaves **only line 476** (`any(int((p/'scaling_min_freq').read_bytes()) != 300000 for p in paths)`) as the active trigger on all 10/10 holds in `one-fma-pair` and 32/32 cool holds across the three runs.

### 1.2 Phase-Locked 1 Hz Mechanism & 250× Amplification into 5-Second Holds

Binning every polled sample with `max(low) > 300` by fractional second (`t % 1.0` in 0.1 s bins `0..9`) exposes the exact source:

| Saved trace | Total rows | `low > 300` rows (%) | Counts in 0.1 s phase bins `[0.0..0.1), ..., [0.9..1.0)` |
| --- | ---: | ---: | --- |
| `one-fma-pair-dkoqttkr` | 8,745 | 214 (2.45%) | `[212, 1, 1, 0, 0, 0, 0, 0, 0, 0]` |
| `one-fma-pilot-wag8m8l9` | 4,386 | 108 (2.46%) | `[102, 0, 0, 1, 1, 0, 2, 0, 0, 2]` |
| `one-fma-four-8gcn7_1j` | 5,375 | 119 (2.21%) | `[107, 1, 1, 2, 3, 2, 2, 1, 0, 0]` |
| `thermal-long-w6ookvxc` | 5,006 | 323 (6.45%) | `[164, 2, 29, 1, 52, 0, 31, 0, 40, 4]` |

- **212 of 214 (99.1%)** elevated-minimum samples in `one-fma-pair` occur in `[0.0, 0.1)` s past an integer second, with a ~2.45% duty cycle — matching a **1 Hz desktop repaint** (e.g. bar clock tick) triggering G17 `feed.rs`'s **20 ms `scaling_min_freq` boost** (`~20 ms / 1000 ms`).
- **All 32 cool `witness` events** occur at `when % 1.0 ∈ [0.0152, 0.0574] s`. The **single** event outside that window (`0.6855 s` in `one-fma-four`, row 2537) is the lone `die_c = 67.24 °C >= 66 °C` thermal cutoff.
- **Why `daily` (`span = 2.1 s`) had 0 holds while `early` (`span = 7.0 s`) had 10 holds:**
  - Scanning for true mid-burst drops (`prev.applied > 2964 -> cur.applied == 2100` with `request > 2964` and no `observed_stock`) shows **`daily` STILL suffered 19 silent mid-burst drops** in `one-fma-pair` (52 total across `daily`+`early`, 20 in `one-fma-pilot`, 27 in `one-fma-four`), all at `.02–.12 s` past an integer second.
  - Because `eyelinux-cpu-cadence.py:414-415` only enforces `s['requested_khz'] == self.token[0]` when **`now - self.last_change > 2.6 s`**, `daily` (`2.1 s` span) always finishes before `2.6 s` and escapes the hold penalty.
  - In `early`/`standard` (`7.0 s` span), every burst crosses `2.6 s` (all 33 observed holds have `when - start >= 2.571 s`). The next 1 Hz 20 ms tick that coincides with `eyelinux-thermal-light.py`'s 65 ms wakeup causes `ey_light()` to publish `requested_khz = 2100000`, which trips `'thermal acknowledgement missing'` in `eyelinux-cpu-cadence.py:415` and triggers a **5-second `'guard hold'` at 2,100 MHz** (lines 486–490) — amplifying a **20 ms compositor pulse by 250×**.

### 1.3 Storage I/O Frequency Check & Critique of `neon/cpu_policy_v2.py`

- **Confirmed in storage traces:** In `drive-storage-ppvyt44e` and `drive-transactions-2uqsnjnp`, `randread 1T 4 KiB` (23/23 samples), `fullsyncwrite 1T 4 KiB` (23/23), and `sqlite` (503/512 = 98.2%) ran at `request == 2100 MHz` (`mean_busy` 0.42–0.78).
- **Correction to `neon/README.md`:** Saying `scaling_min_freq` is pinned "constantly" overstates the saved single-thread traces — it is a sharp **2.2–2.5% duty-cycle 1 Hz pulse** amplified by the `2.6 s` acknowledgement check.
- **Contract defect in `neon/cpu_policy_v2.py` (`--show-diff` item 5):** Changing `eyelinux-thermal-light.py:476` to return `2964000` instead of `2100000` **will NOT prevent the 5-second stock hold** while `eyelinux-cpu-cadence.py:415` still asserts `s['requested_khz'] == self.token[0]` (`2964000 != 3696000` still raises `'thermal acknowledgement missing'` after 2.6 s!). Both daemons must agree on the fallback (or `ey_light()` must debounce transient `< 50 ms` min-freq spikes / gate on `/sys/class/drm/card0/device/agx_stats` `busy_ns`, which is a single sysfs read with zero task inspection per `parity/src/gpu.py:6,22`).
- **Thermal caution on `4308 MHz`:** `neon/cpu_policy_v2.py` allows continuous `4308 MHz` when `temp < 62 °C`; note that in `one-fma-pilot-wag8m8l9`, `mid` (`4308 MHz`) reached **69.24 °C** in 36 s, and `one-fma-four` (`4608 MHz`) tripped the 70 °C lab cutoff (`73.40 °C` peak).

---

## 2. Cache Rollback & Speculative State Audit (`neon/`)

### 2.1 `neon/kv_cache.py` — MLX Copy-on-Write Aliasing & Speculative Rollback Hazards

1. **Silent full-buffer copies under MLX COW (`kv_cache.py:52-55`):**
   - `self.k[:, :, prev:needed, :] = new_k` compiles to MLX `slice_update`, which only mutates in place when the array has **refcount == 1** and no live lazy graph or view aliases it.
   - Because `update()` immediately returns slice views `self.k[:, :, :needed, :]` that remain referenced inside the lazy attention graph (and in `span_look.py`'s 4-branch `snapshots` or `Mark` prefix checkpoints), refcount > 1 will force MLX to **copy the entire pre-allocated capacity** (`step`-rounded up to 32K) instead of updating in place — potentially *worse* than `mx.concatenate` unless buffer ownership is strictly isolated and evaluated per step.
2. **Incompatible with `span_look.py`, `Mark`, and `dsh_frozen.py`:**
   - `install_chunked_kv()` (`kv_cache.py:114-125`) is a stub that only hooks `reset()`.
   - `span_backend.py:68-78` (`Mark`) and `dsh_frozen.py:49` assume `net.cache[p]` is an immutable `(k, v)` tuple of exact shape `(1, 2, len(history), 256)`.
   - `span_look.py:61-66` builds 4 speculative KV states inside one lazy graph (`pos+1..pos+4`) and commits `states[count-1]`. A single mutable `ChunkedKV` cannot safely serve 4 lazy branches + prefix `Mark` reuse without explicit detach/copy boundaries on `Mark` and guaranteed evaluation before `trim()` reuses rejected slots.
3. **`ChunkedGroupCache` incomplete rollback (`kv_cache.py:72-111`):**
   - `append_groups()` never updates `self.tail` / `self.n_tail`, and there is no atomic `snapshot()` capturing `(n_groups, tail)` together before a speculative step crosses a 4-token compression boundary.

### 2.2 `neon/dsh_turbo.py` — `HybridSpecDecoder` & `AdaptiveThermalGuard` Bugs

1. **MTP `draft` KV cache & position desynchronization (`dsh_turbo.py:216-221`) — CRITICAL:**
   - Compare with Astra's verified `parity/src/repeated.py:48-95`: Astra tracks `aux` (every target token not yet consumed by `draft`) and `cache` (all target hidden states accumulated across skipped `verify4` lookup steps), asserting `draft.pos + len(aux) == pos` (`repeated.py:61`) before calling `draft.suggest(aux, mx.concatenate([*cache, h], axis=1))`.
   - `dsh_turbo.py:217` passes only `draft.suggest([token], last_hidden)` (1 token!), omitting:
     - the entire prompt `ids[1:]` (so `draft.pos` starts at `0` while `net` is at `len(ids)` — RoPE and MTP KV cache are misaligned from the first step),
     - all tokens accepted during `verify4` prompt-lookup steps, and
     - the second token accepted whenever `verify2` hits!
2. **MTP 2K budget constraint (`parity/src/mtp_infer.py:26-28`):**
   - Qwen4's MTP layer (`mtp.layers.0`) has **dense full attention and no sparse indexer** (`'.indexer.' not in k`), and `Prediction.__init__` enforces `self.budget == 2048`. Bringing MTP into 32K DSH requires explicit design for MTP's attention window/prefill cost at >2K tokens (feeding 31K prompt tokens through MTP adds both latency and KV memory).
3. **Unpopulated `net.last_hidden` (`dsh_turbo.py:201`):**
   - `span_backend.Context.prefill()` and `Indexed.forward()` never set `net.last_hidden`, so `last_hidden` stays `None` and the MTP branch silently never runs until after a `verify4` step.
4. **`AdaptiveThermalGuard` drops safety checks & conflicts with `dsh_engine.py:46`:**
   - `parity/src/pace4.py:19-20` calls `service.resources('gpu')` (checking AC online, `ilinux-thermald` health, stock CPU limits, `MemAvailable`, Asahi `gpu_memory` headroom, and `max(TCMb, thermald_die_c)`). `AdaptiveThermalGuard.read()` (`dsh_turbo.py:67-73`) reads only raw `TCMb`, dropping all five checks.
   - `dsh_engine.py:46` enforces `v < 76` in the parent `gauge()` monitor — so `dsh_engine.py` will abort with `'unsafe'` at 76 °C **before** `AdaptiveThermalGuard`'s 76–82 °C reply pacing band even activates.

### 2.3 `neon/fast_attend.py` — Contract & Fallback Gaps

- `parity/src/selector.cpp:73` confirms `eye_qsa.so` (`narrow.fn`) *does* support `ids=True` for `2048 < m <= 8192` (matching `selector32.cpp:73`), so `fast_attend.py:45` matches the C++ signature.
- **However**, if `select()` returns `int32` positions for `n == 1` and `attend()` hits any fallback condition (e.g. `m > 32768` or unsupported dtype/shape), `base_attend` expects a 4D `bool_` mask and will fail.
- For prefill, `fast_attend.py:59` guards `m % 16 == 0` (matching `attn8.cpp:107`), so non-16-aligned final chunks (like `om-local` `long` at `31716 % 16 == 4`) safely fall back; however, as `REVIEW.md:23` notes, `attn8.cpp` still requires tail-group, lane/order, and end-to-end model reply verification before production integration.

---

## 3. Numerical Equivalence & Kernel Audit (`neon/*.comp`, `neon/sparse_decode.cpp`)

| Proposed kernel | Bitwise-identical to Astra's reference? | Key findings & defects |
| --- | :---: | --- |
| [`sparse_decode_part.comp`](sparse_decode_part.comp) + [`sparse_decode_merge.comp`](sparse_decode_merge.comp) + [`sparse_decode.cpp`](sparse_decode.cpp) | **No** (FP32-accurate approx.) | **Directly hits Astra's `qwen-packcheck-edro_rdy` finding (`AI.md:263`):** Astra already tested compacting `2048 + r` keys for single-token attention (`pack4.py`); despite matching float64 to `~0.00165` rel-L2, `1–8` BF16 values differed per call and **3 of 4 longer greedy replies diverged** (one after 2 tokens). `sparse_decode` alters FP32 reduction order even further (16-way split-K online softmax + 4-subgroup dot-product tree). Also, if `score == -inf` in `sparse_decode_part.comp:72`, `score - new_m` produces `NaN` (`-inf - -inf`). Must be treated strictly as an opt-in non-bitwise fast mode (or replaced with an `n=1` ordered kernel preserving `attn8` lane order). |
| [`attn8_opt_map.comp`](attn8_opt_map.comp) | **Yes** (assuming `gl_SubgroupSize == 32`) | Subgroup parallel scan produces identical `windows[]`, `base[]`, `kept`, and linked lists to `parity/src/attn8-map.comp`. **Minor gap:** hardcodes `sg_totals[4]` without an explicit `gl_SubgroupSize == 32u` shader guard (relies solely on host check in `attn8.cpp:75`). |
| [`attn8_opt_norm.comp`](attn8_opt_norm.comp) | **Almost** (1 edge-case bug) | Preserves exact linked-list traversal order and exact 256-lane binary-tree max/sum order while eliminating 2 of 3 global traversals and duplicate `exp()`. **Bug (line 89):** when `c_valid[k] == 0u` and `tmp[0] == 0.0`, `c_val[k] * factor` evaluates `0.0 * (+inf) = NaN`, whereas Astra's `attn8-norm.comp:51` explicitly writes `0.0` for unselected lanes. Fix: `(c_valid[k] != 0u) ? (c_val[k] * factor) : 0.0`. **Perf note:** `c_off[20] + c_val[20] + c_valid[20]` uses ~60 regs/thread; packing `c_valid` into a `uint` bitmask saves 19 regs/thread. Overflow fallback (`CAP=20u`) safely handles stride-32 sparse patterns (up to 128 blocks/lane). |
| [`lm_head_sub32.comp`](lm_head_sub32.comp) | **No** + **Premise misdiagnosed** | **Major correction to `neon/README.md`:** Reading `parity/src/closing-probe.py:61-62` and `qwen-new-closespeed-mbqwjrg2/report.json:185-186` shows that stock MLX 2D `[4, 2048]` (`v=0`) took `8.95 ms`, whereas stock MLX **3D `[4, 1, 2048]` (`v=-1`) already ran fast subgroup-32 `qmv` in `1.73 ms`**! `twin.py:114`, `wider.py:112`, and `span_look.py:129` already pass 3D `y` to `old()` specifically to hit that `1.73 ms` serial-exact path — NOT the `8.90 ms` path. Thus the max theoretical gain from sharing weights in `lm_head_sub32.comp` is **~0.35–0.6 ms/step**, not 7.5 ms/step. **Numerical bug (line 54):** `(((lo.x+lo.y)+(lo.z+lo.w))+((hi.x+hi.y)+(hi.z+hi.w)))` breaks left-to-right summation order used in `quad.comp:42-44`. |
| [`fused_q8_coopmat.comp`](fused_q8_coopmat.comp) | **No** (3 defects) | 1. `bfloat16_t(dq.x)` (lines 75–78) does not guarantee round-to-nearest-even in SPIR-V/Asahi (unlike `mx.dequantize` / explicit integer rounding in `tiles_glsl.py:24-28`).<br>2. Missing buffer base offsets for `wq`, `sc`, `bs` in `push_constant` (breaks on sliced MLX arrays with `offset() > 0`), and no `M/N` bounds checks.<br>3. `STORE_TILE` (line 98) uses `subgroupMemoryBarrierShared()` without execution sync (`subgroupBarrier()` / `controlBarrier(gl_ScopeSubgroup, ...)`), which is a Vulkan Memory Model race before reading `out_tmp`. |
| [`grouped_v2.comp`](grouped_v2.comp) | **No** + **Overclaimed** | 1. Factoring `scale`/`bias` out of the 64-element group loop (`fma(scale, dot_q, bias * sum_x)`) and using `fma()` changes FP32 rounding relative to Astra's `grouped.comp:78-85` (which matched `14.4M` outputs and `21.8M` logits with 0 mismatches in `qwen-new-groupedcheck-9ta0sho2`).<br>2. `neon/README.md` claimed empty-workgroup compaction, but `grouped_v2.comp:48` still dispatches all `position` slots and early-returns (`within != 0u`).<br>3. `T=8` expands per-thread arrays to `5 * 8 = 40` regs (vs 12 in `grouped.comp` `T=4`), risking occupancy loss without hardware timing. |

---

## 4. Summary Recommendations for Astra

1. **Highest-confidence CPU fix (proven by traces):** Fix the 1 Hz `scaling_min_freq` collision between `eyelinux-thermal-light.py:476` and `eyelinux-cpu-cadence.py:414-415` jointly (both daemons must agree on transient min-freq debouncing or gate on `agx_stats` `busy_ns` instead of `scaling_min_freq == 300000`, so a 20 ms desktop repaint never triggers a 5-second stock hold).
2. **Lowest-risk GPU kernel improvement:** Port `attn8_opt_map.comp` (with explicit `gl_SubgroupSize == 32u` check) and `attn8_opt_norm.comp` (with the `c_valid[k] != 0u` zero-guard fix and bitmask packing) — these preserve bitwise FP32 reduction order while cutting redundant memory passes and `exp()` calls.
3. **Do not integrate `kv_cache.py`, `dsh_turbo.py:hybrid_generate`, `fused_q8_coopmat.comp`, `grouped_v2.comp`, or `sparse_decode` as-is:** Each requires addressing the concrete COW aliasing, MTP `aux`/`cache`/budget synchronization, parent `gauge()` coordination, or non-bitwise FP32 rounding differences documented above before any paired hardware trial.
