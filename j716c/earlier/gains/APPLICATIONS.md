# Linux applications under automatic CPU scaling

The target is the combination of elapsed time, energy through recovery and energy over an identical period. One setting may help a few stages and hurt an entire job. Each launch starts at the normal idle ceilings. [How to read the tables](README.md) · [CPU inference](INFERENCE.md) · [Native and translated graphics](GRAPHICS.md) · [Compiling projects](DEVELOPMENT.md).

## Engine workloads

The [private packages](tools/apps.py) are for the experiment only. The [engine runner](apps/engine.py) uses native AArch64 processes, a temporary home, a read-only program tree and generated inputs. They run without audio, a network connection, a window or access to user projects. These are real headless engine jobs. They are useful proxies for automating content creation. They do not time navigating a Blender viewport, playing a game, importing user projects or running the Godot editor.

* [Blender Cycles 4.3.2](apps/render.py) renders a 768 × 480 image on CPU at 72 samples per pixel. Geometry, lighting, materials and the camera are created inside Blender. The test decodes the resulting PNG, checks its dimensions, computes a digest from the pixel buffer and requires agreement across launches. Total time includes startup, scene creation, rendering, output and shutdown.
* Godot 4.6.3 repeats a GDScript spatial test 1,200 times. Each step splits 294,912 generated spatial queries into 144 tasks, synchronizes using WorkerThreadPool, and checks the results. The whole simulation has one reference checksum per comparison. Godot's task count parameter does not guarantee a specific number of active cores.
* The daily CPU profile is the control. The utilization hints change only the child. The 754 and 755 requests straddle the smaller Linux CPU capacity. The work profile temporarily allows a higher sustained ceiling. Performance controls are restored automatically between modes. A setting seen only twice is a screen for interesting candidates. It needs additional evidence before a daily change.


### Thread count and scheduling

Blender and Godot each completed two blocks of eight launches. Within each program all 16 outputs matched. The per-program detail column is render-only time for Blender and the 99th percentile duration of a simulated step for Godot. The decision uses the complete job.

| Test | Condition | Elapsed | Detail | Finish + 7 s | 19 s |
|---|---|---:|---:|---:|---:|
| Blender | Daily, default workers | 5.093 s | 3.702 s | 231.4 J | 291.4 J |
| | 12 workers | 6.500 s | 5.327 s | 258.9 J | 306.7 J |
| | 16 workers | 5.275 s | 4.119 s | 238.5 J | 296.8 J |
| | Utilization maximum 754 | 5.388 s | 3.698 s | 236.0 J | 295.0 J |
| | Work profile | 4.914 s | 3.326 s | 240.7 J | 302.6 J |
| Godot | Daily, default workers | 6.305 s | 5.465 ms | 283.1 J | 333.0 J |
| | 12 tasks | 8.404 s | 7.117 ms | 311.0 J | 342.5 J |
| | 16 tasks | 6.565 s | 5.414 ms | 289.8 J | 337.0 J |
| | Utilization maximum 754 | 5.981 s | 4.803 ms | 281.4 J | 334.4 J |
| | Work profile | 5.921 s | 5.763 ms | 295.2 J | 349.5 J |

The work profile allowed Blender to render 10.1% sooner. The complete job saved 3.5% of time and used 3.8% more energy over the same interval. On Godot the complete job saved 6.1% of time and used 5.0% more energy. Moving to 12 workers, which avoided stalls in CPU inference, added 27.6% and 33.3% to elapsed time in the two programs. The utilization hint was promising only in Godot. No limit was applied to the user's desktop or projects.


### Does a different automatic profile help?

These follow-ups each use four complete orders. All 32 Blender launches across the screen and follow-up returned the same pixel digest. The 32 Godot launches returned the same checksum. Stock means the regular Linux ceilings without lifting them. The daily setting is adaptive. Efficient asks for up to 2,304 MHz on sustained parallel work, adaptive 2,652 MHz and work 2,964 MHz. Those limits are requests. See the [controller settings](../adaptive/README.md).

