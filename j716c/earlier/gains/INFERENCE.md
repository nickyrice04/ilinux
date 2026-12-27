# CPU inference on the M5 Max

## Two different tests

The owner's [Qwen4 35B client](https://github.com/nickyrice04/eyelinux/blob/main/ai/qwen/README.md) runs a trained checkpoint through a dedicated **Vulkan** implementation. The last [audited daily test](../adaptive/RESULTS.md#confirming-operation-after-installing-automatic-scaling) measured 56.94 tokens/s on Linux versus 70.66 on the Mac. It protects performance during GPU work by holding the CPU ceilings at stock, then releases them at the prompt. The CPU tests on this page leave that client alone.

For a CPU workload I used the existing local llama.cpp build, b10280, commit 61881b1f7, with a generated **1B Q4_0** GGUF. These weights exercise real code paths. They cannot show answer quality or predict speed on the 35B checkpoint. All prompts are sequences generated locally from a fixed seed. The [driver](apps/decode.cpp) requests zero GPU layers and no offload of operations or attention buffers. It checks the backend and 2,048-position context, evaluates every prompt and scans every output logit for finite values and the next greedy token. [Validation](apps/decode.py) compares the input and every chosen token across policy changes. It also compares hashes of complete score vectors at three positions for equal worker counts. Plausible text is never treated as a correctness test.

