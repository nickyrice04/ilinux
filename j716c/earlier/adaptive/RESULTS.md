# Automatic load response on the 16-inch M5 Max

**Leave `eyelinux-cpu adaptive` selected.** The CPU service is enabled at boot. On AC with the display on and the Balanced power profile selected, it raises the frequency limits under load and releases them at idle. The owner does not need to start jobs through a wrapper or renew a session. [Status, controls and removal](README.md) include a one-command way to go back to the original CPU limits.

The familiar **49%** measured 18 threads doing one kind of floating-point arithmetic at the original Linux limits. It is useful for checking that specific gap. It does not describe the whole system. The Mac controls are from the same computer in macOS High Power. Linux ran on AC, in Balanced, with Ethernet and the internal 120 Hz display on. The screen brightness remained at 240/600.

The [current profile](#daily-performance-and-energy) reached **70.0% on 18 threads and 81.0% on one thread** in that test. Its higher limits are temporary. The [half-hour check](#idle-power-and-automatic-scaling-over-half-an-hour) confirmed that a new job could still raise them without operator action.

## Why the original number was 49%

At the previous [single-thread clock check](../cpu/RESULTS.md#why-the-mac-comparison-came-out-at-49), one core did 27.57 GFLOP/s per estimated GHz on Linux and 27.37 on macOS. The Linux frequency estimate was 1.95 GHz to the Mac’s 4.48 GHz. On Linux the startup service requests 2.1 GHz for the whole chip and the driver rounds that down to just under 2 GHz. All 18 CPUs were available. That ceiling was active on a cool machine, before any thermal slowdown. Automatic response lifts it when the work calls for it.

The initial 4,044 MHz setting reached [72.2% of the short Mac result](#how-far-the-cpu-got) for 18-thread arithmetic, up from 49.5% in its stock control. [Repeating the job](#speed-after-the-first-burst) gives 64.6% late in the set. The [higher 3.5 GHz experiment](../cpu/RESULTS.md) used more energy at equal time and approached the test temperature limit. The clock estimate for one core does not tell us the simultaneous speed of all three groups.

## What changed

| Activity | CPU ceiling requested on AC |
| --- | --- |
| Idle, ineligible or on battery | Original 2,100 MHz request. The three groups can reach 1,992 / 1,992 / 1,980 MHz. Their normal minimum is 300 MHz. |
| One busy core, cool, low system power | Up to 3,696 MHz for at most 2.1 seconds per burst with `short` timing. The last group tops out at 3,648 MHz at this request. |
| Other short bursts and lighter work | Up to 2,964 MHz |
| Sustained parallel work | Up to 2,652 MHz. Thermal checks can lower it further. |

These are upper bounds. Linux still chooses the operating frequency of each cluster. Readings from [CPUFreq](https://docs.kernel.org/admin-guide/pm/cpufreq.html) are not independent clock measurements. The controller changes a request. The existing iLinux thermal manager retains control of the hardware and fans. The owner installed reversible service overrides. The original programs are intact. No change to sudo permissions, firmware or the boot partition was required.

The [selected timing](cadence/README.md) can request an initial 2,304 MHz step after one qualifying sample. Sustained parallel work keeps its existing rules. The shorter burst reduced median time spent running 15 brief tasks from 9.994 to 9.367 seconds, with nearly identical energy across 54 seconds. During mixed work the same choice delivered 3.9% more CPU work per system joule than the original timing.

The other persistent change is **reduced motion in supporting apps and websites**. This can remove decorative transitions and smooth scrolling. It leaves the display refresh rate, Hyprland animations, video, keyboard and pointer settings as they were.

## Daily performance and energy

These daily results use `adaptive`, `short` timing, the 3,696 MHz extra allowance, cool wakeups on and reduced motion. Stock runs used the same desktop and binaries with CPU increases disabled. Individual job comparisons start from the original limits. The longer tests also include consecutive jobs. The comparison uses this owner's Mac in High Power and Linux in Balanced, both on AC. The sections following the daily results document the earlier experiments, including settings that have since changed.

### Idle power and automatic scaling over half an hour

In eight quiet minutes I alternated four one-minute windows per profile and discarded the first eight seconds of each. The visible desktop averaged **10.63 W on adaptive and 10.65 W on stock**, with zero charging current. The difference of 0.02 W is smaller than the variation between windows. No boost occurred in the measured intervals. The kernel reported 99.3% idle time across the 18 CPUs on adaptive, and all three minimums were at 300 MHz throughout its measured samples. The CPU requester itself used 0.75% of one core on adaptive and 0.04% at stock. These measurements include the running desktop and observer.

In a separate 31 minutes and 55 seconds at the daily setting, I started a calculation and a video export, ran 30 one-minute mixed workloads, then repeated the calculation and export. Matching launches were separated by 1,858 seconds. The [observer](#how-the-long-checks-work) issued no CPU control commands. **All 34 jobs raised the limits and returned to stock**, with a median delay of 0.287 s after exit and a maximum of 0.304 s. Samples were at most 0.100 s apart. No setting changed, neither service restarted and the peak temperature was 68.97 °C. This directly tests the concern about having to renew a session. Startup at the next ordinary boot is a separate check.

Each mixed minute includes 45 s of CPU and GPU work paced at 120 Hz, one independent integer worker, and setup and recovery. The 30 complete Linux minutes exclude 4.20 s of gaps between cycles. I compared them with the same Mac in High Power.

| Mixed workload | Linux daily | macOS High Power |
| --- | ---: | ---: |
| On time out of 162,000 | 162,000 | 132,941 |
| Median of the per-minute 99th percentile response times | 2.30 ms | 9.05 ms |
| Median worker blocks/s | 27,897 | 41,752 |
| Whole-system energy over 30 minutes | 33,783 J | 59,566 J |
| Worker blocks per system joule | 1,112 | 946 |

Linux delivered **66.8% of the worker rate** and **17.5% more worker blocks per system joule**. The worker runs for a fixed time, so the Mac completed more work. These are application deadlines for an off-screen test. They do not measure displayed frames, physical input lag or battery life. Linux used Vulkan and macOS used Metal. Power profiles, desktop activity, screen brightness and telemetry differed. The Linux GPU counter advanced in only 11 of 30 intervals. Completion checks covered all 648,000 Linux GPU chains. I used those checks and the application timestamps to evaluate the result.

The first attempt stopped before any timed work because the preflight itself briefly raised the limits. The observer now records setup and waits for five consecutive stock samples before the quiet baseline. The completed run includes that setup in the elapsed session time.

### The original arithmetic test

I ran the same NEON fused multiply-add benchmark on Linux under both profiles. The short results pool the first five runs on one thread, the first five parallel runs and 15 additional runs of each. The Mac comparison is the median of five launches. These programs calibrate their iteration counts before recording speed. Each rate is in GFLOP/s.

| Threads | Stock | Daily | Mac | Daily relative to Mac | Faster than stock |
| --- | ---: | ---: | ---: | ---: | ---: |
| 18 | 794.49 | **1,129.06** | 1,613.19 | **70.0%** | 20/20 pairs |
| 1 | 54.33 | **99.21** | 122.53 | **81.0%** | 19/20 pairs |

The original 49.2% result reproduced on stock. The automatic profile raised throughput by **42.1% with 18 threads and 82.6% with one**. The middle half of the adaptive results covered 1,108.38–1,149.13 GFLOP/s for 18 threads and 92.09–100.71 for one. The one-thread median of the first five runs was 110.54 GFLOP/s, compared with 99.17 for the next 15. The earlier timing produced 69.3% and 65.7% of the Mac rate in its own 20-run series. Separate sessions can have different background activity. The [interleaved timing tests](cadence/README.md#short-calculations-and-native-builds) are a stronger comparison of the three timing choices.

In four groups of seven consecutive launches per profile, the last three in each group gave a median of 1,046.87 GFLOP/s for 18 threads and 83.06 for one. Those rates are **64.9% and 67.8% of the short Mac scores**. The Mac did not run the same seven-launch series. The Linux parallel launch includes a serial calibration phase that can qualify for a higher ceiling. Once all 18 workers have run for several samples, the normal limit is lower.

### Time and whole-system energy

The calculation used 1,650 fixed work units per thread. The video used system FFmpeg with x264 medium and 16 encoding threads on a generated 1080p30 source. All 32 encodes produced the expected compressed output hash. Each row shows the median for stock followed by the daily result. The first three rows each have four pairs. The last has two pairs of six consecutive exports.

| Work | Seconds | Joules through finish + 7 s | Joules over equal time |
| --- | ---: | ---: | ---: |
| One thread | 5.77 → 3.61 | 151.69 → 129.82 | 196.70 → 197.95 over 17 s |
| 18 threads | 7.54 → 5.74 | 255.29 → 255.57 | 281.34 → 300.96 over 17 s |
| One 2,400-frame export | 14.86 → 11.37 | 469.37 → 460.04 | 492.64 → 524.55 over 24 s |
| Six exports | 89.13 → 68.05 | 2,457.36 → 2,391.13 | 2,596.91 → 2,761.02 over 109 s |

**All 14 pairs finished sooner. All 14 used more energy over equal time.** On one thread the job took 37.4% less time, used 14.4% fewer joules through recovery and added 0.6% over 17 seconds. On 18 threads the time saving was 23.9%, energy through recovery was within 0.2% and the 17-second cost rose 7.0%. Six exports finished 23.7% sooner, with 2.7% less through recovery and 6.3% more over the same 109 seconds. The controller prioritizes responsiveness on AC. A job mix heavy on parallel work will pay more for that choice. The reduced-motion saving measured in a separate desktop experiment is excluded from these CPU comparisons.

### Where the gap varies

The remaining short compute tests use five runs per setting. The speed ratio is inverted for latency. The last column compares the daily Linux result with the same Mac.

| Work | Stock | Daily | Mac | Relative speed |
| --- | ---: | ---: | ---: | ---: |
| One-thread integer mix, Gop/s | 10.55 | 17.86 | 20.72 | 86.2% |
| 18-thread integer mix, Gop/s | 153.99 | 215.81 | 259.76 | 83.1% |
| One-thread small matrix product, GFLOP/s | 27.54 | 46.72 | 58.14 | 80.4% |
| 18-thread small matrix product, GFLOP/s | 363.65 | 531.06 | 696.31 | 76.3% |
| One-thread SME FP32, GFLOP/s | 999.57 | 1,777.63 | 2,153.55 | 82.5% |
| Quicksort, million values/s | 7.64 | 11.19 | 23.25 | 48.1% |
| Parent PID call, ns | 241.72 | 208.23 | 92.81 | 44.6% |
| Pipe round trip, µs | 3.551 | **3.519** | 4.081 | **116.0%** |

Out of 124 adaptive commands in the short compute, additional arithmetic and memory comparisons, 119 showed a raised limit during the job. Every one of those returned to the original ceilings. The median observed delay after exit was 0.287 s and the maximum was 0.386 s. Sample spacing was about 90 ms. The five jobs with no increase were all pipe round trips. Even at stock this test ran faster than the Mac reference. The cross-check lists these exceptions. The highest observed temperature in the ten daily comparisons was 68.87 °C.

### Memory bandwidth with 18 threads

The three original pairs and seven additional pairs used the same program and Mac reference with `stream -t 18 -m 1024 -r 10`. The table pools the ten per-command medians for each Linux setting. Adaptive exceeded stock in all ten pairs for each operation. The extra seven pairs are outside the 124-command count above.

| Operation | Stock GB/s | Daily GB/s | Mac GB/s | Daily relative to Mac |
| --- | ---: | ---: | ---: | ---: |
| Copy | 301.78 | 325.82 | 344.81 | 94.5% |
| Scale | 300.31 | 323.64 | 350.84 | 92.2% |
| Add | 277.37 | 304.47 | 330.08 | 92.2% |
| Triad | 277.29 | 303.77 | 333.53 | 91.1% |

This short process includes startup and part of the clock rise. In the smaller six-thread test, ordinary placement reached only 44.6% of the Mac copy rate. [Spreading the six workers across all three clusters](#spreading-six-workers-across-the-chip) doubled throughput in separate tests. The same placement hurt other jobs, so only the optional array helpers use it.

An initial attempt selected stock while a previous boost was still settling. The observer stopped before the first command and the original profile was restored. The retry waited for the automatic profile to return to the original limits before selecting stock. All stock checks stayed in force.

### One worker doing the Mac's fixed amount of integer work

The Linux test and Mac reference timed 131,072 blocks on one ordinary-priority worker. The process waited six seconds before receiving its start signal. Each block was checked and all 16 Linux runs produced checksum 17,465,344. I used the previously optimized Linux build of the original source with GCC loop interchange disabled. The Linux and Mac builds differ. Each row shows medians of four jobs.

| Configuration | First 512 blocks | All blocks | Joules through finish + 6 s | Same 15 s |
| --- | ---: | ---: | ---: | ---: |
| Linux stock | 28.08 ms | 7.218 s | 165.12 | 183.96 J |
| Linux daily, ordinary placement | 28.11 ms | 4.672 s | 140.95 | 187.98 J |
| Linux daily, worker on CPU 17 | 28.10 ms | 4.493 s | 139.00 | 187.22 J |
| Linux daily, worker on CPU 11 | 36.61 ms | 5.943 s | 151.23 | 184.11 J |
| macOS High Power, default priority | 20.35 ms | 3.135 s | 219.91 | 329.25 J |

The first 512 blocks normally completed before a frequency increase. For the whole task the daily policy shortened time by **35.3%**, cut energy through recovery by **14.6%** and added **2.2%** over equal time versus stock. Its speed was **67.1% of the Mac rate**, with 35.9% fewer whole-system joules through recovery in the measured sessions. Power mode, visible applications, screen brightness and system telemetry differ. This comparison cannot isolate processor efficiency. Pinning to one faster core cut elapsed time by a further 3.8% and changed equal-time energy by less than 0.5%. The slower placement cost more time. The system scheduler retains all choices.

### Short builds with 30 seconds between starts

In the spaced build study, 16 alternating one-minute intervals each had two native builds. Each cycle compiled the same four C programs with `cc -O3 -mcpu=native -pthread`, then ran the short memory test. All 128 linked programs matched the earlier Linux SHA-256 hashes. Build time excludes setup of the Python driver and temporary directory. Energy includes the complete process. Each row has eight build times and four one-minute windows.

| CPU mode and schedule | Median build and test | Per launch + 7 s | Per minute |
| --- | ---: | ---: | ---: |
| Stock, serial | 1.122 s | 92.83 J | 652.10 J |
| Daily, serial | 0.944 s | 91.05 J | 651.14 J |
| Stock, four at once | 0.525 s | 85.08 J | 647.30 J |
| Daily, four at once | 0.448 s | 84.40 J | 648.41 J |

Automatic CPU scaling cut the time by **15.8% for serial builds and 14.7% for parallel builds**. The energy difference over equal time was under 0.2% for either schedule. All 16 adaptive launches showed a rise and then a return to stock within 0.30 seconds of process exit. Building independent targets together saved 52.6% of time on the daily profile. This depends on correct dependencies. No global make or compiler setting changed.

The Mac comparison ran the same sources serially with Apple Clang 21 on battery, with a median of 0.598 s over 20 cycles. Here Linux used GCC on AC. The parallel Linux run crossed the serial Mac time. Different compilers, power sources and concurrency preclude a claim about operating-system speed or battery life.

### Six exports with the efficient encoder

I compared 48 full encodes in four adjacent pairs on the final profile. Each six-export set used either system FFmpeg at stock or [`eyelinux-ffmpeg --efficient`](../cpu/codec/README.md) on the automatic profile with the same x264 arguments and 16 threads. The efficient option uses the private GCC build and restricts this process to CPUs 0 through 11. Other applications can still use every CPU. All compressed packet hashes matched. The system encoder, library search paths and the commands used by other apps are unchanged.

| Six exports | Seconds | Frames/s | Finish + 7 s | Same 109 s |
| --- | ---: | ---: | ---: | ---: |
| System encoder and stock | 89.32 | 161.2 | 2,464.17 J | 2,605.36 J |
| Efficient encoder and daily | 73.60 | 195.6 | 2,241.39 J | 2,548.36 J |

**The combination saved 17.6% in time, 9.0% through recovery and 2.2% at equal time.** Every pair favored the efficient option on all three measures. Equal-time savings were 1.5–2.4%. Peak temperature was 68.71 °C and the original ceilings returned a median 0.29 seconds after the last program exited. The service was automatic. The encoder option was explicit. Ordinary FFmpeg on the automatic profile completed a different series in 68.05 seconds, so that remains the faster option here.

## Selecting the daily single-thread ceiling

I lowered the extra allowance from 4,044 to **3,696 MHz** after longer trials. The next table compares two lower ceilings on the same installed services with the original seven-second burst duration. I later kept the 3,696 MHz ceiling and [shortened the duration to 2.1 seconds](cadence/README.md).

| Single-thread ceiling | Four calculations | Energy to finish + 7 s | Same 34 s | CPU blocks/s with graphics | Blocks per J | Median cycle peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3,240 MHz | 15.69 s | 309.65 J | 428.77 J | 25,707 | 1,048 | 60.7 °C |
| **3,696 MHz** | **14.83 s** | **297.78 J** | **427.94 J** | **27,777** | **1,101** | 65.2 °C |

The fixed-work test repeated four 332.19 GFLOP calculations per case. All 32 results matched. Four alternating pairs of graphics and CPU work used one background worker, four graphics chains and 45 active seconds per minute. All 43,200 deadlines were met. Values are medians of four per ceiling except for blocks per joule, which divides total blocks by total system energy.

At 3,696 MHz the calculations finished 5.5% sooner on the median. Energy over 34 seconds was within 0.2% and the individual pairs varied in both directions. With graphics active, CPU work per second was 8.1% higher and work per system joule was 5.0% higher, at a 1.5% increase in median energy per minute. The hottest sample in either series was 67.65 °C. Both settings had occasional [automatic pauses at stock](#why-the-extra-allowance-sometimes-pauses). That time counts in the results.

The three-way trial initially finished five cycles per ceiling. During the next 4,044 MHz cycle the thermal manager withdrew permission at 71.62 °C. About a second later the direct temperature reached 74.01 °C while the limits were already at stock. The lab stopped at its 73 °C cutoff. The system reported no hard, down or sensor-loss event. I excluded this incomplete trial from the table, kept the same test threshold, and reran the lower options. An earlier CPU-only attempt captured one more in-flight 2,304 MHz step while a request was dropping. The observer now checks that step directly and requires the following stock state within 0.11 s of the sample.

The 4,044 MHz results later in this report preserve what the earlier tests measured. They explain the progression of the work. All current results in the daily comparison use the selected 3,696 MHz option on adaptive, and the stock control has no boost.

## Why measure energy twice?

Some jobs finish sooner but consume more power when active. The first energy number integrates whole-system power from program start through completion and recovery. The second includes the same length of time for every option, so it also counts the extra idle time a faster job leaves. Neither is CPU-only energy. The AC sensor does not measure battery life. Sensor reports update more slowly than the controller samples them, so small numerical differences and per-kernel energy estimates are unreliable.

### One thread

This section and the application experiments below record the earlier settings during tuning. The parallel ceiling is unchanged. The single-thread option in the earlier runs varied by experiment.

Four balanced groups of four tests each ran the same 332.19 GFLOP calculation. All checksums matched. The controller was already running, and each process began at the original limits. These are medians. All 16 cases · First sweep of six levels

| Maximum single-thread request | Seconds | Through finish + 7 s | Same 17 s |
| --- | ---: | ---: | ---: |
| Stock | 5.769 | 157.87 J | 204.47 J |
| 2,964 MHz | 4.085 | 139.26 J | 205.18 J |
| **4,044 MHz** | **3.132** | **130.00 J** | **205.99 J** |
| 4,608 MHz | 3.038 | 132.14 J | 209.28 J |

The initial 4,044 MHz tier cut completion time by **45.7%** and energy through recovery by **17.7%** versus stock. The equal-time measurement increased by **0.75%**. Across the four groups the time saving ranged from 44% to 47%. The higher tier saved about another 94 ms on the median and cost more energy by both definitions. The peak reported temperature in the first two-way sweep was 71.26 °C at the highest level. The lower setting also recovered the stock limits in a median 0.24 s after the work ended.

The extra allowance is selective. Two 18-thread checks with it off and with 4,608 MHz permitted for one thread saw no extra single-thread requests during parallel work. The short benchmarks start with a single-thread calibration step, which can trigger a brief higher request before all the threads start.

### Compiling the project

The build test compiled and checked four existing C targets four times per case, in 16 interleaved cases. All **256 linked programs** matched their earlier Linux hashes. Only the memory smoke check was executed. Median times include the Python launches and temporary directories.

| Setting | Time for four build cycles | Through finish + 7 s | Same 17 s |
| --- | ---: | ---: | ---: |
| Stock | 5.162 s | 152.70 J | 207.59 J |
| 2,964 MHz | 4.418 s | 146.31 J | 209.41 J |
| **4,044 MHz** | **4.440 s** | **145.36 J** | **208.10 J** |
| 4,608 MHz | 4.618 s | 148.27 J | 208.77 J |

The 4,044 MHz configuration saved 14.0% in elapsed time and 4.8% through recovery. The equal-time difference was 0.25%. Extra clock speed above 2,964 MHz provided little additional benefit on these short compiler processes. Independent targets can also [build concurrently](../overnight/RESULTS.md#building-independent-targets).

## Desktop and video

With ChatGPT and a terminal visible, eight alternating observations showed **19.43 W with normal motion and 11.85 W with reduced motion**. Mean CPU activity fell from 0.60 to 0.17 busy cores. Before the change, the CPU minimums equalled their ceilings throughout the observed windows. With reduced motion, all three minima were 300 MHz in 98.4% of samples. This result depends on visible apps and activity. Other desktops can have a much smaller saving. The [G17 driver](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/drivers/gpu/drm/asahi/g17/feed.rs#L107-L118) can raise a CPU minimum during GPU work. These observations do not isolate the contribution of any single driver path.

The 16 alternating encodes used system FFmpeg, the same 2,400 frames of synthetic 1080p30 video, x264 medium, CRF 20 and 16 encoding threads. Every Linux packet hash matched. This test preceded the extra single-thread option. Four complete groups included each setting once.

| Desktop and CPU | Finish | Through finish + 7 s | Same 24 s |
| --- | ---: | ---: | ---: |
| Previous motion, stock | 14.554 s | 652.88 J | 700.19 J |
| Reduced motion, stock | 14.955 s | 481.90 J | 505.97 J |
| Reduced motion, 2,304 MHz sustained | 12.907 s | 476.46 J | 523.94 J |
| **Reduced motion, 2,652 MHz sustained** | **11.350 s** | **467.42 J** | **532.04 J** |

Together the changes finished **22.0% sooner**, consumed **28.4% fewer joules through recovery** and used **24.0% less energy over the same 24 seconds** than the previous visible desktop. The CPU contribution is smaller. Holding reduced motion fixed, adaptive scaling cut time by 24.1%, saved 3.0% through recovery and **increased equal-time energy by 5.2%**. The savings from reduced motion more than covered this cost here. They will not necessarily do so in a different app.

A second test of sustained ceilings found the higher 2,964 MHz setting saved a further 0.85 seconds but used more energy by both measures. The [earlier 3,500 MHz trial](../cpu/RESULTS.md) increased the equal-time cost by about 10% and reached 80.1 °C. I kept the 2,652 MHz parallel tier.

### Sustained work before the timing change

The longer trial followed the first single-thread change. For the final profile, use the [daily comparison](#time-and-whole-system-energy). It used four runs in stock, adaptive, adaptive, stock order. Each one encoded six of the same 2,400-frame jobs consecutively with the standard system program. **All 24 hashes matched.** The screen stayed on with reduced motion. Each column is a median of two observations. No temperature or fan rule was bypassed.

| Mode | Six jobs | Average frames/s | Finish + 7 s | Same 109 s |
| --- | ---: | ---: | ---: | ---: |
| Stock | 89.35 s | 161.2 | 2,506.75 J | 2,650.63 J |
| Adaptive | 68.00 s | 211.8 | 2,434.63 J | 2,825.49 J |

Adaptive finished **23.9% sooner** and used **2.9% less through recovery**. Equal-time energy went up **6.6%**. The last encode remained as fast as the first, at 11.26 versus 11.43 seconds. The first two clusters spent 99.3% of active samples at a 2,652 MHz ceiling. The stock limits returned after 0.19 and 0.29 seconds. Peak temperature was 67.64 °C and both fan readings remained zero. Longer or hotter jobs can throttle further. These figures illustrate the CPU tradeoff even after the independent desktop saving.

### Reserving the six fastest cores for other apps

I compared several process-only CPU assignments without changing the service or the number of x264 threads. In the 14-run screen, limiting the private encoder to CPUs 0–11 consumed less energy than unrestricted execution. Assigning it to CPUs 6–17 or spreading 14 or 16 workers across the three groups provided little benefit. The kernel remained free to use every CPU for other apps.

The 16-run follow-up used four balanced groups on the same reduced-motion desktop. All 16 software encodes produced the same SHA-256 digest. The screen brightness, 2,400 input frames, quality setting, 16 codec threads and recovery times were identical. The selected CPU profile was already active when each adaptive run began.

| Encoder and CPU choice | Finish | Finish + 7 s | Equal 24 s |
| --- | ---: | ---: | ---: |
| System FFmpeg, stock | 14.813 s | 482.66 J | 505.85 J |
| Existing private x264, adaptive, all CPUs | **11.207 s** | 457.96 J | 524.37 J |
| Existing private x264, adaptive, CPUs 0–11 | 12.316 s | 445.92 J | 499.43 J |
| Experimental Clang x264, adaptive, CPUs 0–11 | 11.949 s | 437.13 J | 495.62 J |

The established build on 12 CPUs saved **16.9% in time, 7.6% through recovery and 1.3% over equal time** versus the original CPU and encoder. The direction held in all four groups. The equal-time margin is small. Versus the existing private encoder using all CPUs, the 12-core version cost 9.9% more time, saving 2.6% through recovery and 4.8% over equal time. During the encode, activity on the six fastest cores averaged about 0.14 busy cores with this placement compared with 3.46 without it.

The new Clang build passed 14 shorter format checks and did well here. Its independent 1,440-frame test produced 60,273,896 bytes versus the Linux reference of 60,272,926 bytes. This shows different output, without establishing a quality difference. I excluded this option. The selected encoder remains the verified GCC version.

The independent comparison switched to 1,440 frames, 10 Mb/s, GOP 30, no B frames, and four seconds of recovery. Every one of the 12 CPU streams matched the 60,272,926-byte reference. The 12-core version took 5.84 seconds and 233.10 J through recovery against 7.00 seconds and 248.90 J for the system build at stock. Equal-time energy over 24 seconds was 394.06 vs 396.98 J. Three of four groups favored the 12-core option on that last measure. Treat this as close to even. Using all cores with the private library took 5.28 seconds, 242.46 J through recovery and 408.68 J over 24 seconds.

**Available as `eyelinux-ffmpeg --efficient`.** This optional switch restricts just that process tree. It never widens an inherited CPU assignment. The normal command keeps all available cores. The installed program passed all 14 additional output comparisons in both modes. See the [encoder guide](../cpu/codec/README.md) for usage and rollback. The default CPU service runs independently, including for standard system FFmpeg.

### Building while an export runs

The first multitasking trial started four short builds at 1.25, 3.75, 6.25 and 8.75 seconds during each of 12 exports. Each build launched the ordinary compiler for four independent targets, linked the binaries, and ran a smoke test. The foreground command always had all 18 CPUs at normal priority. All 48 builds finished while the video process was active. All 192 binaries and 12 video packet hashes matched their respective references.

The stock system averaged 639 ms for the per-export median foreground command, versus 512 ms with automatic CPU scaling. The optional `eyelinux-ffmpeg --efficient` encoder reached 484 ms. Lowering the export’s priority by ten nice levels gave essentially the same 512 ms with all cores. When combined with the CPU restriction, priority had inconsistent effects on the median command and changed fixed-time energy by less than 0.1%. There is no automatic priority change. The measured wait is for a real foreground build. It does not measure pointer or display latency.

#### Repeating the multitasking test

The 16-export follow-up used four balanced groups. It verified all 256 linked binaries, 64 smoke tests and 16 packet hashes. Each foreground launch was within 0.30 ms of its target. The lab checked which CPUs the export could use, plus the priorities of the export and the foreground launcher, before each build.

| Background export | Foreground command | Slowest of four | Export | Finish + 7 s | Same 27 s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stock, system | 640 ms | 641 ms | 14.88 s | 487.93 J | 543.75 J |
| Adaptive, system | 513 ms | 516 ms | 11.44 s | 475.07 J | 570.04 J |
| Adaptive, private | 513 ms | 518 ms | 11.29 s | 464.00 J | 561.00 J |
| Adaptive, private `--efficient` | 485 ms | 510 ms | 12.35 s | 452.70 J | 537.04 J |

The two foreground columns use the median across exports of the typical and slowest command in each. With ordinary system FFmpeg, automatic scaling cut the foreground wait **19.8%** and video time **23.1%**, cut energy through recovery **2.6%** and raised equal-time energy **4.8%**. The optional encoder with `--efficient` cut build time **24.2%**, video time **17.0%**, completion energy **7.2%** and equal-time energy **1.2%** versus stock. All four groups agreed on the direction for all four measures.

Restricting the private encoder to 12 CPUs freed much of the fastest cluster. The median activity on those six cores fell from 3.56 to 0.38 busy cores over the full command. Foreground builds were 5.4% quicker on the median, with individual differences of 1.1% to 10.3%. Video export took 9.4% longer. The highest observed temperature in this trial was 59.36 °C. For background exports while working, the installed `--efficient` option is useful. For a single export in a hurry, keep all cores available.

### Hardware video on the same clip

I also tested the existing Apple AVE device on an independent series of 16 exports at 1,920 × 1,080, 30 frames/s, GOP 30, 10 Mb/s target, no B frames. The screening trial included one and two filter threads and different buffer counts. The follow-up used four groups of four with the test order rotated. Both these Linux paths used the same 1,440 source frames. Every output matched the appropriate earlier Linux file by SHA-256.

| Encoder and CPU policy | Seconds | Frames/s | Finish + 4 s | Same 24 s |
| --- | ---: | ---: | ---: | ---: |
| AVE, stock | 13.67 | 105.3 | 215.66 J | 287.25 J |
| AVE, adaptive | 14.05 | 102.6 | 213.83 J | 279.16 J |
| AVE, adaptive, one filter thread and 8 buffers in each queue | 12.39 | 116.2 | 199.70 J | 287.35 J |
| Private software x264 on CPUs 0–11, adaptive | 5.85 | 246.0 | 231.72 J | 389.73 J |

With NV12 and the same automatic profile, the AVE queue change finished **11.8% sooner** and saved **6.6% through recovery**. It used **2.9% more energy over 24 seconds**, a rise in all four groups. An unusual 10.33-second stock run is included. Its elevated CPU minimums coincided with higher system power. The four AVE stock times ranged from 10.33 to 14.36 seconds. That variation makes small speed differences hard to interpret.

The software path finished in less than half the time of the 8-buffer AVE setup. AVE used **26.3% less energy at equal time** than the software path. The two encoders produce different files. The earlier [frame and quality checks](../overnight/DESKTOP.md) for these exact Linux streams found a mean SSIM of 0.99779 at 9.326 Mb/s for AVE, compared with 0.99859 at 10.045 Mb/s for x264. Mac VideoToolbox completed its version in 2.87 seconds. The Mac and Linux hardware files, priorities and desktop states differ. That remaining speed gap warrants driver work if hardware export becomes a priority. No device, encoding or firmware default changed.

A final 14-run placement check kept the one-thread filter and eight buffers per queue. I limited FFmpeg alone to different CPU groups, then reversed the order. Unrestricted placement had the shortest median time at 12.51 s and the lowest median energy through recovery at 196.99 J. The fastest single observation was 11.84 s on CPUs 14 and 15. Repeating that run took 13.67 s. Restricting the process to CPU 2 saved 2.8% at equal time and took 12.4% longer. I retained ordinary placement. To reproduce just the queue choice in an AVE export, the [exact arguments](clip.py) use `-filter_threads 1` before the input, then `-c:v h264_v4l2m2m -num_output_buffers 8 -num_capture_buffers 8 -pix_fmt nv12` on the output.

## How far the CPU got

This first comparison used the 4,044 MHz option. It uses the same single-thread commands and same parallel commands as the Mac. The original Linux executables, OS scheduler and the same profile settings were used throughout this set. Each of the 17 workloads ran five times on stock and five times on adaptive. Their order alternated and reversed. Every launch started with stock limits. Each row shows the median speed. The last column measures speed relative to the Mac, inverting the ratio for latencies.

| Test | Threads | Stock | Adaptive | Mac | Adaptive / Mac |
| --- | ---: | ---: | ---: | ---: | ---: |
| NEON FMA, GFLOP/s | 1 | 54.52 | 106.56 | 122.53 | **87.0%** |
| NEON FMA, GFLOP/s | 6 | 325.76 | 484.56 | 687.39 | 70.5% |
| NEON FMA, GFLOP/s | 12 | 560.05 | 773.81 | 1,160.39 | 66.7% |
| NEON FMA, GFLOP/s | 18 | 798.24 | 1,164.53 | 1,613.19 | **72.2%** |
| Integer mix, Gop/s | 1 | 10.64 | 18.32 | 20.72 | 88.4% |
| Integer mix, Gop/s | 6 | 64.04 | 95.83 | 114.94 | 83.4% |
| Integer mix, Gop/s | 12 | 108.06 | 159.82 | 191.12 | 83.6% |
| Integer mix, Gop/s | 18 | 154.74 | 218.97 | 259.76 | **84.3%** |
| Small matrix product, GFLOP/s | 1 | 23.23 | 49.67 | 58.14 | 85.4% |
| Small matrix product, GFLOP/s | 6 | 142.16 | 233.79 | 323.41 | 72.3% |
| Small matrix product, GFLOP/s | 12 | 258.06 | 368.41 | 523.04 | 70.4% |
| Small matrix product, GFLOP/s | 18 | 369.36 | 534.00 | 696.31 | 76.7% |
| SME arithmetic, GFLOP/s | 1 | 999.21 | 1,752.57 | 2,153.55 | 81.4% |
| Quicksort, million values/s | 1 | 7.68 | 9.93 | 23.25 | 42.7% |
| Parent PID call, ns | 1 | 241.07 | 218.81 | 92.81 | 42.4% |
| Pipe round trip, µs | 2 peers | 3.546 | **3.542** | 4.081 | **115.2%** |

At 18 threads, the same executable now performs **45.9% more** floating-point work per second on the short test than the stock control. The 49.5% stock result reproduced the older 49.1% finding. Clock limits still explain much of the gap. The dependency-chain estimate on one thread went from 1.95 to 3.00 GHz against 4.48 GHz on macOS. That estimate is workload-specific. The kernel moves threads, and each command calibrates its loop count before the timed part. Very short or irregular tasks can finish before a ceiling rises. For instance, the five adaptive single-thread FMA trials ranged from 77.2 to 125.1 GFLOP/s. All 85 adaptive calls returned to stock, in a median of about 0.29 seconds in each series. Some calls never raised the ceiling.

The tier change takes time. In the parallel tests, 42 of 45 adaptive commands qualified for the single-thread tier during their serial phase. At the change to parallel work, the trace sometimes caught more than four busy cores while a limit was still above 2,964 MHz. It lasted no more than two consecutive samples in this dataset. Sampling is about every 0.09 seconds and cannot establish a precise maximum duration. A job that is parallel throughout behaves differently.

### Speed after the first burst

For each of one thread and 18 threads, eight groups contained seven consecutive launches of the original Linux FMA executable. Four groups used each setting. The late figure is the median of the last three launches in each group, then the median of those four values. These are Linux measurements compared with the same short high-power Mac control. There is no matching Mac series of seven consecutive launches.

| Work | Stock first | Adaptive first | Stock late | Adaptive late | Adaptive late / Mac |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 thread, GFLOP/s | 54.19 | 88.50 | 54.15 | 101.33 | 82.7% |
| 18 threads, GFLOP/s | 799.60 | 1,146.57 | 787.78 | 1,041.53 | **64.6%** |

The early 18-thread result was 71.1% of the Mac, close to the separate 72.2% result. Later in the set, the normal parallel ceiling kept the Linux rate **32.2% above stock**. Increasing the parallel limit would improve this number at a cost already visible in the energy trials. The late one-thread medians were more variable, at 75.46 to 116.55 GFLOP/s across the four adaptive groups. Neither maximum clock nor maximum throughput is guaranteed.

### Fixed 18-thread work

The 16 interleaved measurements crossed two CPU policies with two implementations. The same [checked calculation](../cpu/work.c) performed 29,700 units of 1,048,576 iterations in every run, about 5,979 GFLOP in all. Every unit was checked and the final checksum was 2,989,735,056,000 each time. The alternate loop unrolls eight iterations, uses copies of the operands and assigns work dynamically to 18 pinned workers. The original divides the work evenly without affinity changes. The separate correctness check passed 45 comparisons, including input lengths with remainders.

| Policy and application code | Elapsed | Calculated rate | Finish + 7 s | Equal 17 s |
| --- | ---: | ---: | ---: | ---: |
| Stock, original | 7.496 s | 799.4 GFLOP/s | 263.82 J | 291.88 J |
| Adaptive, original | 5.770 s | 1,040.5 GFLOP/s | 262.61 J | 310.20 J |
| Stock, alternate | 6.412 s | 934.2 GFLOP/s | 238.47 J | 278.65 J |
| Adaptive, alternate | 4.912 s | 1,225.1 GFLOP/s | 238.90 J | 296.79 J |

These are medians of four runs. Rates use the internal compute timer, and elapsed time includes the whole command. **Changing only the implementation on adaptive saved 14.9% of elapsed time, 9.0% of energy to finish and 4.3% at equal time.** All four groups improved on all three measures. Compared with stock and the original code, the combination saved 34.5% of the time and 9.4% through recovery, with a 1.7% increase at equal time. Stock with the alternate loop was the least expensive at equal time. This is an application optimization. Only the earlier unmodified tests are direct measures of the original Mac benchmark.

### A fixed integer job

Sixteen runs each processed 131,072 independent blocks and folded the outputs in the original order. Every checksum was 17,465,344. Each configuration ran four times. Linux used the [same block function](blocks/build.py) as the original benchmark with the previously tested GCC loop setting. The [harness](blocks/pool.c) adds a work queue, barriers and an ordered final check. The Mac default-priority control used one worker and took 3.135 seconds for the block computation.

| Linux mode | Workers | Computation | Command | Finish + 6 s | Equal 15 s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stock | 1 | 7.206 s | 7.218 s | 172.92 J | 192.56 J |
| Adaptive | 1 | 4.148 s | 4.157 s | 145.05 J | 198.20 J |
| Adaptive | 6 | 0.967 s | 0.979 s | 93.55 J | 184.20 J |
| Adaptive | 18 | 0.402 s | 0.413 s | 82.77 J | 179.41 J |

With one worker, the new policy finished the command 42.4% sooner. It saved 16.1% through recovery and cost 2.9% more over the same 15 seconds. With 18 workers it saved 94.3% of elapsed time and 6.8% of equal-time energy relative to the original one-worker Linux run. All four groups agreed on the direction of these differences. Adding workers changes the application. It requires enough independent work, and a parallel Mac run could have a different result.

### Memory bandwidth

The same memory benchmark as on macOS uses three 1,024 MiB arrays. The original executable discards a warm-up and reports the median of nine repetitions for each operation. The table shows medians across three runs per policy and worker count. The final column uses the same machine's macOS control. Units are decimal GB/s.

| Operation | Threads | Stock | Adaptive | Mac | Adaptive / Mac |
| --- | ---: | ---: | ---: | ---: | ---: |
| Copy | 1 | 55.53 | 89.91 | 133.23 | 67.5% |
| Copy | 6 | 146.07 | 164.18 | 367.66 | 44.7% |
| Copy | 18 | 301.02 | 329.35 | 344.81 | **95.5%** |
| Scale | 18 | 303.92 | 331.60 | 350.84 | 94.5% |
| Add | 18 | 277.82 | 302.68 | 330.08 | 91.7% |
| Triad | 18 | 276.13 | 304.58 | 333.53 | 91.3% |

The six-thread run stands out. In all three adaptive runs, activity averaged 5.21–5.31 busy cores on CPUs 12–17, with less than 0.2 on either of the other groups. The counts include the whole computer. The original Linux command sets no affinity. Eighteen workers spread the load much more widely. These are bandwidth measures with the benchmark's accounting for useful bytes. They do not measure processor-only energy or total memory traffic.

### Spreading six workers across the chip

The 36-run screen reversed the order on the second pass. The original GCC executable made the following copies on adaptive. Each run used six threads, three arrays of 1,024 MiB and ten iterations. The source checks one element in each worker’s portion of all three arrays after timing.

| CPUs available to this process | Copy, GB/s | Triad, GB/s |
| --- | ---: | ---: |
| All 18, ordinary placement | 164.38 | 146.60 |
| Fastest six only | 163.98 | 146.43 |
| First six only | 128.63 | 116.26 |
| Three from each of the first two clusters | 241.64 | 220.35 |
| Three from each of the first and last clusters | 249.88 | 237.90 |
| **Two from each cluster** | **331.79** | **306.96** |

The first and last groups together helped by about 52%. Including all three helped by 102%. Merely switching to either private compiler build with the same six-CPU spread produced 322–323 GB/s. Adding workers to the spread topped out at 338 GB/s with 12 threads in this small screen. The placement test used `taskset -c 2,4,8,9,15,16` locally. This only constrains the child and its descendants to the selected cores. Linux still chooses which of the six a thread runs on.

### Energy for the same memory operations

In a separate 16-run test, each of four groups included all four conditions in a different order. I kept the array sizes, six workers and original program fixed and increased the run to 60 passes. All 60 count toward time and energy. The reported speed omits the warm-up. These runs are longer than the Mac control.

| CPU policy and placement | Copy, GB/s | Triad, GB/s | Elapsed | Finish + 7 s | Same 17 s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stock, ordinary | 145.75 | 126.95 | 4.887 s | 246.27 J | 303.52 J |
| Adaptive, ordinary | 164.24 | 146.37 | 4.281 s | 252.56 J | 317.33 J |
| Stock, two per cluster | 288.95 | 269.49 | 2.471 s | 187.13 J | 275.61 J |
| **Adaptive, two per cluster** | **329.55** | **305.89** | **2.199 s** | **190.55 J** | **279.18 J** |

With the adaptive profile unchanged, the six-worker placement cut elapsed time by **48.6%**, energy through recovery by **24.6%** and equal-time energy by **12.0%**. In each group copy speed more than doubled. The equal-time saving ranged from 11.3% to 12.9%. With ordinary placement the final cluster averaged 5.77 active cores during the command, compared with 1.75 / 1.73 / 1.89 across the three clusters with the mask. These estimates include process startup and other apps. Peak temperature over the experiment was 53.29 °C.

Moving workers accounted for the largest gain. Among the two spread configurations, stock took 0.27 seconds longer and used 1.3% less energy at equal time. The **short** spread run above reached about 90% of the six-worker Mac copy rate. The unrestricted Linux result remains the relevant default.

### Where six-worker placement hurts

Two independent workloads used the same six-thread choice in 16 processes across four groups. The ordinary Linux scheduler won **all eight** speed comparisons.

| Six CPU workers, adaptive | Ordinary | Two per cluster | Change in rate |
| --- | ---: | ---: | ---: |
| CPU-only llama.cpp, tokens/s | 135.56 | 114.07 | −15.8% |
| Independent integer blocks/s | 136,011 | 117,203 | −13.8% |

The first test used the same b10280 executable and generated 1B Q4_0 file in each process, two 128-token trials, no GPU layer, operation or KV offload. Every trial checked the decoder settings and timing. The weights are synthetic, and this measures throughput only. This is separate from the GPU client and the trained 35B model. The second test checked 131,072 blocks and the final checksum per run. Both commands took about 17% longer when restricted. Fixed-window energy moved by −0.4% and +2.5% respectively. There is no automatic six-worker CPU restriction.

### Single-core memory code

I built four [private variants](simd/build.py) of the array loops. The original source and normal executable are unchanged. The new code uses pairs of NEON registers, with or without the AArch64 non-temporal load and store hints. It retains every operation, barrier and output check. The build receipt confirms a byte-identical rebuild of the control. [All 42,752 checks](simd/check.c) covered odd lengths, offsets, different factors, random finite doubles and unchanged neighboring elements. I verified the emitted instructions. Their presence does not establish which hardware caches served a particular access.

The 40-job screen favored both hints on a single thread, reaching 127.33 and 127.48 GB/s on copy. It showed little overall gain from the code change with six or 18 threads. I then tested the one-worker path with all six orderings of the original executable, the unchanged source built for M5 with Clang, and the new GCC loop.

| One worker, 10 passes | Copy | Scale | Add | Triad | Elapsed |
| --- | ---: | ---: | ---: | ---: | ---: |
| GCC, original | 109.55 | 109.40 | 107.28 | 108.68 | 1.51 s |
| Clang, original | 101.64 | 105.36 | 105.60 | 103.55 | 1.56 s |
| GCC, load and store hints | 121.02 | 115.63 | 102.83 | 113.28 | 1.43 s |
| Mac, original | 133.23 | 120.96 | 124.93 | 125.20 | — |

These are GB/s except for elapsed time. The new loop’s copy rate ranged from 101.36 to 130.28 GB/s. It won four of six copy comparisons against the original GCC build. The median was **90.8%** of the Mac rate on that operation. The Mac file contains one run for each of these memory tests. Clock response and migration can matter greatly in jobs this short.

For a longer 16-job study, each job did **36** passes with the same arrays. There were four balanced groups. The stock runs provide a separate check with stable ceilings.

| One worker, 36 passes | Copy, GB/s | Elapsed | Finish + 7 s | Same 17 s |
| --- | ---: | ---: | ---: | ---: |
| Stock, original | 56.10 | 7.431 s | 240.72 J | 269.56 J |
| Stock, both hints | 69.62 | 6.436 s | 220.90 J | 260.99 J |
| Adaptive, original | 83.48 | 4.780 s | 213.68 J | 274.49 J |
| Adaptive, both hints | 129.00 | 3.830 s | 198.73 J | 268.27 J |

Compared within adaptive, the [paired-vector code](simd/stream.h) saved **19.9% in elapsed time, 7.0% through recovery and 2.3% at equal time**. Every group improved on all three measures. On stock it saved 13.4%, 8.2% and 3.2% respectively. These results support this code for long, disjoint FP64 array operations on this machine. They do not justify a general libc or compiler change. The longer study does not have a Mac counterpart.

## Compiler comparison

I unpacked a private copy of Clang 23.1.7. The [preparation program](compiler/toolchain.py) checked the SHA-256 digest and Arch Linux ARM signature of all four packages before extraction. No compiler, package, library path or default flags were changed for other software. On this particular Linux setup, GCC 16.1.1 expanded `-mcpu=native` to an Apple M5 target. Clang 23.1.7 selected generic Armv8-A for the same option and could not assemble the DIT instruction in the memory benchmark. Named Apple targets worked without modifying either benchmark. Clang on macOS and Linux can still be different versions.

The fixed sort test called the original quicksort and input generator 128 times, handling 33,554,432 values per run. It compared six complete arrays per build against the C library sorter first. During the timed tests all twelve checksums agreed. The GCC build of the standard benchmark was also byte-identical to the earlier executable.

| Build | Time | Million values/s | Finish + 7 s | Same 17 s |
| --- | ---: | ---: | ---: | ---: |
| GCC native | 2.844 s | 11.87 | 125.04 J | 205.31 J |
| Clang apple-m4 | 2.074 s | 16.37 | 112.70 J | 204.89 J |
| Clang apple-m5 | 2.042 s | 16.48 | 112.20 J | 202.68 J |

All builds used the automatic profile. The M5-targeted Clang program took 28.2% less time and 10.3% fewer joules through recovery than GCC. The 1.3% equal-time difference is small. This result applies to a private recompile of this task. Unmodified programs will not acquire that improvement automatically.

### Three short controls

All builds used the same CPU policy and sources. Four executions per compiler were interleaved in each series. These commands choose their loop counts at startup and last for different lengths of time. Rates therefore include different portions of the ramp. A larger fixed workload is a better guide to completion time.

| Test | GCC native | Clang apple-m4 | Clang apple-m5 |
| --- | ---: | ---: | ---: |
| 1-thread sort, million values/s | 12.50 | 16.34 | 13.00 |
| 18-thread FMA, GFLOP/s | 1,080.72 | 1,041.64 | 1,086.74 |
| 18-thread matrix multiply, GFLOP/s | 526.71 | 498.81 | 497.99 |

The M5-targeted build improved this FMA median by only 0.6% and lowered the matrix rate by 5.5%. The short sort also produced a different ordering of compiler targets from the fixed sort. This evidence does not support replacing the default toolchain.

### Excluded candidates

An initial link-time optimized encoder build was canceled after the control service saw a temporary disagreement between its request and the thermal manager’s acknowledgment. The trace showed a fallback to stock and no temperature, fan or sensor-loss event. This does not identify the reason for the disagreement. The monitored retry completed with the original safeguards intact.

The resulting private Clang LTO x264 library then crashed when FFmpeg attempted to open the encoder on synthetic frames. The recorded stack ends in `x264_8_frame_pop_unused` under `x264_8_encoder_open`. The evidence does not distinguish a code generation problem from a source or build issue. The incomplete comparison was excluded, the experimental library was removed and the runner rejects that choice. No user data was used. Both the packaged library and the older private GCC build remained intact. Crash notifications were left enabled.

## Reusing workers for repeated matrices

[Three sleeping workers](../cpu/matrix/README.md#repeated-products) are available through `MatmulPool(3, spread=True)` in the local FP32 matrix module. Each worker runs on a different six-core group. The calling thread retains its affinity. The pool sleeps between calls and the context manager joins its workers on exit. Existing `matmul`, NumPy and BLAS callers have no new worker pool or system setting.

The first batched and large trials reused workers without assigning them to cores. Eighteen reused workers cut batch time by 12.3% but added 1.5% at equal time. Six workers helped large products less. Further batch and large screens restricted the whole test process to a few cores spread across the chip. The final implementation restricts only the pool threads.

Each row below is a median of four runs with the automatic CPU service active. All calls multiply FP32 matrices that change each iteration. The originals use the same SME math with 12 workers created afresh on every call. Kernel time includes Python dispatch, worker setup and teardown, allocation, input changes and a result check. Elapsed time and energy also include starting Python, preparing the matrices, warming the kernel and exiting.

| Test | Workers | Kernel | Elapsed | Process CPU time | Finish + 7 s | Equal 17 s |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 6,144 batches of 32 × 256² | Original 12 | 6.006 s | 6.283 s | 48.26 s | 233.36 J | 275.62 J |
| Same batches | Spread 3 | 5.199 s | 5.494 s | 13.01 s | 201.41 J | 252.98 J |
| Same batches | Spread 6 | 5.247 s | 5.531 s | 25.28 s | 206.96 J | 258.34 J |
| 3,072 pairs of 1,024² | Original 12 | 6.176 s | 6.462 s | 43.90 s | 216.59 J | 256.03 J |
| Same pairs | Spread 3 | 4.811 s | 5.100 s | 12.65 s | 186.57 J | 241.35 J |
| Same pairs | Spread 6 | 8.043 s | 8.344 s | 33.26 s | 234.32 J | 253.31 J |

The three-worker version improved elapsed time, kernel time, CPU time and both energy measures in **all eight comparisons** to the original. Across the two sizes, elapsed time fell 12.6% and 21.1%, and fixed-interval energy fell 8.2% and 5.7%. Process CPU time counts all threads during the kernel and can exceed elapsed time. The first and last output arrays matched by hash and the running checksum matched in all 24 trials. The workloads use exactly representable inputs. Separate tests cover ordinary floating-point input, concurrent callers, fork rejection, closed pools, cleanup and restricted CPU masks. Other dimensions and programs may perform differently.

## Large NumPy arrays

The optional [ArrayPool](arrays/README.md) uses unmodified NumPy on disjoint chunks. Each operation waits for its result. Only the workers use a narrower CPU set. These tests are independent of the C loop experiments and require no custom system library. Existing programs continue on normal NumPy unless they call the helper.

I tested one sequence of a copy, a scalar multiplication and an addition on three arrays of native 64-bit floats. I changed one input on each iteration and checked its output every time. Every element of all three arrays was verified after warm-up and after the last iteration. Following an eight-run screen, the 512 MiB test used 80 sequences per command. The independent 128 MiB test used 320. Both processed 280 GiB of useful data with the same byte accounting, excluding warm-up. Each used four balanced groups, one visit to each condition per group.

| Array size, each | Method | Command | Repeated operations | CPU time in operations | Finish + 7 s | Equal 18 s |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 512 MiB | Ordinary NumPy | 3.874 s | 3.153 s | 3.114 s | 191.07 J | 269.30 J |
| 512 MiB | Six workers, ordinary placement | 2.058 s | 1.334 s | 7.056 s | 155.61 J | 253.76 J |
| 512 MiB | One worker per cluster | 2.026 s | 1.330 s | 3.764 s | 149.33 J | 249.89 J |
| 512 MiB | **Two workers per cluster** | **1.746 s** | **1.034 s** | 5.424 s | **140.46 J** | **243.73 J** |
| 128 MiB | Ordinary NumPy | 3.690 s | 3.277 s | 3.237 s | 183.48 J | 264.94 J |
| 128 MiB | Six workers, ordinary placement | 1.999 s | 1.586 s | 8.090 s | 150.80 J | 251.16 J |
| 128 MiB | One worker per cluster | 1.793 s | 1.398 s | 3.870 s | 143.74 J | 246.00 J |
| 128 MiB | **Two workers per cluster** | **1.562 s** | **1.160 s** | 5.568 s | **136.49 J** | **241.91 J** |

Two workers on each cluster cut command time by **54.9% and 57.7%** and equal-time energy by **9.5% and 8.7%** versus ordinary NumPy. Completion energy fell 26.5% and 25.6%. All eight groups favored this option on all three measures. It also improved on six workers with ordinary placement, cutting command time another 15.2% and 21.9%. CPU time summed over threads increased compared with ordinary NumPy. The three-worker option occupied fewer cores and used nearly as little energy at equal time. These are Linux-to-Linux comparisons.

A size sweep separately forced dispatch for all sizes inside the test processes. Six workers lost to ordinary NumPy in all six comparisons each at 1, 4 and 8 MiB. They won five of six at 16 and 24 MiB, then six of six at **32, 48, 64, 96 and 128 MiB**. At 32 MiB the median warm sequence fell from 2.714 to 1.916 ms. I retained the 32 MiB dispatch threshold. This test timed operations on already prepared arrays. The command times above also include process launch, allocation, initialization, warm-up, correctness checks and shutdown.

## Off-screen graphics

The 30-run comparison alternated stock and automatic mode at 2,592 × 1,458. Linux reported the Apple M5 Max G17C B1 renderer and Mesa 26.3.0-devel, commit d1c183b2c3. All 30 jobs completed on the same renderer without reported GL errors. Each case warmed up first and timed about two seconds of OpenGL work, with a completion barrier after each batch. Values are medians of three measurements. The Mac controls used the corresponding OpenGL workloads on this machine.

| Work | Linux stock | Linux adaptive | macOS | Adaptive / Mac |
| --- | ---: | ---: | ---: | ---: |
| Shader arithmetic, GFLOP/s | 15,190 | 15,180 | 10,370 | 146.4% |
| Blended fill, Gpix/s | 232.1 | 232.1 | 178.8 | 129.8% |
| Readback, GB/s | 18.66 | 28.10 | 11.28 | 249.1% |
| Draw calls, millions/s | 1.080 | 1.072 | 2.102 | 51.0% |
| Texture upload, GB/s | 24.20 | 24.17 | 43.00 | 56.2% |

Only readback showed a large change with the CPU service. Its adaptive results ranged from 26.05 to 32.21 GB/s. For the other four workloads the median rate moved by less than 1%. The off-screen results include driver behavior. The benchmark does not compare pixels, measure presented frames, exercise Metal or model a complete game.

### Draw calls and texture uploads

The 20-run screen tried forcing Mesa’s threaded OpenGL dispatch on or off, putting this test process on CPU 15, or giving it CPUs 14 and 15. Mesa’s threading options changed the median rates by at most 2%. The CPU choices looked promising but varied between runs. I repeated the process-only tests over 24 new runs. The table shows medians of four. The GPU, application, CPU profile and monitor were the same throughout.

| CPUs available to this test | Million draws/s | Draw test + 6 s | Upload GB/s | Upload test + 6 s |
| --- | ---: | ---: | ---: | ---: |
| All 18 | 1.081 | 105.21 J | 24.18 | 147.83 J |
| CPU 15 | 1.245 | 108.18 J | 31.75 | 155.25 J |
| CPUs 14 and 15 | 1.086 | 103.93 J | 32.24 | 155.80 J |

CPU 15 increased draw rate **15.2%** and upload rate **31.3%**. The higher rates came with 2.8% and 5.0% more energy over the approximately eight-second measurements. These are timed loops, so higher throughput also means that more work was done. The earlier two-core advantage in draws did not repeat. The two-core upload result moved in the opposite direction between trials. A single-core restriction would also limit unrelated application threads. I kept all CPUs available to the desktop, applications and graphics driver.

## Local Qwen4 inference

The following numbers predate the choice of 3,696 MHz for CPU bursts. The [installed client](https://github.com/nickyrice04/eyelinux/blob/main/ai/qwen/README.md) uses the same Qwen4-35B-A3B-oQ8e-mtp revision as the Mac. After Linux reassigned a Btrfs device number, the client refused the old receipt. I repeated the full audit of all 22 files, 62,059,263,408 bytes and 3,260 tensors. The client now checks the filesystem and subvolume identifier across boots as well as file identities and timestamps. The interactive client also releases the CPU restriction at the input prompt. It retakes it and checks stock limits before answering. Keeping an idle prompt open therefore leaves other CPU tasks eligible for automatic scaling. It still retains the model in memory.

I tested two alternatives to the current GPU program. Neither is installed. Both used the same 128-position input fixture and 64 output steps for one and four independent requests. For each alternative, the hashes of **79,462,400 model scores** and the resulting token IDs matched the Linux reference. This verifies the tested outputs only.

| GPU change | One request, tokens/s | Four combined, tokens/s |
| --- | ---: | ---: |
| Reference within the paired test | 57.01 | 97.68 |
| [Direct projection shader](dense/dense.comp) | 57.04 | 100.56 |
| Repacked expert tables in a separate trial | 56.71 | 95.66 |

The direct shader gained 0.05% on an individual request and 2.95% with four. Repacking sometimes more than doubled speed in an isolated layer test that checked 74,711,040 values across 144 cases. It added 204 ms of preparation to the real session without improving overall throughput. Neither result justifies extra model storage, a new runtime dependency or a general claim of parity with the [Mac reference](../overnight/RESULTS.md#qwen4-on-the-apple-gpu).

### Confirming operation after installing automatic scaling

In the three final timed runs, the verified 35B checkpoint reached a median **56.94 tokens/s** for one 128-position input and 64 output steps, versus the earlier 56.68 on Linux and 70.66 in macOS. That is 80.6% of the Mac rate. The first token took 341 ms versus 168 ms on macOS. Model loading and warm-up precede these measurements. All three jobs ran at stock CPU limits. The same-GPU path used by the client retained the correct output checks.

Two synthetic interactive sessions ran real CPU jobs while the model waited for a question. The single-thread client test observed a 4,044 MHz ceiling and the six-thread test saw 2,652 MHz. Both verified stock limits before the answer, checked the same exact response and observed the profile resuming after completion. The separate local completion client's single and four-way tests also passed.

I repeated the [interactive check](gpu/tty_check.py) after selecting the daily timing. While the client waited for input the one-worker check reached a ceiling of 3,696 MHz and the six-worker check reached 2,652 MHz. Both sessions verified the original CPU limits before answering, returned exactly `42` for the test prompt and released the hold on exit. These are integration checks. The throughput measurement above was made separately.

## CPU work during off-screen graphics

With the earlier 4,044 MHz allowance, the 16-case comparison crosses the original and automatic settings with one or two CPU workers. Each case schedules 120 deadlines a second for 45 seconds. Each deadline requires foreground CPU work and four dependent GPU chains. The independent workers run as fast as they can in the background at ordinary scheduling priority. The energy interval covers 60 seconds, including setup and recovery. Each combination appears four times, once in each position. Both Linux policies use the same previously [verified compiler setting](../overnight/RESULTS.md#cpu-work-and-the-cost-of-leaving-an-app-visible).

| Background workers | CPU policy | Blocks/s | Response p99 | System J per cycle | Blocks per system J |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | Stock | 18,205 | 2.58 ms | 1,034 | 794 |
| 1 | Adaptive | 27,565 | 2.10 ms | 1,181 | 1,020 |
| 2 | Stock | 36,726 | 2.21 ms | 1,120 | 1,486 |
| 2 | Adaptive | 53,083 | 2.21 ms | 1,268 | 1,884 |

All **86,400 deadlines** were met. Rates, response percentiles and joules per cycle are medians. The last column divides all completed blocks by all measured energy in a group, including the display, graphics and recovery. Adaptive produced 51.4% more CPU work per second with one worker and 44.5% more with two. Energy per minute rose by 14.2% and 13.3% on the median cycle. CPU work per system joule rose by **28.5% and 26.8%**. If the graphics task alone matters, stock already met every deadline with less energy. Only the single-worker setting matches the Mac comparison below.

### Why the extra allowance sometimes pauses

I observed the thermal manager withdrawing the single-thread allowance while the requester still expected it. When this happens more than 2.6 seconds into the request, the controller reports `telemetry unavailable` and waits about five seconds at stock. The first detailed trace showed the minimums reaching their ceilings before this happened at 50.2 °C. A [short read-only probe](pulses.py) found that activity in the visible desktop client preceded many of these brief increases. This does not establish the cause of every change.

The [observer](decline.py) checks for the thermal manager's actual stock decision while the single-thread request is still current. It separately verifies temperatures, both fans, the AC source, panel, recent authorization, limits and recovery. It stops if a missing acknowledgement cannot be accounted for. The observer has no output to the controller or hardware. An event can also be caused by a real fault. Check both services before attributing one to the behavior seen here.

In the 16-case run there were eight such holds. Six coincided with the 66 °C cutoff and two with elevated minimums at lower temperatures. The full 39.9 seconds spent at stock count in the measurements. The first interrupted run, instrumented repeat, temperature withdrawal and sample crossing a state change exposed limitations in the original test. No interrupted run contributes to the table. The installed services and the thermal protections remained unchanged during these checks.

## How the long checks work

The [unattended trial](default.py) leaves all four user controls alone for the whole run. It takes file identity and change timestamps before the first job, checks them after each job, and compares both service process IDs and restart counters at the end. [The desktop observation](idle.py) separately alternates stock and adaptive, discards the first eight seconds per window and restores the earlier profile.

The two tests read cumulative kernel counters at phase boundaries. The [CPUFreq time-in-state tables](https://docs.kernel.org/cpu-freq/cpufreq-stats.html) record time in driver frequency states in 10 ms units on this machine. They have separate totals for the three groups. [Reported CPU frequency](https://docs.kernel.org/admin-guide/pm/cpufreq.html) can reflect driver requests. The [CPUIdle counters](https://docs.kernel.org/admin-guide/pm/cpuidle.html) measure how long Linux waits after asking a core to idle. The averages across 18 cores are approximate and do not establish how deeply the silicon slept. No kernel statistics are reset.

The [mixed test](mixed.py) calls the same GPU workload and result checker as the earlier comparison. The pinned Vulkan program selects integrated Apple hardware, verifies each stage and checks full buffers and guards at each second boundary. It records on-time, late and skipped requests separately. The trial also checks completed submissions and compares two integrations of the raw power samples. A Linux GPU busy counter stayed flat during all three active periods of the short pilot. I excluded an earlier interrupted pilot and do not interpret this counter as measured GPU utilization.

### Rechecking the local evidence

I [replayed](audit.py) 105 completed sessions covering 3,021 timed jobs and 22 desktop windows. The generated reports agreed with the originals. There were 17 directories without complete measurement reports. They are listed separately and contribute no performance scores. The audit also checks both experimental GPU paths. Its session count includes earlier profiles.

The [daily cross-check](acceptance.py) joins 16 completed sessions from the same CPU requester process and two Qwen interactive checks. It ties the final summary to the input digests, verifies the selected profile, pools the memory observations and checks the return to stock. The noninteractive checks below read local records and use temporary paths for replay. They leave CPU preferences and service state unchanged.

```sh
cd ~/Projects/eyelinux
python3 -I -B adaptive/audit.py
python3 -I -B adaptive/acceptance.py
```

The [regression suite](regression.py) passed 385 checks in 25 runs. This includes ten negative and positive controls for the daily cross-check. I also verified the live installation, systemd units, fallback and removal logic in simulations, private encoder and matrix helper, model receipts, display mode and trackpad options. No boot or actual uninstall was part of these checks.

### Reference versions and battery limits

The Linux checkout matches [eyelinux at c2ec4ad](https://github.com/nickyrice04/eyelinux/commit/c2ec4ad98608d9e1501f1d766f9cb4bc2f127b71) and the iLinux checkout matches [ilinux at 6629ef2](https://github.com/nickyrice04/ilinux/commit/6629ef2a38e6f62a94128690898369f14e0d4e18). These commits include a 90-minute macOS battery series and the short Linux comparison protocol. The Mac went from 99% to 68% over a specific mixture of activities. Its total-system sensor integrated to 28.73 Wh while the more slowly updated pack readings gave 31.97 Wh.

All the performance trials in this report used AC. Desktop power on AC cannot be used to infer what the Linux battery percentage would have been at the end of that sequence. A battery comparison will need matching tasks and brightness, gauge endpoints and the same system power channel, with the original battery limits in force.

## Reference conditions

The closest data are the Mac results collected by the owner. Public measurements provide context for the clock gap. [Ars Technica's 16-inch M5 Max test](https://arstechnica.com/gadgets/2026/03/testing-apples-2026-16-inch-macbook-pro-m5-max-and-its-new-performance-cores/) observed roughly 3.9 GHz for the six fastest cores and 4.2–4.3 GHz for the other groups during HandBrake. [A 128 GB, 18-core, 40-GPU-core Mac17,6 test](https://becomethesolution.com/blog/m5-max-macbook-pro-geekbench-cinebench-ssd-xcode-benchmarks) used macOS High Power and a 4K60 movie source. The codec settings and media differ from the local test. Those figures are not used to calculate the percentages here.

The Mac video notes also document different process priorities and compressed bytes. The video speed and energy improvements in this report compare Linux with Linux. They cannot establish a cross-platform encoder win.

