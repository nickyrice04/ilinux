# Keeping the desktop responsive during a build

**The nice value in `eyelinux-build` does not protect the desktop.** On this kernel nice ranks threads only inside one CPU group. Orca terminals, applications and Hyprland are in three separate groups with equal weight. When a browser or compositor thread shares a CPU with a build started in a terminal, the kernel's own arithmetic gives each half, at nice 0 or nice 10. Only the CPU mask helps, by leaving the Super cores free.

The [candidate](eyelinux-build) starts the build in systemd's existing `background.slice`, which already has weight 30. It adds no service or setting. It passed 11 offline tests with a stub in place of `systemd-run`. **It has not been installed, run in a real scope or timed.**

[Launcher diff](eyelinux-build.diff) · [Helper diff](eyelinux-background.diff) · [Share arithmetic](shares.py) · [Measured replay](replay.py) · [Tests](test_placement.py)

## Comparison

This is arithmetic from the kernel source, for threads that never sleep and a 12-job build. It is the split of CPU time. It is not a speedup or a latency.

| Launch policy | Browser | Compositor | Same terminal slice | One foreground thread per CPU (browser) |
|---|---:|---:|---:|---:|
| Ordinary command | 50.0% | 50.0% | 50.0% | 64.9% |
| Nice 10 only | 50.0% | 50.0% | 90.3% | 64.9% |
| `eyelinux-build` now | 50.0% | 50.0% | 90.3% | 70.2% |
| `eyelinux-background` now | 80.0% | 50.0% | 50.0% | 86.0% |
| **Candidate** | **76.9%** | **76.9%** | **76.9%** | **86.3%** |
| Candidate with `--all-cpus` | 76.9% | 76.9% | 76.9% | 83.8% |
| Candidate, slice weight set to 10 | 90.9% | 90.9% | 90.9% | 94.6% |

The first three columns are the foreground thread's share of a CPU it has to share with a build worker. The last is the share of total CPU capacity that 18 foreground threads would get.

* **The candidate gives something up.** A program in the same terminal slice as the build drops from 90.3% to 76.9%. That includes other Orca terminals. Setting the slice weight to 10 removes this loss. It needs a two-line user drop-in, which I did not create.
* **`eyelinux-background` has a similar gap.** Its weight of 25 applies only against other applications. If the job is the only `app.slice` thread on a CPU, that slice still gets a full share against the compositor. The second diff moves it to `background.slice`.

## What earlier measurements say

These are recomputed from the original saved runs. Nothing was benchmarked for this report.

| Question | Measured result | Agrees with the arithmetic? |
|---|---|---|
| Nice 10 alone, separate scopes | Foreground work rate changed by −1.1% to −6.0% in four pairs | Yes, no benefit |
| Weight 25 and nice 10, separate scopes | +12.0% to +20.5% in four pairs. The other job took about 2.5% longer. | Direction only |
| Weight 25 alone | +4.4% to +5.5% in three pairs | **No.** It predicts the same result as with nice 10. |
| Compositor replies with `eyelinux-background` settings | p99 0.726 ms before, 0.986 ms after. Replies over 1 ms went from 18 to 20. | Yes, no benefit |

The third row is unexplained, so the candidate keeps nice 10. Sources are the [competition and compositor tests](../../gains/DESKTOP.md).

**The compile study never tested contention.** Its foreground checks ran in the build's own group and waited 1.6–3.7 ms out of about 410 ms. Its energy and build-time results still hold.

| Mask 0–11 against all CPUs | 8 jobs | 12 jobs |
|---|---:|---:|
| Build time | +16.57% | +12.72% |
| System energy | −7.46% | −7.93% |
| Mean Super cluster clock, all CPUs → mask | 2,536 → 1,059 MHz | 2,516 → 1,213 MHz |

**The mask can slow light foreground work.** In the [encoder test](../../background/README.md), a 120 Hz probe's p95 work time rose from about 0.5 ms to 2.5 ms when the encoder was confined to CPUs 0–11. Its p95 wait to start stayed near 0.1 ms and it missed no ticks. A Super cluster left idle at a low clock would explain it, but that run recorded no clocks. It also used stock CPU limits, before the automatic CPU service.

## Linux and macOS

