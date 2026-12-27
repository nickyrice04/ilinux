# CPU response timing on AC

**The installed choice is `short`.** It begins with a smaller rise for a busy thread and limits the extra single-thread allowance to 2.1 seconds. `eyelinux-cpu --timing standard` returns to the prior response while keeping the rest of the adaptive profile. The trace replay found cases where the machine was doing about a full core of work for several samples and the original rule did not recognize it promptly. Replaying stock CPU samples from two separate series is useful for choosing thresholds. It cannot establish new performance or energy use.

## Choices

| Timing | First step | Maximum duration of one extra burst |
| --- | --- | ---: |
| `standard` | Existing controller | 7 seconds |
| `early` | May initially request 2,304 MHz on one qualifying sample | 7 seconds |
| `short` | Same early step | 2.1 seconds |

The new choices only apply in adaptive mode. The first step requires 0.89 to under 1.85 busy cores and at least 65% activity on one CPU, all minimums at 300 MHz, both temperature readings below 60 °C and whole-system power below 24 W. The usual power profile, screen and charger checks apply. More sustained demand can request the regular 2,964 MHz ceiling. The existing two-sample requirement for the extra single-thread allowance remains in place. Both new choices also limit that allowance to 3,696 MHz. Parallel work, cooling thresholds, maximum fan settings, false reading safeguards and manual overrides are unchanged. A timing change never edits the iLinux service or the hardware governor.

The [diff](requester.diff) is generated from the pinned single-thread controller. The [setup](setup.py) installs one systemd drop-in and one new program in root-owned directories, plus a single-byte control file. It verifies the earlier files and systemd state, restarts only the CPU requester, checks that the thermal manager did not restart and restores the prior profile when it can confirm stock. The installer defaults to `standard`. I selected `short` after the trials and checked the saved timing and service state. No new service, user daemon, timer, startup script or sudo access is added. The experiment uses the previously installed restrictions, stop cleanup and watchdog.

## What changed on this Mac

The owner installed the timing choice on December 13. The CPU requester restarted with standard timing. The thermal service kept running with the same process ID. I left the 3,696 MHz single-thread ceiling, the 2,652 MHz sustained parallel request and all temperature checks in place. I changed only the response timing between these trials. For each workload, each of the six possible orders of the three settings ran once. These are medians of six runs per timing.

| Work on AC | Standard | Early | Short |
| --- | ---: | ---: | ---: |
| One fixed calculation, seconds | 3.581 | 3.389 | 3.558 |
| Energy through completion and 7 s of recovery | 128.77 J | 127.38 J | 129.40 J |
| Energy over 17 s | 196.83 J | 199.32 J | 197.24 J |
| Four consecutive calculations, seconds | 14.332 | 15.121 | 14.306 |
| Energy through completion and 7 s of recovery | 290.44 J | 303.76 J | 291.57 J |
| Energy over 34 s | 425.29 J | 425.66 J | 424.13 J |
| Time paused at stock across all six groups of four | 5.0 s | 20.0 s | 0 s |
| One worker with graphics, blocks/s | 26,066 | 27,912 | 28,143 |
| System energy over 60 s, 45 s active | 1,109.95 J | 1,125.48 J | 1,121.35 J |
| Total blocks / total system joules | 1,079.8 | 1,120.7 | 1,122.1 |
| Median 99th-percentile response time | 2.38 ms | 3.00 ms | 2.72 ms |
| Time paused at stock across all six minutes | 69.9 s | 35.0 s | 0 s |

Early finished five of six individual calculations sooner than standard. In the groups of four it was slower in four of six. All five [pauses](../RESULTS.md#why-the-extra-allowance-sometimes-pauses) in the four-calculation test coincided with elevated CPU minimums and temperatures between 46 and 50 °C. The protective response was left in place.

All 97,200 scheduled graphics deadlines were met, including the time spent at stock. With `short`, median CPU throughput increased 8.0% and total CPU work per system joule increased 3.9% over `standard`. Short used 1.0% more energy per minute. None of the three settings was consistently fastest across workloads. Paired results can vary and a one-percent energy difference on this desktop may be noise.

### Short calculations and native builds

The intermittent test ran 270 jobs, each starting at the original limits. Every 54-second interval contained 15 launches. They cycled through three fixed one-thread calculations and two four-target build schedules using the same source and compiler. Launches were spaced 3.13 seconds apart. Each group of three timings used the same sequence, with reversed or rotated task orders in the next group. Linux checked calculation results and the contents of all 432 linked programs. Only the memory smoke check was executed after each build.

| Per timing, six intervals each | Standard | Early | Short |
| --- | ---: | ---: | ---: |
| Jobs with a measured ceiling increase | 66/90 | 86/90 | 86/90 |
| Delay to first increase when observed | 341 ms | 178 ms | 175 ms |
| Time to return after a rise | 220 ms | 196 ms | 194 ms |
| Total program time per interval | 9.994 s | 9.569 s | 9.367 s |
| System energy per 54 s | 618.59 J | 615.03 J | 615.62 J |

The delay figures are medians of per-interval medians at roughly 90 ms sampling resolution. These are observations of the CPU ceilings. Actual clocks and response times depend on the work. The initial discarded run had an elevated ceiling at a scheduled launch. I added a check before launching each job and allowed at most 850 ms for a busy desktop to settle. That waiting time counts toward the fixed energy window. The largest launch offset was 110 ms in the completed run. There were no protective pauses.

Both new timings reduced total program time in all six paired intervals. With `short` the median was **6.3% shorter** than with `standard`. Median energy fell by **0.5%** and fell in only four of six pairs. Treat that as approximately even. These short tasks ended within 2.05 seconds. They test the earlier step shared by both new settings. The repeated and mixed tests above separate the effects of the two burst durations.

For the first 18 and next 36 single-thread arithmetic launches, pooling the 18 observations per timing gave 81.07 GFLOP/s on standard, 97.79 on early and 100.26 on short. That benchmark calibrates its loop count before timing. I used fixed amounts of work for the energy decision. The paired summary keeps the separate series and links each measurement to its replayed report.

I selected `short` because it improved brief jobs, protected longer runs from the pauses observed here and preserved energy per fixed interval within about 1%. The short tests alone do not establish a difference between the two new choices. Future workloads can still cause a pause.

## Verification and reversal

From `~/Projects/eyelinux` these checks use no sudo and do not change live settings.

```sh
python3 -I -B adaptive/cadence/install.py check
python3 -I -B adaptive/verify.py
```

Only if the option is wanted and absent, the normal user can run `python3 -I -B adaptive/cadence/install.py install` once in their own Terminal on AC. It waits for an active local test to finish and prompts for sudo locally. Close any local interactive model session first. If installed, `eyelinux-cpu --timing standard` restores the previous timing without uninstalling, and `eyelinux-cpu` shows the current choice. To remove this option, run `python3 -I -B adaptive/cadence/install.py remove` in a normal Terminal on AC before removing any earlier service components.

The [trial](compare.py) only changes the mode and timing via the existing and new selectors. Experimental timing choices made by the trial expire after 100 seconds. It attempts to restore the previous choice after a normal stop. The independent thermal manager and the controller retain their own safety limits at all times. `eyelinux-cpu stock` selects the original CPU limits with any timing choice.