An [earlier accelerated run](../overnight/RESULTS.md#gguf-tools) of the generated fixture used a different execution path and timing boundary. That run achieved 399.85 tokens/s for a 128-step generation case against 400.58 on the Mac. The results below compare CPU configurations with one another. A throughput difference across those two protocols cannot isolate CPU or GPU performance.

**Rate** is the number of incremental steps divided by their total time, including the score scan. The prompt, initialization and shutdown are separate. **p99** is the duration of the 99th percentile step inside each launch, then the median across launches. **Elapsed** includes starting the process, loading, evaluating the prompt, generating and stopping. Each experiment starts a fresh process, although the file may already be in the OS page cache. Energy includes the desktop and other background activity. See the [common method](README.md).

## More CPU workers can be slower

Each row in the first sweep has three runs of one 256-position prompt and 256 incremental steps. The sweep used 24 launches and eight settings. These are the most informative points.

| Workers | Tokens/s | p99 | Elapsed | Finish + 7 s | 17 s |
|---|---:|---:|---:|---:|---:|
| 18 | 65.95 | 68.82 ms | 4.435 s | 227.3 J | 277.4 J |
| 15 | 166.23 | 7.55 ms | 2.067 s | 158.1 J | 225.8 J |
| 14 | 164.65 | 6.28 ms | 2.108 s | 159.0 J | 230.1 J |
| 12 | 160.05 | 6.52 ms | 2.181 s | 160.2 J | 227.6 J |

Across paired starts, 15 workers saved 52.1% of elapsed time and 18.6% of equal-time energy relative to 18. Both use the same CPU policy. In the 18-worker runs, 205 of the 768 steps took more than 20 ms and accounted for **59.9% of decoding time**. At 15 workers this happened once and at 12 it never happened. The 20 ms cut is a way to describe the long tail. It was chosen after seeing the results, and has no special relationship to the display. [Independent tail calculation](apps/stalls.py).

Processing a long prompt is a different operation. For two 1,024-position prompts and 32 steps each, moving both stages to 12 workers increased total elapsed time 4.3% despite doubling generation speed. Using 18 workers for the prompt and 14 for generation instead cut time from 3.777 to 3.236 seconds and reduced energy 3.9% over 19 seconds, in the median of the paired comparisons. These screens establish a useful region. They cannot rank close choices like 14 and 15 for every model.

## Is this a limit of the arithmetic hardware?

In a separate 320-step comparison, the same 18 workers achieved 70.1 tokens/s at default scheduling and 158.8 tokens/s with a per-process maximum utilization hint of 754. The number of steps slower than 20 ms fell from 246 to 5 in 960. System energy over 18 seconds fell 16.6% in the median pair. Twelve unconstrained workers gave 158.5 tokens/s with lower tail latency. No clocks, kernels or weights had to be changed to expose the effect.

A [Linux utilization clamp](https://docs.kernel.org/scheduler/sched-util-clamp.html) can change both placement and frequency selection. There are 12 cores reporting a scheduling capacity of 754 and six reporting 1,024. The clamp also [reduced performance on independent arithmetic](CPU.md#why-i-kept-normal-thread-placement). Applying it across the login session would impose that cost on unrelated work. To check the cause I compared actual per-worker masks, waited for the OpenMP runtime to report the masks and instrumented the run queues in a separate build.

See [the independent matrix acceleration experiment](kai/README.md) for details of the compiler probe and numerical checks.

## Why a value of 754 matters on this machine

The v10 build receipt identifies the Aurora testing release from December 10. Its [source manifest](https://github.com/aurora-silicon/alarm-aurora/blob/testing-20261210.1/sources.json) pins Linux to 84734bd0. I checked that revision and recorded the source hashes and live kernel settings. This identifies the packaging source and confirms behavior on the running system. It does not prove a byte-for-byte kernel rebuild.

* The kernel's [capacity test](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/kernel/sched/fair.c#L6209-L6338) allows a worker to fit a core when its requested maximum utilization is at or below that CPU's original capacity, subject to the other constraints in that function. At **754**, all 12 regular cores meet this condition. At **755**, that shortcut no longer applies to them. The ordinary load estimate can still qualify a worker. The hint is in scheduler capacity units, unrelated to MHz.
* Fit decisions enter [selection of an idle CPU](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/kernel/sched/fair.c#L9064-L9135), [whether short wakeups stay local](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/kernel/sched/fair.c#L9964-L9990) and [whether longer tasks can be rotated between CPU types](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/kernel/sched/fair.c#L15206-L15339). The latter path has a minimum runtime requirement. It would be a mistake to attribute tens of thousands of moves to that mechanism alone. No system-wide scheduler tracing was enabled. The measured change at the threshold, the result of fixing individual workers in place and the time spent runnable give independent checks.
* In this build, [the background utilization cap](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/kernel/sched/core.c#L1750-L1773) only applies automatically to `SCHED_IDLE` among the tested policies. I [checked in disposable child processes](schedule/fingerprint.py). Normal, nice 10 and batch had an effective maximum of 1,024. Idle scheduling gave 754 even though its requested maximum read 1,024. That policy can reduce the opportunity to run whenever another program is active.

[The diagnostic build](apps/queues.py) changes the caller and keeps the CPU inference library. It checks every worker's [OpenMP affinity](apps/binding.py). Twice per process, just after evaluating the prompt and just after all timed steps, it reads [scheduling statistics](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/Documentation/scheduler/sched-stats.rst#L190-L201) and migration counters from its own task directory. No extra reads occur inside a timed step. All threads, including a helper below 0.1% of one core where present, count toward the totals. The program rejects a changed set of workers or the wrong number of active workers. The first two calibration attempts stopped when they found that helper. They are excluded.

On-CPU seconds and time waiting in a run queue are sums across threads. They can exceed elapsed seconds. Run-queue waiting omits time asleep. Time spent spinning at an application barrier can count as running. A migration counts a scheduler move between CPUs, without specifying which CPUs, cache misses or the delay caused by that move.

### What actually happened in the CPU workers

Four interleaved blocks used a 256-position prompt and 320 steps. The counters cover only the 320 steps. Elapsed time and energy cover all activity as above. Each row is a median across four launches. “Moves” is the sum of per-thread migration increments within each launch. “Queue” is total time runnable but waiting. I verified ordinary scheduling, requested clamps, requested time slice where specified, team size and placement masks. The 15-worker case needs no new Linux permissions.

| CPU-only policy | Tokens/s | p99 | Moves | Queue | Running | Elapsed | 18 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| 18, ordinary | 69.9 | 66.65 ms | ~150,850 | 5.889 s | 67.83 s | 5.107 s | 311.9 J |
| 18, maximum 755 | 66.5 | 61.80 ms | ~156,730 | 6.478 s | 71.08 s | 5.371 s | 317.8 J |
| 18, maximum 754 | 158.6 | 18.89 ms | 686 | 0.238 s | 33.84 s | 2.580 s | 260.9 J |
| 18, 100 µs requested slice | 61.1 | 67.14 ms | ~184,220 | 7.436 s | 77.04 s | 5.787 s | 326.6 J |
| 18, one worker per core | 171.8 | 7.44 ms | 0 | 0.066 s | 31.54 s | 2.476 s | 258.1 J |
| 15, ordinary | 166.0 | 6.59 ms | ~5,257 | 0.018 s | 27.15 s | 2.457 s | 257.8 J |

One worker per core increased the generation rate by 106–191% in all four pairs, saving 16.1–21.8% over identical time. At 15 workers the rate increased 130–181%, saving 16.7–21.8%. The first option had the highest median generation rate. The second had no steps over 20 ms in 1,280 steps, versus seven for one worker per core and 303 for 18 ordinary workers. A very short requested CPU time slice made these synchronized workers slower and cost more energy.

I then ran an independent threshold sweep, with **18 workers in every case**, one 128-position prompt and 224 steps. Only the maximum utilization hint changed. Each row is a median of three runs.

| Utilization ceiling | Moves | Queue | Tokens/s | 16 s |
|---|---:|---:|---:|---:|
| 753 | 425 | 0.145 s | 170.6 | 208.4 J |
| 754 | 394 | 0.142 s | 168.1 | 208.1 J |
| 755 | ~109,290 | 4.416 s | 67.2 | 248.4 J |
| 800 | ~112,460 | 4.539 s | 67.7 | 250.0 J |
| 1,023 | ~95,822 | 3.612 s | 75.2 | 242.4 J |
| Ordinary 1,024 | ~104,060 | 3.685 s | 73.0 | 242.9 J |

The break is right at the capacity of CPUs 0–11. At 18 threads there is very little spare scheduling room, and graph operations repeatedly synchronize. The data support an interaction between CPU selection, worker waits and synchronization. They cannot assign an exact fraction of the improvement to a particular kernel function. A different arithmetic task loses speed under the same utilization cap. I left the kernel, global OpenMP settings and CPU affinity alone.

## Does the order of cores matter?

I repeated the 320-step test with four interleaved blocks and verified the workers' actual masks. **Numerical** assigns worker 0 to logical CPU 0 and so on. **Interleaved** moves between the three groups in turn, beginning with a Super core. **Group** lets each worker use any of the six cores in one group and balances the worker count across groups. The 12-worker interleaved case uses four cores from each group. Every input and greedy continuation matched across the six conditions. Per-step times in this section are aggregated across 1,280 steps per row.

| Placement | Prompt tokens/s | Decode tokens/s | Over 20 ms | Elapsed | Finish + 7 s | 18 s |
|---|---:|---:|---:|---:|---:|---:|
| 18, ordinary | 963 | 62.4 | 343 | 5.657 s | 274.4 J | 320.7 J |
| 18, numerical | 859 | 170.0 | 0 | 2.484 s | 181.7 J | 254.5 J |
| 18, interleaved | 935 | 169.0 | 0 | 2.426 s | 183.4 J | 257.2 J |
| 18, group | 1,130 | 161.6 | 12 | 2.468 s | 184.6 J | 257.6 J |
| 12, ordinary | 821 | 158.0 | 0 | 2.623 s | 181.4 J | 253.4 J |
| 12, interleaved | 684 | 155.4 | 0 | 2.710 s | 179.3 J | 250.1 J |

The large gain repeated in both one-worker-per-core orders. Fine-tuning the order gave little extra benefit. An ordinary 12-worker team was competitive in generation and used little energy. The differences in prompt processing are the reason to test a longer context before recommending any setting. The 18-worker numerical order saved 56.3% of elapsed time, 33.8% through recovery and 20.7% over 18 seconds relative to unconstrained 18-worker runs.

## Replacing OpenMP and changing how long workers poll

I [built another CPU library](kai/build.py) with OpenMP disabled at compile time, leaving the matrix package off. A [separate caller](apps/team.py) attaches a persistent ggml pool and checks its parameters. Poll 50 is the original library's polling parameter. It is unrelated to a CPU utilization cap or frequency. The original library with no manually attached pool is the control in the first table. A control with the same pool attachment and a clean OpenMP rebuild are also in the linked report.

A 12-worker comparison and a worker count comparison each used three blocks of six cases, 256 prompt positions and 320 generation steps. These are all CPU-only. Greedy token IDs agreed and score checksums were identical at matching thread counts.

| Library | Workers | Poll | Tokens/s | p99 | Elapsed | 18 s |
|---|---:|---:|---:|---:|---:|---:|
| Existing OpenMP | 12 | — | 158.3 | 6.85 ms | 2.603 s | 255.5 J |
| ggml workers | 12 | 50 | 162.4 | 6.64 ms | 2.559 s | 252.5 J |
| ggml workers | 12 | 1 | 147.1 | 18.28 ms | 2.742 s | 256.2 J |
| ggml workers | 12 | 0 | 143.4 | 19.69 ms | 2.835 s | 256.5 J |
| Existing OpenMP, pool attached | 14 | 50 | 162.5 | 6.59 ms | 2.493 s | 255.5 J |
| ggml workers | 14 | 50 | 166.4 | 6.66 ms | 2.472 s | 254.8 J |
| ggml workers | 15 | 50 | 167.3 | 6.66 ms | 2.439 s | 255.0 J |

Switching libraries at 14 workers saved 0.9% time and 0.2% over equal time in paired medians. The energy difference changed sign between repeats. The 12-worker comparison with the original unmodified caller saved 2.3% time and 0.9% total energy. Cutting the polling parameter to zero hurt latency. Keeping a runtime fork for these results alone has little benefit. No library in the user's application was replaced.

## Longer prompts and longer generation

I checked the simplest change again, letting the scheduler choose freely, keeping the original library and changing only the two worker counts together. Each row uses four launches. Steps over 20 ms are totals across the four launches. Energy covers 18 seconds each time. The prompt has 1,024 positions for the first task and 256 for the second.

| Task | Workers | Prompt tokens/s | Decode tokens/s | Steps over 20 ms | Elapsed | Finish + 7 s | 18 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| 128 new tokens | 18 | 777 | 57.8 | 152 of 512 | 3.815 s | 204.5 J | 266.3 J |
| | 15 | 757 | 140.6 | 0 of 512 | 2.539 s | 166.2 J | 239.6 J |
| 320 new tokens | 18 | 966 | 62.3 | 343 of 1,280 | 5.697 s | 274.8 J | 320.3 J |
| | 15 | 914 | 164.6 | 3 of 1,280 | 2.496 s | 180.6 J | 253.6 J |

With 15 workers, prompt processing gave up 2.5% and 5.3% of its speed. The full jobs saved 33.3% and 56.0% of elapsed time and 10.0% and 20.7% over equal time. Steps above 20 ms accounted for about 59% of the time spent decoding in both 18-worker samples. They accounted for 0% and 1.5% at 15 workers. A workload that processes prompts only needs its own measurement.

Adding a maximum utilization hint of 754 to **15** workers changed median paired elapsed time by +0.1% and −0.7%, and energy over equal time by −0.7% and −0.4%. In each timing comparison the effect changed sign between repeats. At **18** workers the same hint still gave a large recovery. There is little reason to combine the hint and the thread reduction in these tasks.

### Setting prompt and generation workers separately

The longer confirmation repeated two independent 1,024-position inputs with 96 new tokens each, clearing the prompt cache between them. The two inputs share one process and model load. Each row had four launches, 768 total steps. The table gives prompt workers first. Generation rate excludes prompt time.

| Prompt / generation workers | Prompt tokens/s | Decode tokens/s | Steps over 20 ms | Elapsed | Finish + 7 s | 21 s |
|---|---:|---:|---:|---:|---:|---:|
| 18 / 18 | 810 | 64.1 | 190 | 5.785 s | 292.2 J | 363.0 J |
| 15 / 15 | 763 | 140.5 | 0 | 4.328 s | 242.1 J | 326.0 J |
| 16 / 14 | 794 | 139.9 | 0 | 4.233 s | 240.2 J | 324.8 J |
| 18 / 14 | 814 | 139.3 | 0 | 4.171 s | 242.7 J | 327.4 J |
| 18 / 15 | 812 | 140.5 | 2 | 4.170 s | 241.7 J | 326.5 J |

The simple 15-worker choice still saved 25.1% of elapsed time and 10.0% over identical time against 18 for both. For a prompt-heavy workload, using 18 for prompts and 14 or 15 for generation saved **another 3.4–3.7% of elapsed time** versus 15 for both. Energy over 21 seconds changed by less than 0.3% in the paired medians and varied in direction. Neither choice justifies changing all CPU jobs on the desktop.

In the [tested API](apps/decode.cpp), `n_threads` is the generation count and `n_threads_batch` the prompt count. For CPU-only llama.cpp programs with these options, start with `-t 15 -tb 15`. If prompts dominate, compare `-t 14 -tb 18` and verify actual outputs. These switches are for programs that support them. Neither the trained Vulkan client nor the desktop environment was modified to use those settings.

### Can ordinary OpenMP options do the same thing?

In the last placement comparison, `OMP_PLACES=cores OMP_PROC_BIND=close` assigned 18 workers to 18 separate cores. [The check](apps/binding.py) inspected the runtime's mask for each worker and also verified that unrestricted workers could use every core. For one 1,024-position prompt and 128 new tokens, these are medians over four launches.

| Prompt / generation workers | Placement | Prompt tokens/s | Decode tokens/s | Elapsed | 18 s |
|---|---|---:|---:|---:|---:|
| 18 / 18 | Ordinary | 780 | 67.9 | 3.487 s | 260.3 J |
| 18 / 18 | Bound | 818 | 143.6 | 2.443 s | 239.0 J |
| 18 / 14 | Ordinary | 782 | 139.5 | 2.494 s | 238.6 J |
| 15 / 15 | Ordinary | 751 | 140.8 | 2.553 s | 238.2 J |

The placement request saved 29.7% of elapsed time and 7.8% over equal time versus the same unrestricted team of 18. That recovered the large loss without a patched runtime or a custom core list. For a busy interactive system, leaving a few workers out is simpler and keeps placement flexible. Applications with unrelated parallel phases can react quite differently to [the same placement](APPLICATIONS.md#placing-a-worker-on-each-core).

## Did the simple choice hold across repeats?

The [pooled check](apps/recap.py) uses every completed, repeated block with both of the following conditions on the original CPU implementation, unrestricted placement, default runtime and no utilization hint. Each block compares 15 workers for both phases to 18 workers for both. The six series vary prompt length, generation length, repetitions and collection of scheduler diagnostics. The results characterize these scenarios. A pooled median gives a three-block series three votes and a four-block series four. No table mixes the trained client into this comparison.

All **23 of 23** pairs finished earlier and used less energy through recovery and over equal time. Relative to 18 workers, the median pair with 15 finished **35.2% sooner** and used **20.5% less energy through recovery** and **12.7% less over equal time**. The fixed-window saving ranged from 6.8% to 23.4%. The step records show 1,301 of 5,120 steps above 20 ms at 18 workers, compared with **5 of 5,120** at 15. Generated token IDs matched within every block. Consecutive steps depend on one another, so these are counts of stalls, not thousands of independent trials.
