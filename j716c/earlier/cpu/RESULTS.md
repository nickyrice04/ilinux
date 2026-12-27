# What limits CPU performance on this M5 Max?

**Current Linux default · December 13, 2026.** CPU scaling now starts automatically on AC. Leave `eyelinux-cpu adaptive` selected for everyday use. No timer or Terminal is needed. Run `eyelinux-cpu` for a readout or `eyelinux-cpu stock` to restore the previous limits. The [active settings](../adaptive/README.md) and [new measurements](../adaptive/RESULTS.md) supersede earlier CPU setup and energy recommendations here. The material below records a previous configuration.

**The system still boots at the conservative CPU limits.** The software improvements work there. For a short period of substantial CPU work on AC, `eyelinux-balanced --session 600` enables the monitored, load-triggered option for ten minutes from a normal Terminal. Use another window for work. [Usage and rollback](BALANCED.md)

## The installed combination

I compared the system encoder at stock limits with the new private build and automatic CPU control. Twelve videos had the same hash. The order was ABC, CBA, BCA, ACB, with a fresh baseline in each group of three. The readings below are medians across four cases per option. Energy through output plus seven seconds includes the activation and the return to stock. The other energy column covers 24 seconds from job start, irrespective of finish time.

| 2,400 frames on AC | Time to output | Through output + 7 s | First 24 s |
|---|---:|---:|---:|
| System x264 at stock | 14.66 s | 630.1 J | 672.8 J |
| Private x264, automatic 2,304 MHz request | 12.52 s | 605.9 J | 684.5 J |
| Private x264, automatic 2,652 MHz request | 11.12 s | 586.2 J | 688.3 J |

**The on-demand session uses 2,652 MHz.** It cut completion time by 24.1% and job energy by 7.0% relative to stock with the original encoder. Both improved in all four groups. The lower setting was slower and used more energy to finish the same job. Its 24-second median was only 3.7 J lower than at 2,652 MHz.

Over 24 seconds the installed combination used 2.3% more system energy than the original, with an increase in three of four groups. Pre-job power was 18.12 W versus 17.53 W. That difference is large enough to matter over 24 seconds. Subtracting each job's own estimated idle draw changes the direction of the small difference. The primary results retain all measured power. Absolute energy neutrality at equal time is unproven. For the stricter efficiency preference, use `eyelinux-ffmpeg` on its own. The comparison at stock clocks further down isolates the codec.

The controller usually requested the change at 0.75 s. Limits reached 2,652 / 2,652 / 2,580 MHz at 2.56 s and returned to stock about 2.87 s after the output. The highest sample in all twelve cases was 67.2 °C. Short actions and lightly threaded work are intentionally left alone. The controller changes the entire machine for each burst. This experiment used the same monitoring code as the installed session and the same verified private library as the installed encoder. Results for other applications remain workload-dependent.

Raw cases · Energy windows · Within-group differences

## Why the Mac comparison came out at 49%

**The default CPU ceiling is the main constraint.** The number describes one short test of 18 threads doing NEON fused multiply-add operations. The previous same-computer medians were 792.85 GFLOP/s on Linux and 1,613.19 on macOS High Power. The Mac number is from the December 12 matched run. Other kernels behave differently. In the same comparison the integer mix reached 59% and the 18-thread memory copy reached 89% of the Mac rate.

