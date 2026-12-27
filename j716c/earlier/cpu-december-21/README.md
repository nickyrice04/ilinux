# CPU power, thermals and scheduling

To use the measured build settings for a single job, see [Compile while working](buildjob/README.md). Preview with `eyelinux-build --dry-run -- ninja -C build -j12`. Remove `--dry-run` to run it.

The [automatic CPU requester](../adaptive/README.md) and the independent thermal service remain the two system components. Use `eyelinux-cpu` for the live state and `eyelinux-cpu stock` to restore default CPU limits persistently. These experiments are separate from the installed service. They add no startup task.

## Three ways to improve responsiveness

### Check the firmware profile under sustained load

[Apple's description of High Power](https://support.apple.com/en-us/101613) discusses cooling and sustained workloads. [Linux platform profiles](https://docs.kernel.org/userspace-api/sysfs-platform_profile.html) express a preference. [This kernel's CLPC implementation](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/drivers/soc/apple/clpc.c#L4618-L4625) and the separate CPU requester make direct measurement important.

[apple_trial.py](apple_trial.py) runs exactly 290,304 GFLOP on 18 workers per profile. It starts each run with stationary fans, a charged battery and the same brightness. The profile returns to Balanced between arms. The existing thermal controller owns the fan and safety decisions throughout. profile_detail.py checks the original run receipt, interpolates the system power meter over 315 seconds, and assigns time to each request at the midpoint of successive samples. The three clock readings are cluster telemetry. A requested limit can exceed a cluster's actual clock.

### Test longer bursts without raising the ceiling

The [candidate diff](candidate.diff) gives cool AC work a few seconds of additional duty at existing limits. One busy thread can extend its 3,696 MHz request from 2.1 to 4.9 seconds if the system stays below 58 °C and 23 W. A load of four cores or more can get up to 5.6 seconds at 2,964 MHz once per 30 seconds, starting below 55 °C and 37 W. The extension stops at 62 °C or 44 W or if any higher priority gate trips.

[experiment.py](experiment.py) runs the same temporary requester in both conditions. Each comparison switches just the extension. A separate [guard](reserve_guard.py) checks the service inputs, creates a temporary systemd override in `/run`, verifies the thermal controller's process identity, watches the supervisor pipe and removes the override on exit. The selector expires within 75 seconds. Starts are separated from the previous finish by at least 31 seconds. Trials with unrelated recovery load can be repeated under the same rule in both conditions. Rejections are retained in the log.

[check.py](check.py) verifies raw file hashes, output checksums, order, retries, recovery and actual applied requests. [pair_detail.py](pair_detail.py) checks adjacent comparisons in both directions, reports flags without dropping pairs, and computes total elapsed time and whole-system joules for all repetitions. The adapter includes conversion losses and can lag short events. Treat its readings as a cross-check. Temperature, other activity and the fixed-window baseline matter when interpreting small differences.

### Keep a background build out of the foreground's way

The [placement experiment](placement/experiment.py) compares the normal 18-CPU affinity with CPUs 0–11. Both use nice 10 and the same eight build slots. Each repeats sixteen real Clang compilations from the local kernel build in an isolated mount namespace. Outputs live in tmpfs and have to match by content. The variant with a [foreground companion](placement/companion.py) runs normal-priority syntax checks with all CPUs available. The aim is to measure a scheduling tradeoff before suggesting any affinity changes.

[Placement analysis](placement/analysis.py) uses adjacent AB and BA pairs. It compares system energy over equal windows ending six seconds after the slower build, checks adapter and battery power, and estimates outside CPU activity from the system counter minus the measured job. A mismatch stays in the report. An affinity change would apply only to the job started with it.

## Offline verification

From the project directory, these read recorded data or run synthetic tests.

```sh
python3 -IB summit/cpu/test_profile_detail.py
python3 -IB summit/cpu/test_reserve.py
python3 -IB summit/cpu/test_guard.py
python3 -IB summit/cpu/test_pairs.py
python3 -IB summit/cpu/test_pair_detail.py
python3 -IB summit/cpu/placement/test_placement.py
```

## Sustained results

Matched pair on December 21. Both runs used AC, 18 workers and the same CPU controller.

| Metric | High Power | Balanced |
|---|---:|---:|
| Initial die temperature | 49.06 °C | 48.73 °C |
| Work completed in | 298.24 s | 299.37 s |
| Whole-system energy, equal 315 s | 8,488 J | 8,532 J |
| First 2,304 MHz request after load began | 112.80 s | 103.32 s |
| First fan rotation | 240.66 s | 199.23 s |
| Peak fan speed, left and right | 1,462 and 1,596 RPM | 1,462 and 1,600 RPM |
| Peak die temperature | 72.07 °C | 72.08 °C |

Keep Balanced. High Power finished 0.38% sooner and used 0.52% less energy over the same time span. That is one pair with High Power first. It leaves residual heat, scheduler variation and fan hysteresis unresolved. Both modes used the same peak fan targets. An earlier run showed a larger 4.71% timing difference, but High Power started 7.58 °C cooler. This result also explains why a cold build can look much faster than the next one.

```sh
python3 -IB summit/cpu/profile_detail.py parity/runs/apple-mode-paired-dh95ksrf parity/runs/apple-mode-paired-rfu72429
```

## Burst results

Accepted run with all 20 correct outputs and zero excluded recoveries. Negative changes in elapsed time mean quicker completion. Percentages below use sums of the adjacent, matched pairs. The host power column includes idle time after the work and the display at fixed brightness.

| Workload | Pairs sooner | Median normal | Median extension | Elapsed | Energy over equal windows |
|---|---:|---:|---:|---:|---:|
| Single thread | 2 of 4 | 3.530 s | 3.589 s | −0.01% | +3.52% |
| Six threads | 2 of 2 | 4.445 s | 3.887 s | −12.56% | +3.24% |
| 18 threads | 2 of 2 | 5.718 s | 5.168 s | −9.63% | +4.50% |
| Video encode | 2 of 2 | 11.515 s | 10.959 s | −4.83% | +1.65% |

The parallel extension worked in both orders. For the encode, stopping integration six seconds after each finish instead gave a change of −0.01%. The all-core jobs peaked at 59.38 °C under the extension, versus 56.04 °C normally. The light extension did poorly even before accounting for energy, and in the two losses it spent less time at 3,696 MHz. Keep the regular policy for daily use. The parallel-only change deserves further AC tests with real applications. The measured 5.6 seconds of extra duty once every 30 seconds cannot predict a sustained speedup. The temporary override is gone. Both services are active and the original independent thermal process stayed alive.

```sh
python3 -IB summit/cpu/check.py cpu-b8qcv1w6
python3 -IB summit/cpu/pair_detail.py cpu-b8qcv1w6
```

## Placing a background build

The first eight builds each compiled the same 16 kernel objects twice with eight concurrent compiler slots. All object hashes matched. Relative to a nice 10 job free to use all CPUs, restricting that job to CPUs 0–11 reduced equal-window energy by **6.34%** on the system meter and **6.26%** on the independent adapter and pack estimate. It increased total build time by **18.77%**. The restricted jobs used less energy in all four pairs. Peak die temperature was lower in every pair.

The launcher’s outer usage counter in this run saw the sandbox process only. [analysis.py](placement/analysis.py) uses the inner worker’s child CPU time for all comparisons. The original sources for that run are under [previous](placement/previous). The compiler worker is unchanged. In runs with foreground jobs the companion accounts separately for the CPU time of each syntax check while its background worker remains alive. The checker combines these counters once and compares them with measured total CPU usage.

```sh
python3 -IB summit/cpu/placement/analysis.py summit/logs/place-3yl9dokl
```

### Compiling while editing

I repeated the comparison with **six foreground syntax checks** per build. Each ran sequentially at normal priority while the lower-priority build was in progress. The 48 background compilations per build used the same inputs and gave identical object hashes. These are Clang invocation times on files from this kernel tree. Application launch latency, scrolling and frame pacing need separate measurements.

| Build jobs | Allowed CPUs | Mean elapsed | Mean system energy | Mean peak die | Foreground p95 |
|---:|:---|---:|---:|---:|---:|
| 8 | All | 7.30 s | 294.06 J | 57.14 °C | 433.31 ms |
| 8 | 0–11 | 8.51 s | 272.12 J | 53.45 °C | 420.93 ms |
| 12 | All | 6.01 s | 285.21 J | 56.79 °C | 437.42 ms |
| 12 | 0–11 | 6.77 s | 263.60 J | 54.93 °C | 420.61 ms |

Each row has four builds and 24 foreground checks. Energy in this table uses a common interval across all four rows within each block, including six seconds after the slowest job. Within the eight-job and 12-job experiments, independently matching the length to the slower member of each pair gave **7.46% and 7.93% less system energy**, **16.57% and 12.72% more elapsed time**, and **2.30% and 3.07% less total foreground time**. The two job counts ran separately. Only CPU placement was counterbalanced.

For a background CMake project where lower energy and fewer foreground interruptions matter, try the second command from the project directory. Both choices leave desktop applications free to run on all CPUs. To restore normal behavior, omit the prefix on the next build. The 0–11 selection is specific to this laptop’s current CPU numbering.

```sh
nice -n 10 cmake --build build --parallel 12
taskset --cpu-list 0-11 nice -n 10 cmake --build build --parallel 12
```

The existing `eyelinux-background` helper additionally gives the process a lower user-scope CPU weight. This experiment only used nice and affinity. It left the machine's defaults in place.

```sh
python3 -IB summit/cpu/placement/analysis.py summit/logs/place-1ophpgi9
python3 -IB summit/cpu/placement/analysis.py summit/logs/place-lcocq4cx
python3 -IB summit/cpu/placement/jobs.py summit/logs/place-1ophpgi9 summit/logs/place-lcocq4cx
```
