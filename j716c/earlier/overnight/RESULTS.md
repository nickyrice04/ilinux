# Linux on the M5 Max · December 13, 2026

**Current Linux default · December 13, 2026.** CPU scaling now starts automatically on AC. Leave `eyelinux-cpu adaptive` selected for everyday use. No timer or Terminal is needed. Run `eyelinux-cpu` for a readout or `eyelinux-cpu stock` to restore the previous limits. The [active settings](../adaptive/README.md) and [new measurements](../adaptive/RESULTS.md) supersede earlier CPU setup and energy recommendations here. The material below records a previous configuration.

**Stay on Linux.** The Mac visit supplied the needed references. The largest everyday saving came from leaving the working assistant off the visible workspace, a reduction of about 15 W in eight paired measurements. With stock CPU limits Linux still falls well short on raw CPU throughput. It can already handle some service deadlines better and complete selected work with less measured energy. Battery runtime and overall parity remain open.

| Decision | Evidence from this machine |
| --- | --- |
| Use the local GPU for Qwen4 text | 8.65× the initial Linux generation rate. The optimized path used 66.6% fewer measured joules per identical Linux test job. The Mac is faster at sustained generation. |
| Keep the normal lock for unattended work | Jobs continued when locked. A quiet, locked control measured 4.43 W. If Stay Awake is needed, a quiet workspace measured 7.76 W at the same 120 Hz. |
| Use concurrent independent work when available | A four-target Linux build took 0.526 s instead of 1.148 s. All linked binaries matched. |
| Keep CPU boost opt-in | The normal 18-worker FMA result reached 49% of the High Power Mac reference. The earlier guarded boost trial handled sustained encodes faster. |
| Choose video settings for the task | Linux software finished the generated clip sooner. Apple AVE used 27% less energy on Linux. The Mac hardware encoder is substantially faster. |

[Desktop, video, trackpad and startup](DESKTOP.md) · [Application commands and rollback](README.md) · [Trial ledger](TRIALS.md) · Handoff

## What changed