| Application | Setting | Elapsed | Render or p99 step | Finish + 7 s | 19 s | Peak °C |
|---|---|---:|---:|---:|---:|---:|
| Blender | Stock | 6.652 s | 4.929 s | 228.6 J | 275.7 J | 54.0 |
| | Efficient | 5.605 s | 4.268 s | 230.6 J | 286.2 J | 56.1 |
| | **Adaptive** | **4.954 s** | 3.719 s | 229.7 J | 291.4 J | 58.9 |
| | Work | 4.927 s | 3.367 s | 240.8 J | 304.0 J | 62.7 |
| Godot | Stock | 7.753 s | 6.282 ms | 267.6 J | 304.1 J | 56.9 |
| | Efficient | 6.820 s | 5.622 ms | 274.6 J | 318.9 J | 59.7 |
| | **Adaptive** | **6.236 s** | 5.202 ms | 280.6 J | 329.9 J | 62.8 |
| | Adaptive, maximum utilization 754 | 5.987 s | 4.954 ms | 276.3 J | 328.0 J | 62.1 |

Compared with stock Linux, the automatic setting saved **25.8%** in Blender and **19.6%** in Godot. The corresponding energy changes were +0.5% and +4.7% through recovery, or +5.7% and +8.5% over the same 19 seconds. The daily profile delivers a real speed increase in both engines and incurs a measurable cost over a fixed interval.

* In Blender, moving from adaptive to the higher work profile saved 9.8% inside the renderer, but **only 0.1%** across the job in paired comparisons. The whole-job change ranged from a 3.2% improvement to a 2.1% slowdown. Work increased equal-time energy 3.5–4.9% in every pair. An agent rendering a long animation can see a different balance of startup and rendering costs.
* In Godot, the 754 hint saved 2.9–4.2% of elapsed time and 0.4–1.0% of equal-time energy versus adaptive across all four pairs. The p99 effect went in both directions. The small energy difference may be lost in desktop variation. In experiments on a similar synchronized simulation, a developer can compare `uclampset -M 754 -- godot --headless ...` against an ordinary launch. This is specific to the measured CPU capacities. It would be a poor default for an editor, a game with one busy thread or an entire login session.

The headless test executables are isolated lab copies. Neither engine was installed globally. A comparison against macOS needs the same projects and engine versions.

## Do the CPU inference results generalize?

The [synthetic work loop](schedule/phases.c) runs one short serial calculation followed by three parallel loops with the same worker count. They update 32-bit vectors, test a spatial condition and combine integer results. Each iteration depends on the last one. The end checksum has to match even when the runtime, compiler, number of threads, wait behavior or worker placement changes. The [runner](schedule/wait.py) records the intended start, actual start, completion, CPU time and work rate.

I used [two builds](schedule/compile.py) of the same source. GCC uses `-mcpu=native` and GNU libgomp. The private Clang build uses `-mcpu=apple-m5` and LLVM libomp. Comparisons between the two include both code generation and runtime behavior. Within each build, only the command's environment or scheduler hints change.

