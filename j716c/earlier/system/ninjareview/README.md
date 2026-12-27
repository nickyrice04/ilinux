# Ordering Ninja jobs by their previous duration

**Yes, a small opt-in patch can do this and leave the rest of 1.13.2 alone.** Stock 1.13.2 already loads the previous durations from `.ninja_log`, but only for its time estimate. The proposed patch adds `--log-priority`, which uses them to order commands that are ready to run. It adds 74 lines and changes one.

Nothing here has been compiled, not even syntax checked, and Ninja was never run. The logic was tested in an offline model. Every percentage from the model below is an estimate on invented workloads.

## Sources compared

| Source | Weight of a command | Pin |
|---|---|---|
| Release 1.13.2 | 1 each, so the longest chain by count goes first | tag commit `3441b633` |
| Master, 1.14.0.git, not in a release tag | previous milliseconds, or 1 if unknown | `c81aa3f9` |
| Proposed | previous milliseconds, at least 1, or the average if unknown. Commands not in this build count 0. | [pins.json](pins.json) |

All 185 release files and 196 master files matched the Git blob hashes of those commits. The installed package was not opened, so any distribution changes in 1.13.2-3 are unchecked.

The change on master is commit `67e093c`, merged in September 2026 through [PR 2686](https://github.com/ninja-build/ninja/pull/2686). It applies cleanly to 1.13.2 and is a useful comparison build, but it has no off switch. Taking all of master would also bring C++17, new restat and dyndep handling, a jobserver pool, and different compilation database output.

Upstream chose equal weights for 1.12 [on purpose](https://github.com/ninja-build/ninja/pull/2177). A tester of the earlier duration version reported [much higher peak memory](https://github.com/ninja-build/ninja/pull/2019#issuecomment-1076502406), because slow, large jobs all started together. That matters on this laptop.

## Why it is safe to switch on

- Priority only orders commands whose inputs are finished. It cannot start one early, exceed `-j` or a pool limit, or change which commands are out of date.
- Without the flag, the stock weighting code runs unchanged. With the flag but no usable times, the same code runs.
- The patch only reads the log, and the log format is unchanged. Stock Ninja rejects the flag with its usage text, so a mix-up is visible.
- Manifests with undeclared dependencies may fail in a new order. The order can also change from build to build, since each build updates the log.

## Behavior studied

| Area | Finding |
|---|---|
| Pools | Waiting pool commands follow the new weights. A command keeps its pool slot while it waits for a job slot, and commands released by the same input take slots in manifest order. Both limits exist in stock and on master. |
| Incremental | A clean command waiting on an order-only input adds its full time on master. The patch leaves it out. This fixes the small example, but moved the average by only 0.1 points in the larger model. |
| Dyndep | Weights are set once, before dyndep files load. A short C++ module interface can therefore start late, and commands found only through dyndep run last. Master has the same limit. |
| Multiple outputs | All outputs of a command are logged with the same time, and the first one found is used. After outputs are regrouped, that time can be stale until the next successful build. |
| Jobserver | Token counts and release are unchanged. 1.13.2 still notices a token freed by another program only after one of its own commands ends. Master fixes that separately in `9ec8b85`. |
| Failed or restat commands | A failure does not update the log. Commands dropped by restat keep their old time. |

**Possible stock bug, from reading the source.** `ScheduleInitialEdges()` queues pool commands without marking them scheduled. If a dyndep file then names one as an input while it is queued or running, it can be scheduled twice. That trips an assertion, or is undefined behavior in a release build. The model reproduces this with every policy. The same code is on master. I have not reproduced it in Ninja, and the patch does not touch it.

## Model results

Change in total build time against stock, 12 jobs, 120 seeds per row. Negative is faster. Brackets show the best and worst seed.

| Synthetic workload | Master weight | Proposed |
|---|---:|---:|
| Independent objects, noisy times | −20.3% [−41, 0] | −20.3% [−41, 0] |
| Same, 10% missing from the log | −2.8% [−32, +45] | **−16.8%** [−39, +15] |
| Same, half logged as cache hits | +1.6% [−28, +44] | +1.6% [−28, +44] |
| CMake-like project, noisy times | −18.1% [−38, −1] | −18.1% [−38, −1] |
| Same, 10% missing | −3.7% [−35, +37] | **−12.6%** [−40, +20] |
| Same, half logged as cache hits | +1.8% [−24, +48] | +1.8% [−24, +48] |
| Same, incremental | −7.1% [−28, 0] | −7.2% [−28, 0] |
| C++ modules | −5.7% [−37, +25] | −5.7% [−37, +25] |

The gain over master is in handling new files. The model has no compiler, memory, core types or contention, so do not expect these sizes. Upstream's [own measurements](https://github.com/ninja-build/ninja/issues/2682) on a Ryzen 7 7800X3D showed 1.3 to 5.1% on clean open source builds without a compiler cache.

### What did not work

- **Compiler cache hits.** Misleading times made builds slower on average. Example.
- **Exact times can still lose.** One six-command case went from 140 to 170 ms. In the model without pools, any such order stays under twice the best possible time.
- **Slow jobs bunch up.** In the first workload, 9.8 of the ten slowest commands overlapped on average, against 7.3 in stock.
- **Other estimates.** A separate average per rule gained at most 0.6 points. Treating short times as average helped after cache hits and with modules, but cost up to 8 points elsewhere. Neither is in the patch.
- **Refreshing weights after dyndep loads** improved the module case from −5.7% to −19.3%. It is not staged. It needs exact tracking of queued commands, because changing the weight of a queued one corrupts the queue, and it walks the graph again for every dyndep file.

All numbers are in summary.json.

## Compared with Apple

Apple's public [llbuild scheduler](https://github.com/swiftlang/swift-llbuild/blob/8121050481549140ef72b3ffdddfaaaf6ad05cbc/lib/Basic/LaneBasedExecutionQueue.cpp) offers name order or first in, first out, plus a separate high-priority queue. That file uses no durations. It does not show what Xcode's own build system does, and no Mac was measured.

## Still to check on the machine

1. Build stock and patched copies the same way. Apply log-priority-tests.patch and run `ninja_test`. Those six C++ tests only compile with the main patch.
2. Without the flag, `ninja -n -v` from both binaries should be identical on the same tree. Adding `--log-priority` shows the new order without running commands.
3. Time real builds in balanced order. Restore the same saved `.ninja_log` before every run, or each run changes the next. Include no log, a new slow file, an incremental build and a failing file.
4. Record peak memory for the whole build, foreground delay and energy as well as time. Put very large jobs in a pool if memory rises.
5. Try the pool and dyndep case above on a stock debug build.

Both binaries report 1.13.2, so tell them apart by hash or `--help`. Through CMake, use `cmake --build DIR -- --log-priority`. To undo it, drop the flag or reverse the patch.

## Recheck

From this folder, offline, in about 10 seconds:

```sh
W="taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$W python3 -IBS check_patches.py
$W python3 -IBS model/test_plan.py
$W python3 -IBS model/study.py traces
```

The 22 model tests include the adverse cases and the values expected by the C++ tests. The model leaves out load limits, the console pool and validations.