Linux starts `ilinux-cpu wait-safe` through the boot service. The thermal manager rounds its 2,100 MHz request down to the available frequency steps. CPU groups 0–5, 6–11 and 12–17 have ceilings of **1.992, 1.992 and 1.980 GHz**. The governor is schedutil. All 18 CPUs were available. The [kernel's CPUFreq guide](https://docs.kernel.org/admin-guide/pm/cpufreq.html) explains these policy limits and why the reported frequency is not necessarily a hardware clock measurement.

- A dependent add chain estimated 1.950 GHz on Linux and 4.476 GHz on macOS. One-thread FMA reached 53.752 and 122.529 GFLOP/s. That is 27.57 and 27.37 GFLOP/s per estimated GHz. Clocks explain most of this single-thread difference. The estimate does not isolate all-core clock speed or compiler effects.
- The initial stock test was cool. During the later controlled sweep the hottest sample was 66.6 °C. There were no thermal reduction events. The stock ceiling already applied before heavy work started.
- The original benchmark gives every thread the same amount of work and waits for the last one to finish. [The six normal and six pinned tests](pin.py) gave 763.58 versus 609.07 GFLOP/s with the tested explicit CPU list. That particular pinning policy was rejected.

[Original Linux and Mac measurements](../overnight/results/rechecked.json) · Mac controls · Benchmark source · [Recomputed comparisons](diagnostic.json)

## How much the unchanged test recovered

The client used the original Linux executable, 18 threads, the 0.35-second argument, one repetition per invocation and no affinity list. The result below is throughput during the benchmark after the frequency limit settled. Each raised setting was visited once in each direction. The two 3 GHz samples were 956 and 1,107 GFLOP/s, so the difference between the middle settings is imprecise.

| Request | Actual maximum GHz, groups 0 / 6 / 12 | Runs | Median GFLOP/s | Share of Mac |
|---|---|---:|---:|---:|
| Stock | 1.992 / 1.992 / 1.980 | 5 | 768.17 | 47.6% |
| 2,652 MHz | 2.652 / 2.652 / 2.580 | 2 | 1,014.85 | 62.9% |
| 3,000 MHz | 2.964 / 2.964 / 2.880 | 2 | 1,031.66 | 64.0% |
| 3,500 MHz | 3.240 / 3.240 / 3.432 | 2 | 1,283.54 | 79.6% |

The highest tested request raised the unchanged score by 67% over this session's stock result. The first two clusters have a step at 3,504 MHz, just above the 3,500 MHz request. A request label does not mean all cores reach that exact clock. The application test below is why I stopped here. Rates, temperatures and frequency checks · Raw workload records

## What the same video cost

Ten software encodes used the same 2,400 generated 1080p frames, 16 x264 threads, medium preset and CRF 20. Every compressed output had the exact same SHA-256 as the previous Linux trial. Tests ran in increasing and then decreasing order, twice per setting. The timing starts before the request, so it includes the time spent raising the limits. The job started immediately, with the request withdrawn when the output arrived. The measurements include the return to stock. Authentication and the rest before the next test are separate.

| Request | Time to output | Through output + 7 s | First 24 s | Median peak |
|---|---:|---:|---:|---:|
| Stock | 14.55 s | 625 J | 667 J | 62.6 °C |
| 2,304 MHz | 12.69 s | 596 J | 674 J | 65.5 °C |
| 2,652 MHz | 11.28 s | 591 J | 689 J | 68.3 °C |
| 3,000 MHz | 10.67 s | 590 J | 706 J | 71.6 °C |
| 3,500 MHz | 9.73 s | 602 J | 734 J | 79.4 °C |

**No raised ceiling demonstrated a saving under both energy definitions.** The 2,652 MHz request reached the output 22.5% earlier and used 5.4% fewer system joules through output and recovery. In the same 24 seconds it cost 3.3% more. The smallest increase cost 0.9% more over 24 seconds, an inconclusive difference with just two runs. At 3,500 MHz that premium rose to 9.9%, with a maximum temperature of 80.1 °C. At 3,000 MHz the per-job energy advantage over 2,652 MHz was only about 1 J. It cost about 17 J more over 24 seconds. This favors the middle setting for optional throughput and the original settings for general use.

Both energy measures include the screen and other apps. In this experiment the screen stayed lit at 240/600, on AC. Power to finish a finite job can fall because the desktop is drawing power for fewer seconds. Equal elapsed time includes the extra rest after an earlier finish. Neither measure isolates CPU-only power or predicts battery life.

Ten encodes · Power samples · [Timing and integrity checks](encode.py)

## Software gains at the original limits

**The optional [native x264 command](codec/README.md) is installed as `eyelinux-ffmpeg`.** With the same 2,400-frame source and identical compressed output, the local build finished in 14.27 s versus 14.61 s for the system version. Through recovery the medians were 614 versus 637 J. Over a fixed 24 s they were 661 versus 679 J. In these eight alternating encodes, the new build was faster in all four adjacent pairs and used less energy at equal time in three. The results use their own contemporary control to account for desktop and temperature changes.

An eight-run holdout changed the encoding mode to the earlier 1,440-frame, 10 Mb/s protocol. The installed command took 6.68 versus 6.91 seconds, **3.2% sooner**, with **5.1% less energy through completion plus four seconds** and **3.9% less over 12 seconds**. Every complete video hash matched the previous Linux reference. Two sets of generated clips do not predict speed or energy for all content.

The [fixed arithmetic](work.c) creates 12,960 identical work units with 1,048,576 inner iterations each. The alternate implementation uses several register copies of the two multiplicands, unrolls the loop and hands new units to workers as they finish. It preserves all 96 accumulator values' operation order and the reduction order. Each worker verifies each unit's scalar output against the original. The separate correctness test covers 45 comparisons including remainder lengths. This change requires a suitable workload.

- Across eight stock-clock measurements, this calculation went from 745.93 to 904.07 GFLOP/s, **21.2% higher throughput**. Energy through completion and six seconds of recovery fell from 267.46 to 245.14 J, with a saving in all four adjacent pairs.
- In a separate ceiling experiment, the alternate loop reached 1,530.79 GFLOP/s at the 3,500 MHz request. This is numerically 94.9% of the original Mac reference. The work distribution and implementation changed. Only the first table measures the original benchmark. At the same 7.5 seconds of observation, the alternate loop cost 173.38 J at stock and 188.90 J at 3,500 MHz. These windows begin after the ramp.
- The opt-in [CPU matrix module](matrix/README.md) took 0.555 s versus 2.254 s for the installed NumPy using 12 OpenBLAS threads on 512 calls with batches of 32 dense 256-square FP32 matrices. All checked outputs matched. Whole-system energy including process startup and recovery fell from 185.19 to 124.38 J. Python results and the repeated C benchmark use different inputs and boundaries.

At [fixed observation times](sensitivity.json) the alternate arithmetic used 3.45% less energy in 8.5 seconds. The Python module used 20.60% less in 6.5 seconds. Both reduced measured energy in all four pairs at equal time. Equal-time checks use a single interval per workload that fits every recorded case. They allow different recovery times after fast and slow runs. Raw joules from different series should not be compared directly.

## Why keep the higher setting on demand?

During the ceiling experiment the reported minima matched the maxima in 2,337 of 2,338 samples. The current-frequency reading matched the maxima in every sample. In two earlier desktop experiments each condition had 168 settled samples in all. With the updating assistant visible all three frequencies reached the ceilings in 168 samples. On an empty workspace none did. The [replay](desktop.json) includes the frequency and total power values. App rendering, compositor load and CPU policy can all contribute. These observations alone cannot identify a single cause. They make it unwise to assume higher limits would be free between tasks.

This was one AC visit on native Linux 7.3.0-1-58-ARCH. No reboot, battery discharge, macOS binary, hardware overclock, change of boot defaults or thermal-limit bypass was involved. The original 2,100 MHz request and all three actual limits were verified after every completed power trial.
