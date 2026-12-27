# Second comparison

The first screen found faster completion on all CPUs and a consistent foreground improvement with UCLAMP_MAX=754. A fixed partial mask lost time on both. Faster cores were used less often with the hint. The hint did not keep compilers off those cores. A 12-job build still left capacity available, and it took 5.4 to 6.0 seconds on the unrestricted mask.

Test whether we can use that spare capacity by admitting 16 jobs and setting a lower sibling weight for every background arm. Compare 12 vs 16 with and without the utilization hint under identical conditions. A detached systemd process is unnecessary. The two workloads are sibling scopes with 30 and 100 weight, so an application in the same top-level group is represented. This is a test of the weight ratio under this process tree. Other desktop slices can vary. Keep separate from the 100-weight blocks. Retain the [predeclared controls](PROTOCOL.md), 4 GiB build envelope, output checks and exclusions. Use a one-pass preliminary readiness step for H, excluded from measurements. Treat any cases without a common recovery interval as inconclusive for power.

| Label | CPUs | Hint | Weight | Maximum concurrency |
|---|---|---:|---:|---:|
| F | all | 1024 | 30 | 12 |
| G | all | 754 | 30 | 12 |
| H | all | 754 | 30 | 16 |
| I | all | 1024 | 30 | 16 |

Orders FGIH, GHFI, HIFG, IFHG. The workload still consists of 48 object compilations alongside six syntax checks and a 120 Hz CPU scheduling probe. No saturation of the whole machine is required. A change is especially useful if all four paired blocks improve throughput and the foreground median stays within 2% of the 12-job reference. Check the slowest, p95 and wake-ups too. Keep fingerprinted policy definitions separate from the original pilot.
