# Less work per thermal cycle · 22 December 2026

**[fan-cache.patch](fan-cache.patch) removes 45–50% of the thermal manager's CPU time per cycle in a synthetic replay, with every sensor read and check kept.** It has not been installed or run on the live service.

Every second the manager lists all the files of every hwmon device to find the two fan speed files it reports. The patch remembers those two paths until the set of devices changes. It touches only `fans()`, which fills `fans_rpm` in the status file. It has no part in throttling or fan control.

Expect a live saving between 0.6 and 4 ms of CPU per second, at most about 0.4% of one core. Don't expect a visible change in battery life.

## The cost today

[Two saved idle runs](traces.py) confirm the earlier figure.

| | idle-1z1k1cnx | idle-l78pw4sw |
|---|---:|---:|
| CPU per second | 7.83 ms | 7.87 ms |
| Range across windows | 6.95–8.68 ms | 6.64–9.14 ms |
| Time between cycles | 1.011 s | 1.010 s |

The loop already runs only once a second, so there are no spare wakeups to remove. The cost is inside the cycle. This is where it goes in the replay, with 150 temperature channels and warm caches:

| Part of an idle cycle | CPU | Share |
|---|---:|---:|
| **Fan speeds for the status file** | **351 µs** | **52%** |
| Limit check on three clusters | 139 µs | 21% |
| Fan control, six reads | 84 µs | 12% |
| Status file | 52 µs | 8% |
| Settings, request, hotspot and wake switch | 48 µs | 7% |

The folder is large because the driver adds two files for every readable temperature key.

## Two candidates under the same controls

Each version ran on the same synthetic files, interleaved on one core with a real one second wait between cycles. Values are medians of 22 cycles.

| Run | Today | [Plain listing](fan-listing.patch) | **Remembered paths** | Remembered paths and unbuffered reads |
|---|---:|---:|---:|---:|
| 150 channels | 1,878 µs | 1,566 µs (−17%) | **934 µs (−50%)** | 772 µs (−59%) |
| 150 channels, order rotated | 2,142 µs | 1,689 µs (−21%) | **1,178 µs (−45%)** | 886 µs (−59%) |
| 400 channels, order rotated | 1,170 µs | 884 µs (−24%) | **582 µs (−50%)** | 420 µs (−64%) |

- **Plain listing** was my first candidate. It lists the same folders more cheaply and needs no memory between cycles, but it saves less than half as much.
- **Remembered paths** is the recommendation.
- **Unbuffered reads** passed the same tests. I left them out because they change the function that reads the hotspot, for a smaller gain. The code is in [build.py](build.py) as `cache+raw`.

Compare within a row only. The core's clock was not recorded and clearly differed between runs.

## Why remembering the paths is safe

- **Device changes are seen in the next cycle.** Each cycle lists `/sys/class/hwmon` once and compares names and inode numbers. The kernel puts a generation count in those numbers, so a device that is removed and added again never looks like the old one.
- **Half-added devices are not remembered.** The kernel publishes a device's link before its files and adds its `power` folder after them. Until every device has that folder, the patch lists everything each cycle, as today.
- **Fan speeds are still read fresh every cycle.** Only the search for the files is skipped.

## Evidence that behavior is unchanged

[test_thermal.py](test_thermal.py) runs the real `main()` of each version with a virtual clock, fake outputs and private files. Each cycle must match in file opens and their order, status file bytes, CPU limits, fan targets, log lines and wait. All 9 tests pass.

- **17 written plans** cover heating through every trip point, sensor loss, bad and refused fan values, late modules, device replacement, slow registration, settings changes, guarded requests with early wakes, outside changes to the limits, a blocked status file and a clock step.
- **100 random plans** mix these faults, including changes in the middle of a cycle.
- **Stop signals** at every second file open across three cycles left the same limits, fans and log.
- **11 deliberately wrong versions** were all caught. They include keeping paths for ever, trusting a half-added device, skipping the limit check and reusing fan control's own readings.