- The [Qwen4 command](https://github.com/nickyrice04/eyelinux/blob/main/ai/qwen/README.md) uses the same public 35B checkpoint as the Mac. Run `eyelinux-qwen` on AC to keep it loaded for questions in one terminal. Use Ctrl+D when finished. The optimized runtime is private to this tool. It leaves other programs, the system Python installation and all device drivers alone.
- The [GGUF client](https://github.com/nickyrice04/eyelinux/blob/main/ai/reuse/README.md) handles four questions as one batch when their token counts match. The prompt state and the stop conditions remain separate. The local completion and CPU tools use a common session lock. The repaired first-use path passed a simulated fresh login with a missing lock file.
- The [battery dimmer](https://github.com/nickyrice04/eyelinux/blob/main/desktop/dim/README.md) now starts after the compositor environment is available. Its original service had been skipped at login. The service is active and left AC brightness untouched.
- [Background sessions](https://github.com/nickyrice04/eyelinux/blob/main/desktop/away/README.md) can use an empty workspace while the owner deliberately keeps Stay Awake on. This is useful when an actively updating app is left unattended. A normal locked and blanked desktop also kept the jobs running here. Only the lock provides session security.

## What stayed in place

This was one AC visit on the 16-inch J716c, with 18 CPU cores, 40 GPU cores and 128 GB. Linux ran the native 7.3.0-1-58-ARCH kernel with 16 KiB pages. Stock cluster ceilings were 1.992, 1.992 and 1.980 GHz under schedutil. [Automatic CPU boost](../auto/README.md) remains opt-in. None of the new numbers include that boost. The app session has no privilege elevation. There were no boot, firmware, thermal-policy, speaker, lid or system-sleep changes. The screen stayed at 3456 × 2234, 2× scaling, 120 Hz and 240/600 when lit.

## Qwen4 on the Apple GPU

**The optimized Linux path generated 56.68 tokens/s, up from 6.55** on a single 128-position prompt. That is 8.65× the initial Linux rate and 80.2% of the Mac rate. Time to first token fell from 1,149 to 354 ms, a 69% reduction. A 64-token run took 1.47 s. Model startup is separate, about 3.7 s in the lab with a warm file cache. A fresh terminal process also starts Python and verifies its inputs. Keep the interactive client open for repeated questions.

The checkpoint is [Qwen4-35B-A3B-oQ8e-mtp at a6ecad02](https://huggingface.co/mlx-community/Qwen4-35B-A3B-oQ8e-mtp/tree/a6ecad024f2202ba0f0969d5f98d2e4498494619). All 22 files, 62,059,263,408 bytes, were audited against the Mac manifest. This was the same text decoder and weight revision with separate GPU backends. No vision, multi-token prediction or retrieval beyond the 2,048-position budget. No further Mac binary was needed.

The large gain came from overlapping host and GPU work, reading the original packed expert weights in a [dedicated Vulkan kernel](q8/README.md) and reusing a [fixed operation graph](order/README.md). Each token still gets its own input, state and attention length. The implementation that sorted projections by changing the matrix algorithm was faster in one early test but changed scores and one winning token. It was rejected. The selected scheduling change keeps each projection's accumulation order.

| Request | Linux first | Mac first | Linux tokens/s | Mac tokens/s |
| --- | ---: | ---: | ---: | ---: |
| 1 × 128 | 354 ms | 168 ms | 56.68 | 70.66 |
| 1 × 128, 127 cached | 18 ms | 14 ms | 56.94 | 70.20 |
| 4 × 128 | 948 ms | 586 ms | 97.32 | 174.36 |
| 4 × 128, 127 cached | 87 ms | 22 ms | 96.73 | 173.58 |
| 1 × 512 | 887 ms | 568 ms | 44.50 | 70.86 |
| 1 × 512, 511 cached | 50 ms | 15 ms | 50.16 | 70.70 |

These are three repetitions per row with alternating cache order. The rate counts selections after the first and combines all lanes. The fixed-length comparison held back the last input position on both systems. Prompt hashes and work sizes agree. Cross-system output hashes differ, so these rows measure speed for the same inputs and output lengths. All 2,304 Linux selections agreed between the direct 8-bit kernel and the final optimized version. All 384 selections in the single 128-position control agreed with the initial Linux build too. See [the timing table](results/qwen.json) and [replication checks](results/replication.json).

**Answer checks.** All 20 Linux responses, token counts, scores and stop outcomes were preserved. The Mac and Linux returned the same answer text in 19 of 20 cases. Linux scored 15/20 versus 16/20 on macOS. The difference was a JSON record. This small fixed set cannot estimate general model accuracy. On the 39-token arithmetic prompt both systems returned 42 and stopped in all ten tests. Median time to the complete answer was 199 ms on Linux and 93 ms on the Mac, or 36 and 28 ms with 38 positions already cached. On the 128-position Mac control, feeding the final input separately led to a different choice at step 3. The Linux top choice stayed the same for all 64 steps. That distinction matters when comparing a full prompt against a reused prefix.

**Recovery.** Six simulated cancellations stopped a real four-request group at progressively later positions. After each reset, a new question against the retained document produced the expected five token IDs and a stop. No prefix survives the client session. `--verify` provides a slower independent whole-prompt check and falls back to those answers on any disagreement.

### The first word after a pause

With the model already loaded, **Linux answered sooner after five seconds of quiet**. The reverse held for the shorter pauses. The medians below cover eight pairs per pause in the same crossover as the Mac report. Each answer started from fresh decoder state with the same 41-position public question. Every answer had the expected one text token and a stop. No Linux pair reported any process disk reads.

| Pause | Linux first token | Mac first token | Linux immediate repeat | Mac immediate repeat |
| --- | ---: | ---: | ---: | ---: |
| None | 174.8 ms | 79.5 ms | 174.7 ms | 79.5 ms |
| 250 ms | 175.8 ms | 86.8 ms | 174.7 ms | 81.0 ms |
| 1 s | 176.1 ms | 101.5 ms | 174.6 ms | 80.5 ms |
| 5 s | 176.8 ms | 196.2 ms | 174.6 ms | 79.7 ms |

The extra time after a five-second pause was 1.49–2.60 ms across the Linux pairs, compared with 108.36–119.37 ms on the Mac. A busy loop to keep the GPU awake would spend idle power to recover very little time on Linux. No such loop was added.

### Energy to get the same result

**The optimized path used 66.6% less system energy per completed request than the initial Linux implementation.** This result comes from a separate experiment with the same loaded model, input and 64 generated IDs. Each of the six possible orders was used once. The integration includes six seconds after every completion. It excludes loading the weights and never subtracts a guessed idle baseline.

| Linux path | Median time to finish | Median system energy | Lowest to highest |
| --- | ---: | ---: | ---: |
| Original decoder | 12.914 s | 512.37 J | 503.63–525.56 J |
| Submission and built-in operations | 3.328 s | 366.87 J | 365.66–368.08 J |
| Optimized decoder | 1.448 s | 171.19 J | 170.11–171.97 J |

The final path finished about 8.9× as fast in this experiment and used less energy in all six blocks. It can draw more power while active. A shorter run can still use less energy. The [18 original windows](results/expense.json) and the [timing grid](results/qwen.json) use different measurement schedules. This is a Linux-to-Linux change. The Mac's time to complete and joules per output token require their own comparisons.

The sustained experiment used **whole prompts** with 128 input and 128 output positions per request. Here the Linux token hash **matched** the Mac reverse run. Linux produced ten replies in 32.51 s including two short cooling intervals. Measured energy was **1.69 J per output token**, about 6–9% above the Mac's 1.56–1.60. The Mac completed 16 replies per run. The two systems still differ in panel and background loads.

An earlier Linux test with the same ten replies took 41.65 s, including a 16.02 s cooling pause, at 1.74 J per output token. Resting a little sooner kept both pauses under four seconds. The shorter interruptions are the reason for adopting this behavior. One pair gives limited evidence about the precise energy change. Both runs stayed below 79 °C. The client preserves full recovery if temperature reaches 77 °C between questions and stops a worker if it reaches 85 °C.

## Four questions about one document

The [32-group replay](results/qualified.json) used the Mac's trained inventory example and its own validator. Each group started with a fresh request cache, a 1,050-token common document and four 29-token suffixes. All **640 answer tokens and 128 stops** passed. Order rotated for both questions and scheduling policies. Times start before prefill, with the model loaded. Each policy ran eight times, with 23 seconds of recovery between groups. Energy covers the full group plus the first six seconds after it.

| Order | First complete on Linux | All four on Linux | Linux system | All four on Mac | Mac system |
| --- | ---: | ---: | ---: | ---: | ---: |
| One at a time | 1.927 s | 3.011 s | 324.35 J | 2.043 s | 445.3 J |
| Two pairs | 2.005 s | 2.439 s | 305.52 J | 1.868 s | 431.1 J |
| One, then three | 1.931 s | 2.525 s | 305.26 J | 1.876 s | 434.1 J |
| All four | 2.173 s | 2.173 s | 290.01 J | 1.748 s | 421.0 J |

Batching four at once beat serial reuse in every Linux round. The paired median saving was 841 ms and 34.87 J, with a 240 ms delay for the first complete answer. Serving one before the remaining three saved 488 ms and 19.98 J, with just 3 ms extra for the first answer. These are medians of differences. The rows above are separate medians. Grouping is useful when the work is already waiting. The terminal document command returns the whole set together, so it offers the four-lane schedule for equal-length requests.

For these inputs Linux used 31% fewer measured joules than the Mac four-lane run and took 24% longer. Differences in display, desktop activity, backend and power policy matter. During 32 separate twelve-second rests on Linux, draw with the loaded model settled to a median of 8.09 W, ranging from 7.89 to 9.01 W. The process kept its weights in memory without sending fake prompts.

**Answer integrity comes first.** All four scheduling policies above reused the common prefix. In a separate, shorter code lookup, both decoders expanded one answer from a two-character code into a sentence when reusing a prefix. The client therefore uses complete independent prompts by default. Use `--document --batch` for equivalent-length work where small differences are acceptable. Use `--document --batch --verify` to compare against independent generation. That performs the extra work and returns the independent answers. A successful comparison cannot guarantee factual accuracy.

## CPU work and the cost of leaving an app visible

A compiler decision accounted for much of the original integer worker gap. The stock GCC 16.1.1 build changed the order of the loops and used scalar multiplies. Applying `-fno-loop-interchange` to **this source file only** preserved independent elements in the inner loop and enabled NEON. The unmodified build was first reproduced byte for byte. In eight alternating, locked-screen controls the optimized build went from **1,480 to 18,111 blocks/s**, or 12.24×. System energy per block fell from **6.28 to 0.58 mJ** including the six-second recovery. The optimized version consumed more total energy in the fixed eight seconds because it completed more work. Both builds checked all eight salts and met all the deadlines. [Build and loop notes](README.md) describe the scope. No global compiler flags changed.

### The same 131,072 blocks

Each row represents four completed jobs. The first two Linux rows used the same optimized binary. The first timing column is the worker's elapsed time. The first energy column includes each job and the six seconds after it. The second energy column holds total observation time fixed at 15 seconds. These are alternative views of the same jobs.

| Desktop and priority | Finish | Through finish + 6 s | Over 15 s |
| --- | ---: | ---: | ---: |
| Linux, active desktop, charging, normal | 7.233 s | 339.83 J | 382.63 J |
| Linux, empty workspace, normal | 7.222 s | 137.31 J | 152.43 J |
| Linux, empty workspace, background | 7.217 s | 136.00 J | 150.59 J |
| Mac, default | 3.135 s | 219.91 J | 329.25 J |
| Mac, background | 10.434 s | 324.33 J | 295.66 J |

With normal scheduling the Mac completed the job 2.30× as fast. **The conclusion on energy changes with the desktop.** Linux finished at essentially the same speed with either workspace, yet the system used 202.52 J less in the later measurement. These sessions were hours apart. The battery was charging in the first, and full in the second. Fan state and background work also differed. The separate alternating desktop checks isolate that effect more closely. Lowering worker priority barely changed Linux performance. On the Mac, background quality of service had a much larger effect. It is a different scheduling mechanism. No service priorities were changed.

### Thirty minutes at a time

The service had 120 opportunities per second during each of thirty 45-second periods. Each period included another 15 seconds of recovery. Under GPU load each service request included four five-stage 4 MiB chains. CPU and mixed conditions added a separate, unconstrained integer worker. A busy worker that completes fewer blocks can leave time for the service. The table reports both. The p99 is the median of the thirty per-period 99th percentiles. These are **offscreen deadlines**, not displayed game frames.

| Load | System | Timely / 162,000 | Response p99 | Worker blocks/s | Blocks per system J | System W |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| CPU | Linux, original | 162,000 | 0.252 ms | 1,459 | 110 | 9.92 |
| CPU | Linux, optimized | 162,000 | 0.098 ms | 18,142 | 1,309 | 10.38 |
| CPU | macOS | 161,993 | 3.744 ms | 41,821 | 1,007 | 31.15 |
| GPU | Linux, original | 161,141 | 6.720 ms | — | — | 12.86 |
| GPU | macOS | 142,336 | 10.271 ms | — | — | 21.29 |
| Both | Linux, original | 162,000 | 2.974 ms | 1,468 | 82 | 13.47 |
| Both | Linux, optimized | 162,000 | 2.412 ms | 18,234 | 956 | 14.31 |
| Both | macOS | 132,941 | 9.049 ms | 41,752 | 946 | 33.09 |

Linux completed all 648,000 GPU chains in the GPU-only series. Of the 162,000 requests, 859 were late. The optimized mixed series delivered every deadline while running the worker at 43.7% of the Mac's throughput. Its 1% advantage in whole-system worker efficiency is too small to call a repeatable lead. The CPU-only run reached 43.4% of the Mac's rate and 30% more blocks per measured system joule. That difference depends in part on lower desktop power. The Linux reference and optimized series were separated in time and the reference overlapped a background transfer. The controller discarded an earlier interrupted mixed run and started again for the full thirty minutes.

No new battery result follows from these AC comparisons. Linux measured **7.76 W on a quiet workspace, 23.18 W with the active assistant visible and 4.43 W locked with the panel off** in separate two-minute controls. The Mac's two-minute AC reference measured 18.27 W with a different desktop and luminance. The [alternating comparison and practical settings](DESKTOP.md) give a better estimate of the effect of hiding one busy window.

[CPU audit](results/ordered.json) · [All matched runs](results/rechecked.json) · [Trial notes and exclusions](TRIALS.md) · Mac test conditions

### Where the CPU still falls behind

The 85 short compute windows were five repetitions each at the usual 2 GHz ceilings. Estimated single-thread clock was 1.95 GHz here versus 4.48 GHz on macOS in High Power. The ratio tracks the single-thread FMA result closely. That is consistent with a ceiling effect. Different operating systems, compilers, priority mechanisms and power policies prevent assigning the entire deficit to clock speed.

| Short kernel | Linux | Mac | Linux share of Mac rate |
| --- | ---: | ---: | ---: |
| Single-thread FMA | 53.75 GFLOP/s | 122.53 GFLOP/s | 44% |
| 18-thread FMA | 792.85 GFLOP/s | 1,613.2 GFLOP/s | 49% |
| 18-thread integer mix | 153.87 Gop/s | 259.76 Gop/s | 59% |
| 18-thread matrix multiply | 367.06 GFLOP/s | 696.31 GFLOP/s | 53% |
| Single-thread SME FP32 | 1,003.1 GFLOP/s | 2,153.6 GFLOP/s | 47% |
| Single-thread memory copy | 55.88 GB/s | 133.23 GB/s | 42% |
| 18-thread memory copy | 305.21 GB/s | 344.81 GB/s | 89% |

The short pipe round trip favored Linux at 3.57 vs 4.08 µs. The parent-PID syscall favored macOS at 93 vs 241 ns. A dependent 512 MiB pointer chase reached a best 146 ns here and 113 ns there. These are microbenchmarks. They cannot predict the response of a particular editor or browser. Energy attribution to any one short kernel would be unreliable.

**The next high-value CPU experiment stays on Linux.** Use the already validated, opt-in [automatic helper](../auto/README.md) in a normal terminal for a real CPU-heavy job on AC. The prior four-encode trial reduced average completion time from 14.71 to 10.96 s with about 3% lower measured energy. Results on a continuously busy service, short bursts or battery are unknown. Elevation is unavailable inside this app session. The owner asked to keep boost on demand. This visit kept the stock limits, including for every comparison above. The Qwen launcher requires stock limits throughout.

## Local applications

### GGUF tools

On the exact generated b10280 fixture the 128-token generation case reached **399.85 tokens/s on Linux versus 400.58 on macOS**. The 2,048-token input case reached 14,535 vs 14,588 tokens/s. Both were within 0.4%. For 512-token input the results were 15,228 vs 16,922, a 10% gap. These are throughput checks on synthetic weights. The trained 35B model has different results.

The [document client](https://github.com/nickyrice04/eyelinux/blob/main/ai/reuse/README.md) uses a verified local llama.cpp b10280 build. The generated 1B Q4_0 fixture checks scheduling and token consistency. It has no trained knowledge. The Mac used the same fixture and version. The four-lane schedule reduced total time on a warm Linux process from 199.72 to 150.21 ms. The first answer moved from 119.02 to 150.21 ms. The Mac finished in 187.02 and 122.04 ms respectively. Across the 16 Linux processes the tests verified 2,560 token IDs and exercised cancellation. Increasing prompt microbatch size from 512 hurt this workload, so it stayed at 512.

With model loading, process startup and exit included, the four-lane version reduced median duration from 479.64 to 431.90 ms. Energy per launch fell from 32.42 to 28.75 J. All 800 selections agreed across forty fresh launches. Each energy window enclosed five launches and a single six-second recovery. The measurement excluded independent verification. A previous larger prefix test reached 85.096 °C and stopped, so it contributes no results. Shorter, cooler checks verified reuse separately. Use `--batch --verify` with four requests before relying on grouping for a new local model. The application stays separate from the MLX client.

### Storage and commits

For 768 generated 2 KiB records, fully synchronous SQLite WAL commits took 5.419 s one at a time, 697 ms in groups of eight and 206 ms in groups of 32. The corresponding Mac times were 2.813 s, 397 ms and 113 ms. A batch completed much more work per durable commit but raised Linux 99th-percentile commit time from 7.99 to 14.46 ms. This benefits an import where records are already waiting. A live editor must respect the time to confirmation. No durability option, filesystem or application database changed.

For an isolated 4 KiB sparse-read control, keeping each record's components together reduced touched blocks from 48 to 16 and median first access from 4.73 to 1.55 ms. The Mac saw 3.17 to 1.05 ms. The effect on cached requests is different. These are generated objects. The audited 35B weights retain the original physical layout and every file digest.

The storage tests also produced a result close to the Mac. Four sequential readers reached **12,041 MB/s here versus 12,335 MB/s on the Mac**, using large 8 MiB requests to a temporary 1 GiB file. Single-reader throughput was 8,555 vs 10,262 MB/s. Sequential writes lagged at 3,803 vs 8,473 MB/s. For small random reads, issuing eight in parallel raised Linux throughput from 40.2 to 324 MB/s and moved p99 from 135 to 139 µs. The corresponding Mac throughput was 69.3 and 521 MB/s. One small synchronized write took 6.98 ms at the median here and 3.91 ms on macOS. The filesystems and sync APIs differ. All these short trials are sensitive to filesystem and cache state.

### Building independent targets

Four project programs can compile concurrently. I tested the same sources, compiler, `-O3 -mcpu=native` flags, linker inputs and final memory check in each schedule. Each schedule ran four times in alternating order. The [validated results](results/development.json) contain the source and binary hashes. All 32 binaries were byte-identical to the corresponding control outputs, and all eight memory checks passed.

| Linux schedule | Median build and check | Median system energy with 6 s recovery |
| --- | ---: | ---: |
| Serial | 1.148 s | 60.98 J |
| Four independent targets | 0.526 s | 55.39 J |

Parallel work reduced completion time by **54%** and energy by **9%**. The four paired reductions ranged from 596 to 649 ms and 5.15 to 7.10 J. The Mac's serial run took 0.598 s. The Linux parallel schedule crossed that time target. This comparison used different concurrency, compilers, repetition counts and power sources. The Mac was on battery, with much longer rests between jobs.

Use four build slots for these four independent targets. For projects with a correct dependency graph the equivalent options are `make -j4` or `cmake --build build --parallel 4` in the appropriate project directory. Target count, memory, serial dependencies and cooling matter on larger projects. The [local build program](development.py) implements both schedules in temporary directories and runs only the memory smoke check. No global build variable was set.

### Reducing the cost of a short tool call

The dispatch test ran eight bursts of six independent, generated requests. Each of the three schedules ran six times. No actual user request or credential was sent to a tool. Starting one Python worker per request took 1,611 ms of total service time. Reusing a worker for each burst took 273 ms, and keeping one for the session took **46.5 ms**. The Mac's corresponding times were 1,341, 349 and 39.5 ms.

For Linux the 95th-percentile reply time fell from 28.17 to 0.166 ms with session reuse. The comparable Mac medians were 43.13 and 0.343 ms. System cost for the full Linux session including gaps and six seconds of recovery fell from 108.51 to 91.35 J. Short reply times can be dominated by launch overhead, and leaving workers idle also has costs. The interactive Qwen command keeps the model in one process and resets each question. This dispatch result concerns small stateless Python jobs. It does not measure a model's inference rate and does not justify sharing state between users or applications.

## Verification and remaining limits

I replayed [26 completed matched sessions](results/rechecked.json) containing 379 jobs and 511 metric pairs across 20 plans. This includes repeats under different conditions. I also rechecked 198 supplemental energy windows. Counts are checks of the records, not independent experiments. Independent experiments were run one at a time. The mixed series intentionally ran the CPU worker and GPU service together. The workstation stayed on AC throughout the recorded monitor period. All three cluster ceilings and the session display settings were rechecked on return. The original workspace and window focus were restored. The lab supervisor and monitor have stopped.

The model audit covered all 22 files. Each of the five aggregate model reports reproduced its original SHA-256 in two independent replays. The [65 model-independent tests](results/selftest.json) passed, as did both installed model smoke tests, the timed foreground restoration check and [the installation check](installation.py). The trial ledger retains rejected candidates, the earlier prefix thermal cutoff, the interrupted mixed repeat and the earlier multi-lane runtime crash. A process-local runtime setting disables the offending path. The workaround applies only inside this GPU client.

This visit measured synthetic controls and a small number of real use cases. The full long prefix series was dropped after the thermal stop. The separate OpenGL sweep, new hardware video decoding, live palm tests, reboot validation and Linux battery discharge were outside the completed set. Different screen luminance, background tasks, compilers, CPU power modes and graphics APIs remain important. Do not infer total battery life or a general OS ranking from a per-job result.

Retained aggregate handoff · [Reproducing the results](README.md) · [Detailed trials](TRIALS.md)
