# When to offer Ninja's `--log-priority`

**Use ordinary order unless all five conditions hold.** The log can prove some of them. Two need a person: whether a compiler cache is involved, and whether peak memory was measured.

Offer it for a full rebuild when:

1. One build in `.ninja_log` covers at least 90% of the known outputs.
2. That build wasted at least 10% of its time on idle job slots.
3. Repeated commands did not change, and took similar times, for at least 90% of the work.
4. At most 5% of object files finished in under a tenth of the average time. Cache hits look like that.
5. The user confirms that no compiler cache is involved and the work is the same, **and** a priority build at the planned job count has fit the memory budget.

[check.py](check.py) applies this to one log file. It only reads, and answers "ordinary" for anything missing, damaged or unclear. Nothing was installed and no build was run.

For the measured case, the Ninja project build, the answer is **offer at 8 jobs, ordinary at 9 or 12**.

## What the published runs show

These are measurements from 42 accepted receipts, replayed by [evaluate.py](evaluate.py).

| Workload with priority on | Time saved per block | Change in build memory peak | Answer if no increase is allowed |
|---|---:|---:|---|
| Ninja project, 8 jobs | 10.5 to 17.6% | −5.8 to −5.0% | offer |
| Ninja project, 9 jobs | 21.0 to 25.0% | +3.6 to +4.6% | ordinary |
| Ninja project, 12 jobs, budget runs | 36.2 to 42.1% | +29.1 to +31.3% | ordinary |
| Ninja project, 12 jobs, first runs | 32.2 to 41.1% | +28.9 to +30.8% | ordinary |
| 48 kernel objects, 12 jobs | 11.6 to 14.4% | +17.5 to +21.8% | ordinary |

A rule that looks only at time would have offered all five, and four of them raised the peak. Ninja logs no memory use, so the log cannot settle this.

Two useful facts came from the same logs:

- **The log shows which build a time came from.** Ninja 1.13.2 stores each command's start on the system clock and relative to its own launch. Subtracting them gives the launch time, which agreed within 2 ms inside every build. That exposes mixed histories.
- **Idle time shows whether there is anything to gain.** It was 17 to 42% in ordinary builds and 3 to 6% in priority builds.

## Rules compared

These are model estimates on invented workloads. There were 1,350 cases on seeds not used during development, and priority really saved at least 5% in 644 of them. A false offer saves less than that.

| Rule | Offers | False offers | Slower than ordinary | Useful cases missed |
|---|---:|---:|---:|---:|
| Any log exists | 1,350 | 706 (52%) | 315 | 0 |
| Newest times come from one build | 662 | 268 (40%) | 150 | 250 (39%) |
| Two full builds agree | 223 | 72 (32%) | 36 | 493 (77%) |
| Conditions 1 to 4 | 490 | 84 (17%) | 23 | 238 (37%) |
| **Conditions 1 to 4 and the user** | 322 | **39 (12%)** | **8** | 361 (56%) |

Memory was assumed measured in this table. The rules saw only log text. I also wrote the workloads, so this tests the logic, not how common each case is. The checker was fixed before the final seeds ran. Only a number in a comment changed afterward, and the scores stayed the same.

### Is the user's confirmation needed?

Yes, for the cache question. If every time in the log is a cache hit, the times can look normal together, and nothing in the log says whether the next build will hit the cache. Where users wrongly said there was no cache, conditions 1 to 4 still cut the slower builds from 60 to 3 out of 150.

Being strict about changed code costs more than it saves. In those 150 cases it avoided 28 false offers, 5 of them slower, but gave up 70 useful ones. If missed cases matter more, ask only about the cache.

## What failed or cannot be known

- **Requiring two matching builds** did not replace the user. Two builds with the same cache hits agree with each other, and 77% of useful cases were missed.
- **Changed commands.** The log holds a hash of the old command. Only Ninja can compute the new one, so the checker cannot see a pending flag change.
- **Lost history.** Deleting the build folder deletes the log. Ninja also drops older entries once a log has over 100 entries and more than three per output.
- **Projects never built in one go** always get "ordinary", which missed 85 useful cases out of 150.
- **After a priority build**, idle time is low and the answer becomes "ordinary". Decide once from an ordinary build and keep that decision until the project changes.
- **Small incremental builds** were not evaluated. Use ordinary order.

## Compared with Apple

The public [llbuild scheduler](../ninjareview/README.md#compared-with-apple) reviewed earlier uses no past durations, so it has no matching check to compare. No Mac was measured.

## Still to check on the machine

1. The cache hit check has never seen a real cache hit. Test it on a log from a project that uses ccache. It was silent on all 42 real logs, none of which used a cache.
2. Both real workloads benefited. A real project that should be refused, such as one with evenly sized files, is still missing.
3. Try a log built up from real incremental builds. Commands may run faster alone than the 1.5 times allowed here.
4. Measure peak memory for each new project and job count before offering it.

## Recheck

```sh
W="taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$W python3 -IBS test_check.py
$W python3 -IBS evaluate.py | cmp - results.json
```

The 13 tests use invented logs. All scores are in [results.json](results.json).
