# Why this Mac still measured 70% on one CPU test

This is an 18-thread NEON fused multiply-add rate. All 18 CPUs are usable. A busy chip can execute the same number of instructions per cycle on two operating systems and still finish at different times.

The unchanged [daily comparison](../adaptive/RESULTS.md#the-original-arithmetic-test) gave 794.49 GFLOP/s at stock limits and 1,129.06 with automatic scaling, or 49.2% and **70.0%** of the 1,613.19 GFLOP/s Mac reference. The Mac reference used High Power on AC. Apple documents [Automatic as the usual setting and additional fan capacity in High Power](https://support.apple.com/en-us/101613). We have no paired macOS Automatic run of this test and cannot assign part of the gap to that switch alone.

## How much can better scheduling recover?

I made a diagnostic copy of the original program. Each worker counts its own user-mode cycles and retired instructions, reads its own on-CPU time and checks its result. [The build](cpu/pmubuild.py) verifies the same machine instructions inside the four arithmetic loops. [The analysis](cpu/probe.py) rejects multiplexed groups and checks the expected instruction counts to within 0.2%. A serial dependency chain of 32 adds per iteration measured 1.000 add per cycle within rounding. The implementation uses [perf_event_open](https://man7.org/linux/man-pages/man2/perf_event_open.2.html) on each calling thread.

For this fixed work distribution, throughput factors exactly into four quantities for **each launch**.

`workers × operations per user cycle × user cycles per on-CPU nanosecond × fraction of available worker time on CPU`

The last term counts the sum of worker CPU times divided by the time available if every worker ran from the earliest start to the last finish. It includes uneven finish times and interruptions. Cycles per on-CPU nanosecond is an effective GHz estimate. Kernel execution contributes to the time denominator while only user cycles count. Medians in a row need not multiply exactly. [Full calculation and replay](cpu/causes.py) · aggregate data.

| Diagnostic, 18 workers | Launches | GFLOP/s | Effective GHz | FLOP/cycle | Worker time on CPU | Projected share of Mac rate at 100% occupancy |
|---|---:|---:|---:|---:|---:|---:|
| Stock, short | 6 | 774 | 1.982 | 22.81 | 95.5% | 50.4% |
| Adaptive, short | 6 | 1,123 | 2.879 | 22.85 | 94.4% | **73.4%** |
| Adaptive, longer | 4 | 1,034 | 2.661 | 22.84 | 94.4% | 68.0% |
| Work profile, longer | 4 | 1,128 | 2.878 | 22.78 | 95.5% | 73.2% |

The stock-to-adaptive short comparison increased effective GHz by 45.2%, work per cycle by 0.17% and measured throughput by 45.2%. At 2.879 GHz and the same average work per cycle, filling **every unused worker slot** would take this diagnostic to about 1,184 GFLOP/s. That calculation holds the mix of cores and per-cycle productivity fixed. An application with a different implementation could exceed it. Reaching 1,613 with the observed instruction throughput would take about 3.92 GHz with full occupancy or 4.14 GHz with the observed occupancy. Both numbers are projections. The Mac measurement and the safe daily choice are separate issues.

These are self-calibrating programs. The serial calibration phase can trigger the cool single-worker boost before all threads start. `-s 0.35` and `-s 2` are calibration targets. Neither is a fixed energy budget. When the controller sees sustained parallel demand it requests 2,652 MHz. Six interleaved runs with and without instrumentation gave 1,102 and 1,119 GFLOP/s on 18 threads, and 85.0 and 95.0 on one thread. Setup can move a test on the boost curve. Use the original daily results for comparisons to macOS.

## What the Mac did differently

The owner's 30-minute CPU and mixed controls measured an active Super cluster near 4,599 MHz during each series with one continuous worker. The values are based on active residency across the machine. The CPU-only worker processed 41,821 blocks/s. With the GPU chains it processed 41,752. These are better evidence of what this Mac does under sustained light work than a nominal maximum.

The Mac archive lacks equivalent per-cluster readings for the exact 18-thread FMA run. As an independent check on the scale of the clock difference, [Ars Technica tested the 16-inch M5 Max in HandBrake](https://arstechnica.com/gadgets/2026/03/testing-apples-2026-16-inch-macbook-pro-m5-max-and-its-new-performance-cores/). The six Super cores settled around 3.9 GHz with dips, and the other two groups ran around 4.2–4.3 GHz. This different workload cannot establish the Mac FMA clock, instruction efficiency or energy.

[Apple's XNU scheduler design](https://github.com/apple-oss-distributions/xnu/blob/main/doc/scheduler/sched_clutch_edge.md) describes recommendations by thread group and quality of service, with migration and balancing across clusters. The implementation and tuning of the performance controller on this specific Mac are outside that description. Here Linux runs [schedutil](https://docs.kernel.org/admin-guide/pm/cpufreq.html) inside per-cluster limits. The [installed controller](../adaptive/README.md) makes a load-based request. iLinux retains the actual thermal and fan decisions. The controller has no per-app knowledge.

### Why Linux stops earlier

Linux exposes clock steps as high as 4.380 GHz on the first two groups and 4.608 GHz on the Super group. The installed thermal configuration starts from 2,100 MHz. The groups accept only particular steps, so the thermal manager applies ceilings of 1,992, 1,992 and 1,980 MHz at stock. The automatic requester asks for more headroom while programs work. A 2,964 MHz request permits up to 2,964, 2,964 and 2,880 MHz. With sustained parallel work, the daily 2,652 MHz request permits 2,652, 2,652 and 2,580 MHz. The [driver readings](README.md#what-the-controller-readings-tell-us) are distinct from the effective clocks estimated with cycle counters. A listed step alone says little about the energy or temperature of sustained work at that frequency.

There is direct evidence from earlier tests of this laptop. In the [original 18-thread loop](../cpu/RESULTS.md#how-much-the-unchanged-test-recovered) a temporary 3,500 MHz request reached 79.6% of the Mac rate after settling. At that same request, [a separate software encode](../cpu/RESULTS.md#what-the-same-video-cost) used 734 J over 24 seconds versus 667 J at stock and reached a median peak of 79.4 °C. A separate [4,044 MHz single-worker allowance](../adaptive/RESULTS.md#selecting-the-daily-single-thread-ceiling) exceeded the lab cutoff in mixed use. I kept the thermal manager, cooling policy and daily 3,696 MHz light-work option in place. The software and clock comparisons below stay within the installed choices.

## Why I kept normal thread placement

The two six-core groups on CPUs 0–11 and the Super group on 12–17 do different amounts of work per cycle. In the pinned diagnostic, integer throughput per cycle on one CPU was about 3.87 vs 5.45. The single-worker FMA medians on the first and Super groups were 20.12 and 31.99. Light package preparation was present during part of that survey. It is used for instruction-level clues only.

I then ran 72 further jobs with the same work per thread. These are medians of six launches per cell. A smaller [utilization clamp](https://docs.kernel.org/scheduler/sched-util-clamp.html) applied only to each test child. Linux reports CPU capacities of 754 and 1,024. The clamp changes scheduler and frequency hints, so the comparison cannot isolate the cost of a single migration.

| Policy | FMA GFLOP/s | FMA thread migrations per launch | FMA worker time on CPU | Integer Gop/s |
|---|---:|---:|---:|---:|
| Normal | 1,076 | 2,020 | 97.9% | 205 |
| Utilization maximum 754 | 961 | 19 | 87.4% | 186 |
| Each worker pinned to a different CPU | 851 | 0 | 81.1% | 182 |

Reducing migrations cost 10.6% or 20.9% of FMA throughput. When the blocks are fixed in advance, fast workers can finish and sit idle while another worker determines completion. Changing how an application distributes its work is a separate experiment. The alternate assembly kernel also uses a different register pattern, so its score cannot replace the original C score.

## Doing the same amount of work

The [equal work runner](cpu/finite.py) calls [the existing checked kernels](../cpu/work.c) 29,700 times, for 5,979.47 GFLOP per process. All parts must match the original C result and the sum must equal 2,989,735,056,000. Each comparison includes four interleaved blocks with a new process and automatic cooldown for each entry. The first energy column includes the process and the following seven seconds. The second integrates a fixed 17 seconds from process start. Both include the entire machine. A shorter run can finish before delayed energy registers, and the sensor updates more slowly than a worker. The fixed interval offers a second check. Medians below are by condition. Percentage changes are the medians of changes within blocks.

| Same C loop | Seconds | GFLOP/s | Finish + 7 s | 17 s | Peak °C |
|---|---:|---:|---:|---:|---:|
| Stock | 7.578 | 790 | 230.7 J | 252.2 J | 53.8 |
| Efficient | 6.479 | 926 | 228.3 J | 259.4 J | 55.6 |
| **Adaptive** | **5.738** | **1,045** | **234.7 J** | **272.5 J** | **58.2** |
| Work | 5.221 | 1,152 | 239.1 J | 282.6 J | 61.3 |

The work profile finished 9.9% sooner than adaptive, but used 2.2% more through recovery and 3.4% more over equal time. The equal-time increase ranged from 2.0% to 5.9% across the four blocks. Adaptive itself has a real cost in this test compared with stock. This is why a blanket promise of higher clocks at unchanged energy would be misleading.

| Work distribution or implementation, adaptive | Seconds | GFLOP/s | Finish + 7 s | 17 s |
|---|---:|---:|---:|---:|
| Equal tiles, C | 5.773 | 1,038 | 233.4 J | 269.9 J |
| Dynamic queue, C | 5.632 | 1,067 | 232.9 J | 273.2 J |
| Dynamic queue, C, pinned | 5.517 | 1,088 | 227.8 J | 267.0 J |
| Equal tiles, C, second series | 5.719 | 1,048 | 235.2 J | 274.5 J |
| Eight-way unroll, rotating registers, queue | 4.920 | 1,220 | 215.2 J | 259.9 J |
| Same, pinned | 4.913 | 1,223 | 211.5 J | 257.1 J |

With the queue, faster workers take more tiles. That changes the effect of pinning. The C queue with pinning raised throughput by about 4% compared with evenly divided work, with mixed energy results. The [generated instruction sequence](../cpu/generate.py) with the pinned queue improved throughput 16.7%, reduced wall time 14.1%, and saved 10.3% through recovery and 6.8% over equal time. The freely scheduled version came within 0.3% of that throughput and saved energy in all four blocks too. The changes live in this workload. No task has to run pinned to benefit from automatic CPU scaling.


A fourth series asked whether the faster code changes the clock decision. The optimized version reached 1,226 GFLOP/s in adaptive and 1,351 with the higher sustained setting. Work cut elapsed time by 9.1%, but cost 2.9% more through recovery and 3.7% more in the fixed interval. The direction was identical in all four blocks on both energy measures. At a fixed CPU policy, code improvements saved energy. Moving that same code to the next sustained setting consumed more. I left the automatic profile on adaptive.


## Direct comparison with the continuous Mac worker

The strongest check uses the 45-second integer worker from the recorded Mac control. I alternated the original Linux program with [a diagnostic build](graphics/workclock.py) that measures the worker's own time and cycles. Each row below summarizes four starts with 15 seconds of recovery per start. Each Linux row met all **21,600 of 21,600** 120 Hz checks. The Mac used 30 such intervals in each run. The mixed version runs a chain of GPU compute operations alongside the worker. The Mac uses Metal and Linux uses the existing ordered Vulkan path. A check exercises a deadline. It does not represent a frame displayed by a game.

| Run | Blocks/s | Active GHz | Blocks/s per GHz | Active system W | Blocks per system J including recovery |
|---|---:|---:|---:|---:|---:|
| Mac CPU | 41,821 | 4.599 | 9,094 | 34.11 | 1,007 |
| Linux CPU | 28,381 | — | — | 14.22 | 1,629 |
| Linux CPU with counters | 28,538 | 3.086 | 9,247 | 14.28 | 1,636 |
| Mac mixed | 41,752 | 4.599 | 9,078 | 36.75 | 946 |
| Linux mixed | 28,035 | — | — | 19.35 | 1,221 |
| Linux mixed with counters | 28,100 | 3.037 | 9,252 | 18.94 | 1,253 |

The uninstrumented Linux jobs reached **67.9%** and **67.1%** of their matching Mac rates. With counters on, the effective frequencies were **67.1%** and **66.0%** of the Mac Super cluster's active frequency. The worker spent about 98.7% of the interval running. Work per GHz was within 2% of the Mac in both cases. The Mac estimate uses active residency of a cluster and Linux measures cycles of one thread, so matching ratios support a clock explanation without establishing equal instructions per cycle. They cannot be used as exact clock readings for the separate 18-thread workload.

In this comparison the original Linux jobs returned 62% and 29% more blocks per whole-system joule. The displays, other processes and power profiles were different. The totals are useful for the owner's two actual setups, but attributing those percentages to the CPU or OS in isolation would require controlled background conditions. [Recompute](graphics/why.py) · results.


### Did forcing the single worker onto faster cores help?

An eight-second screen kept the clock counter, added two launches for each alternative and verified 960 deadlines per launch. The ordinary worker sustained 28,071 blocks/s and 3.034 effective GHz. Restricting it to CPUs 12–17 delivered 27,534 and 2.976 GHz. Both needed about 106,770 user cycles per block. A minimum utilization hint of 760 reached 28,366 blocks/s and a shorter 200 µs slice reached 28,584. None of these differences can explain the gap to 41,821 on the Mac.

The 754 maximum that helped the fully occupied inference case moved this single worker the other way, down to 20,280 blocks/s. Keeping it entirely on CPUs 0–11 reduced throughput to 14,096. The display workload still met its deadlines. Given the small positive changes, short screen and possible losses in other work, I kept normal placement for individual tasks.

## Can the faster code pay for a higher clock?

I ran a direct comparison in all six orders to avoid combining percentage differences across sessions. Each of the 18 launches checked the same 29,700 work units and final checksum. **Optimized** means the eight-way unrolled version with rotating registers, dynamic work allocation and a worker per core. The work profile changes the sustained allowance to 2,964 MHz. Each job starts at idle ceilings. These are the independent medians. Changes in the text come from the paired blocks.

| Calculation and profile | Seconds | GFLOP/s | Finish + 7 s | 17 s | Peak °C |
|---|---:|---:|---:|---:|---:|
| Original C, adaptive | 5.756 | 1,041 | 232.1 J | 268.4 J | 58.7 |
| Optimized, adaptive | 4.914 | 1,225 | 210.1 J | 254.9 J | 59.1 |
| Optimized, work | 4.436 | 1,351 | 214.5 J | 263.4 J | 62.1 |

* At the daily setting the software change saved **14.6% time**, 9.3% through recovery and 5.2% over equal time. All six blocks improved on all three measures.
* Against the original C at daily settings, the combination saved **22.9% time**, 7.3% through recovery and 2.1% over equal time. All six blocks improved on all three. The equal-window reduction was modest, from 0.8% to 2.9%. The median paired rate improvement was 29.7%.
* Against the **same optimized code** at daily settings, the extra allowance saved 9.8% time at the expense of 1.7% more energy through recovery and 2.7% more over equal time. Both energy costs increased in all six pairs. The rewrite supplied the saving. The higher ceiling spent part of it.

For application developers, the useful change here is distributing independent tiles as workers become available and measuring instruction scheduling in the arithmetic loop. The program needs independent units and a way to preserve its numerical guarantees. This test cannot upgrade a packaged application or revise the 70% matched score. The higher profile was temporary. The daily profile is adaptive.