**One difference is possible.** If a fan device is replaced while the fan report is being read, that one report can differ. It happened in 6 of 327 attempts to provoke it. Only `fans_rpm` differed, and the next cycle matched.

## Limits of the estimate

- **Most of the live cost is not reproduced.** A synthetic cycle takes 1.2–2.1 ms and a live one 7.9 ms. A slower idle clock, real sysfs files and SMC traffic could explain the gap. I measured none of them. The 4 ms figure assumes the live cycle divides up the same way. The 0.6 ms figure is the smallest saving measured here.
- **The number of temperature channels on this Mac is unknown.** I found no saved count and did not look at the live folder.
- **Power will not show it.** In a saved idle run the CPU requester used 7.2 ms more per second under the adaptive profile than under stock. Mean power was 10.63 W against 10.65 W.
- **Cycles come slightly sooner.** The one second wait starts after the work, so less work shortens the 1.010 s period by the time saved. Rules that count cycles, such as three cool cycles before a raise, shorten equally, by under 0.5%.

## Compared with macOS

- **Shared approach:** thermalmonitord also [creates a timer](../tools/README.md). Its interval is not known.
- **Difference:** the manager's own notes say macOS holds its 110 °C die limit in the power-management processor. No driver here runs that processor, so this program is the CPU's thermal throttle. That is why I did not consider slower sampling, and why the patch keeps every read.

There is no macOS CPU figure for this work to compare against.

## Work I left alone

- **Limit check.** It rereads the frequency tables each second. Six of its nine reads look constant, but it is the enforcement step.
- **Second fan reading.** The status file reads both fans again just after fan control does. Sharing the values would save two SMC requests a cycle but would change what is reported when a fan fails.

The [CPU requester patch](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/idle/README.md) covers a different program and does not overlap.

## Before installing

The [incident hold](../../resilience/README.md) stands. These steps need the owner present, because a restart puts the safe limits back.

1. List `/sys/class/hwmon/*/power`. If any device lacks that folder, the patch is harmless and saves nothing.
2. Ship it as a new file with its own service override. The patched copy hashes to `4ebaf6cc…`. Editing the installed file would break the `4d125f5d…` pins in [setup.py](../../adaptive/light/setup.py), [reserve_guard.py](../../cpu-december-21/reserve_guard.py), [services.py](../../ktrial/ktrial/services.py) and [probe.py](../../bridge79/cpu/probe.py). To roll back, remove the override and restart the service.
3. Confirm two fan values in the status file, a normal early wake and a clean stop.
4. Alternate both versions in idle windows and compare `CPUUsageNSec`. Single windows vary by 2.5 ms per second, so a small saving needs many of them.
5. Check one suspend and resume.

The patch also applies on top of the two earlier uninstalled versions of this file, in floor-review and [cpu-fix](../../neon/cpu-fix). I did not test those combinations. On any other kernel the service runs the vendor manager, which has the same listing and is not patched here.

## Rerunning

```sh
run() { taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IBS "$@"; }
cd summit/system/thermal
run build.py                          # patches match the pinned source
run test_thermal.py Patches
run test_thermal.py Work Sensitivity  # 3 s
run test_thermal.py Equivalence       # 33 s
run measure.py parts 150              # raw results in parts.jsonl
run measure.py paced 150 0            # raw results in paced.jsonl
```

Run the parts separately. Together they can reach the 45 s CPU limit. That limit also makes Python's process clock advance in 1 ms steps, so the timings use the thread clock.

**Departures from the resource wrapper.** Two short scripts that searched saved JSON files, one clock check, and small edits and text searches ran without all of the limits. One early test run hit the CPU limit and one faulty test hit the memory limit. Both were fixed. I read the installed programs, service files and settings as text. No live sensor or status file was read, no service was contacted, and nothing outside this folder was changed.