| | Linux 7.3 here | macOS |
|---|---|---|
| First decision | CPU group weight. Nice counts last, inside the group. | [QoS class first](https://github.com/apple-oss-distributions/xnu/blob/main/doc/scheduler/sched_clutch_edge.md), across all applications, then thread group, then thread priority |
| Background delay | Proportional share, no class deadline | Target start latency of 0 ms for foreground and 250 ms for background |
| Placement | Hard CPU mask in `eyelinux-build` | A preferred cluster per thread group. Threads can still move or be stolen. |

Both designs group threads and avoid starving background work. The main divergence is that a Mac background class applies against every application, while Linux nice does not. Moving the build to a low-weight slice is the closest native equivalent. Apple's document comes from the public `main` branch, not the exact macOS builds in the [Mac reference](../../mac-reference/README.md). That reference has a single-thread result of 125.4–125.6 GFLOP/s at interactive priority and 32.7–33.1 in the background class. There is still no Mac measurement of two competing jobs.

## Kernel basis

* The default group calculation is `calc_concur_shares` in [this kernel's source](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/kernel/sched/fair.c). It scales a group's weight by its running threads, so a 12-job build carries a full group weight on each of 12 CPUs. A nice value cancels out when the build is alone in its group on that CPU.
* The running kernel contains this function. The active mode is a debug setting that needs root to read, so I am relying on the source default. Under the older `smp` mode the browser figures would be 92.3% now and 97.6% for the candidate, or 64.3% and 81.5% with one thread per CPU. [Both modes](shares.json).
* Live weights read on December 22 were 100 for the Orca, application and session slices and 30 for `background.slice`.

## What the candidate changes

* **Affinity:** it uses the inherited CPUs that fall within 0–11 and never adds one. The current tool exits 125 if any of the 12 is missing. A parent limited to the Super cores keeps its mask.
* **Limits:** it stays where it is if the inherited group has a memory or CPU quota, since leaving would drop that limit. It says so on stderr.
* **Concurrency:** it warns if an explicit job count exceeds the allowed CPUs. It never edits the command. Tools that size themselves from affinity see the narrowed mask.
* **Nesting:** a nested call inside `background.slice` runs directly. Both GNU Make jobserver styles passed with the stub.
* **`--all-cpus`:** keeps the lower weight without the mask, for a faster build.

Three behaviors differ from today. The build sees a new `INVOCATION_ID` variable. If systemd refuses the scope, the command does not run and the status is 1. An executable script with no interpreter line also returns 1 instead of 126. These come from reading [systemd 262](https://github.com/systemd/systemd/blob/v262/src/run/run.c).

## Still needs a physical check

1. Run one small build and confirm its group, weight, exit status, Ctrl-C and an inherited Make jobserver.
2. **Close or stop an Orca terminal during a build.** The build is no longer in Orca's scope, so stopping that scope may leave it running. Do not use the candidate in agent terminals until this is known.
3. Repeat the 12-job compile with at least eight busy foreground threads in `app.slice`. Compare the current tool, the candidate and `--all-cpus` in both orders. Record foreground p99, build time and energy.
4. Repeat the 120 Hz probe under the current CPU service. If the slow tail returns with the mask, make `--all-cpus` the default.
5. Try slice weight 10 only if same-terminal response gets worse. It affects everything in `background.slice`, which now holds one small session watcher.

```ini
# Proposed only: ~/.config/systemd/user/background.slice.d/weight.conf
[Slice]
CPUWeight=10
```

## Integrating and rechecking

Remove the installed copy with the existing `manage.py undo` first. Apply the diff in `summit/cpu/buildjob` and update the pinned hash in `manage.py` to `5c26acda2ed4e06e9d6408d01a2c7c94c9a341e533921b1c50273c37ab0b8876`. The existing `check.py` needs two changes: it expects a restricted mask to fail, and it expects empty stderr where the new fallback note appears. It also uses `/dev/shm`, so move its scratch folder before running it. To go back, undo and reinstall the previous version.

From this directory:

```sh
limit="taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$limit python3 -IBS test_placement.py
$limit python3 -IBS shares.py | cmp - shares.json
$limit python3 -IBS replay.py | cmp - measured.json
./eyelinux-build --dry-run -- make -j12
```