* [GNU's spin count](https://gcc.gnu.org/onlinedocs/libgomp/GOMP_005fSPINCOUNT.html) gives the number of active wait iterations before waiting passively. It has no fixed duration.
* [LLVM's block time](https://openmp.llvm.org/design/Runtimes.html#kmp-blocktime) is a time setting. I compared the default to values including 200 microseconds and 1 millisecond.
* In the unpaced test each job completes 8,500 iterations over 131,072 items. The short paced test uses the same operation 840 times at 120 Hz. The heavier paced test runs 720 iterations at 120 Hz on 196,608 items, with double the inner loop count and more serial work. Here p99 includes the delay from each scheduled start and every completion after the following deadline counts as late. No image is presented. A duration near 7 or 6 seconds can hide missed deadlines.

### Waiting between parallel operations

Each row summarizes three launches. CPU seconds are summed across all threads and can exceed wall time. For the paced jobs the table shows total missed deadlines across the three starts. Energy uses 16 seconds for short bursts, 17 seconds for heavier paced work and 19 seconds for uninterrupted work. Each build has its own control.

| Test | Build and wait | Elapsed | CPU seconds | p99 | Late | Equal time |
|---|---|---:|---:|---:|---:|---:|
| Short bursts | GNU default | 7.005 s | 36.4 | 4.22 ms | 0/2,520 | 144.8 J |
| | GNU, 10,000 spins | 7.014 s | 16.3 | 4.02 ms | 0/2,520 | 142.0 J |
| | LLVM default | 7.005 s | 117.9 | 0.95 ms | 1/2,520 | 355.6 J |
| | LLVM, 1 ms | 7.014 s | 24.9 | 2.72 ms | 0/2,520 | 151.5 J |
| | LLVM, 200 μs | 7.007 s | 30.2 | 4.15 ms | 3/2,520 | 145.5 J |
| Heavier, paced | GNU default | 6.004 s | 23.5 | 4.28 ms | 0/2,160 | 154.0 J |
| | GNU, 50,000 spins | 6.007 s | 28.4 | 6.49 ms | 0/2,160 | 155.9 J |
| | LLVM default | 6.010 s | 101.4 | 2.29 ms | 0/2,160 | 325.8 J |
| | LLVM, 1 ms | 6.021 s | 33.0 | 3.68 ms | 0/2,160 | 161.7 J |
| | LLVM, 200 μs | 6.026 s | 22.5 | 3.20 ms | 0/2,160 | 155.1 J |
| Uninterrupted | GNU default | 3.198 s | 52.9 | 1.32 ms | — | 224.4 J |
| | GNU, 10,000 spins | 3.916 s | 46.7 | 0.73 ms | — | 210.4 J |
| | LLVM default | 2.969 s | 52.2 | 0.65 ms | — | 238.1 J |
| | LLVM, 1 ms | 2.971 s | 52.3 | 0.67 ms | — | 236.9 J |
| | LLVM, 200 μs | 3.500 s | 58.5 | 0.71 ms | — | 249.2 J |

The LLVM default spent nearly 118 CPU seconds inside seven seconds of wall time. That means the process occupied the equivalent of almost 17 cores even though the application only needed 120 updates a second. With a 1 ms block time the short test used **57.4% less equal-time energy** and the heavier test used **50.4% less** than LLVM default. This saved energy in every pair. The 1 ms runs met 4,680/4,680 deadlines, but the median p99 response increased by 1.77 and 1.39 ms respectively. The 1 ms setting barely changed uninterrupted time, while 200 μs cost 17.9% there.

For a program using LLVM libomp that wakes up frequently, compare `env KMP_BLOCKTIME=1ms ./program` with its own default and verify the full deadline distribution. A tighter budget can benefit from active waiting. The machine uses GNU libgomp for its system OpenMP workload here. LLVM libomp 23.1.7 was private to the test. Its energy saving does not apply to every program on Linux. For GNU, reducing the count to 10,000 saved just 1.5% over equal time in the short paced case and added 22.1% wall time to the uninterrupted case. I left both runtime defaults alone.

## Image filtering and text recognition

I used [generated images and a generated page](apps/desk.py) with the installed ARM64 programs. These jobs exercise GNU OpenMP in real command-line workflows. The filter performs 20 separate ImageMagick launches, each generating and transforming a 1,920 × 1,080 gradient and producing a 1,280 × 720 RGB result. The text test performs three Tesseract launches on a generated 24-line English document. I verified the output hash across processes. The text also matched the source after normalizing whitespace. No personal documents or photos entered the tests.

The filter screen and OCR screen each had three interleaved blocks of six settings. These examples show why CPU seconds alone can be misleading. Here CPU time is the sum charged to the applications, excluding their small Python launcher.

| Job | Setting | Elapsed | CPU time | Finish + 7 s | Equal time |
|---|---|---:|---:|---:|---:|
| Filter | Default | 4.333 s | 36.25 s | 171.6 J | 221.5 J / 17 s |
| | Passive wait | 4.439 s | 32.77 s | 171.3 J | 219.2 J |
| | At most 12 | 4.528 s | 36.79 s | 174.8 J | 221.5 J |
| | At most 16 | 4.424 s | 36.50 s | 174.2 J | 223.1 J |
| OCR | Default | 3.112 s | 8.80 s | 112.3 J | 179.8 J / 18 s |
| | At most 3 | 3.663 s | 8.51 s | 118.3 J | 181.1 J |
| | At most 2 | 3.702 s | 6.14 s | 116.6 J | 179.2 J |
| | At most 1 | 4.453 s | 4.31 s | 125.1 J | 181.2 J |

The one-thread OCR option used 50.9% fewer CPU seconds but took 43.6% longer, with 11.1% more energy through recovery and 0.7% more over 18 seconds. A single worker may make sense when distributing multiple documents across several processes. That would require a separate batch comparison. Passive waiting saved 1.2% equal-time energy on filtering with a median 2.5% time penalty. The evidence did not support imposing either choice broadly.

## Worker count, placement and the scheduler

These follow-ups use the same generated data. The local utilization limit means `uclampset -M 754` on the test child only. Binding means `OMP_PLACES=cores OMP_PROC_BIND=close` on that launch only. The [inference results](INFERENCE.md#why-a-value-of-754-matters-on-this-machine) motivated both choices. All LLVM comparisons in this section keep a block time of 1 ms. They use the matching LLVM control from the same series.

In three more uninterrupted blocks, moving from 18 to 15 GNU workers **added** 6.4% to elapsed time. Using all 18 with the utilization limit saved 8.3% of time, 6.4% through recovery and 2.9% over 20 seconds. All three blocks favored it on all three measures. Using 15 with the limit also improved elapsed time by 4.9% against the original 18 and reduced the p99 iteration from 1.35 to 0.47 ms. On LLVM the limit saved 2.6% of elapsed time. The 0.9% equal-time energy saving changed sign between repeats.

In the heavier 120 Hz test, each of the six choices met all **2,160** deadlines. Using 15 GNU workers lowered p99 from 4.31 to 2.45 ms, a 43.2% paired reduction. CPU seconds fell by 6.9% and equal-time energy by 0.7%. The latter was a small difference in the two quieter blocks and 5.8% in the first, when pre-launch activity was higher. All three are included. With 18 GNU workers the utilization limit alone changed p99 by less than 1% and the paired median of equal-time energy by under 0.1%. In the LLVM comparison that limit changed p99 by +0.7% and equal-time energy by −0.4%. The best GNU count depends on whether the job has a deadline or can run continuously.

In four ImageMagick blocks, the same utilization limit made all four jobs slower, by 5.8–12.5%. It changed equal-time energy by −5.0% to +3.5%. A limit of 15 workers alone added a median 4.0% to total time. Combining the two added 13.4%. In four Tesseract blocks, the utilization hint changed time by −0.5% in the paired median, with individual changes from −3.5% to +6.1%, and changed equal-time energy by under 0.1%. These jobs did not benefit the way the tightly synchronized CPU decoder did.

### Placing a worker on each core

I alternated ordinary placement and the OpenMP core binding request at 18 workers. Each of the four conditions appears in each of four blocks in each test. The p99 and slowest columns are medians of within-launch durations. I checked the actual worker masks separately in the [CPU inference test](INFERENCE.md). Here the intervention is requesting that behavior from the runtime.

| Test | Runtime and placement | Elapsed | p99 | Slowest | Finish + 7 s | Equal time |
|---|---|---:|---:|---:|---:|---:|
| Uninterrupted | GNU, ordinary | 3.239 s | 1.32 ms | 2.47 ms | 150.3 J | 234.5 J / 20 s |
| | GNU, bound | 2.695 s | 0.57 ms | 3.82 ms | 135.7 J | 224.9 J |
| | LLVM, ordinary | 3.101 s | 0.68 ms | 2.43 ms | 164.1 J | 251.8 J |
| | LLVM, bound | 3.229 s | 0.85 ms | 4.18 ms | 168.5 J | 254.7 J |
| 120 Hz | GNU, ordinary | 6.000 s | 4.21 ms | 4.45 ms | 119.5 J | 154.0 J / 17 s |
| | GNU, bound | 6.002 s | 2.63 ms | 5.88 ms | 119.5 J | 153.9 J |
| | LLVM, ordinary | 6.011 s | 3.24 ms | 3.87 ms | 127.6 J | 162.1 J |
| | LLVM, bound | 6.011 s | 3.59 ms | 5.00 ms | 127.8 J | 162.5 J |

Binding in the uninterrupted GNU loop saved 16.8% of time and 9.8% of energy through recovery. It saved a median 4.1% over the same 20 seconds, but one pair used 1.3% more. The slowest iteration got worse in all four pairs. For repeated bulk operations, this command-local choice deserves a trial. It gave little comparable benefit on LLVM. At 120 Hz all four choices met 2,880 deadlines each. Binding changed median paired equal-time energy by less than 1% for either runtime. GNU p99 usually improved while its slowest iteration usually got worse. There is no basis here for a general gaming or desktop override.

The bound image filters and bound OCR illustrate a tradeoff. Four pairs per comparison returned identical outputs. Binding saved 5.3% of equal-time energy in filtering and 3.5% in recognition, but median paired time rose by 8.1% and 4.6%. The two alternate spin counts on the bound image filters still took longer. The ordinary application defaults remain in place.
