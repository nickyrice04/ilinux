# Compiling while working on build 58

**Keep the installed default.** A faster background build always came at a measurable cost to the foreground syntax check in the [confirmation](CONFIRM.md). The fastest candidate cut the build from 6.735 to 5.384 seconds. Six foreground syntax checks took an extra 83 ms combined. The next experiment changed placement when foreground work ended and tested command order separately. The order change preserved foreground times. The Ninja experiment extends that idea to an actual build tool.

This addresses the Apple [cluster preference finding](../tools/README.md) with Linux-specific controls. The Linux utilization maximum is a scheduler hint. It allowed higher-capacity cores to help. With no eligibility restriction, 38.6% of sampled build process placements were on those cores in the last experiment. This is a small Clang workload on this machine with its normal services running. No other device, live graphical work, model or interactive session was part of the test.

## New balanced comparisons

Four blocks, four job policies each, same kernel, Balanced profile, AC, controller mode and backlight. Each arm finished exactly 48 checked objects, three syntax checks on each of two sources and 360 periodic CPU wakeups at 120 Hz. No wake missed a whole period. No memory or task limit event occurred. Peak sampled chip temperature was 56.8 °C. Mean foreground times sum the six checks without the gaps. Upper percentiles are pooled nearest ranks. Look at the tail by file as well as across both.

| Policy | Mean build s | Foreground s | P95 ms combined | P95 ms open | P95 ms mutex | Wake P99 µs | System J estimate |
|---|---:|---:|---:|---:|---:|---:|---:|
| B · 12 jobs, CPUs 0–11 | 6.735 | 2.395 | 419.9 | 392.4 | 424.6 | 118 | 234.8 |
| R · 12 jobs, all, hint | 5.608 | 2.462 | 432.3 | 401.7 | 434.3 | 78 | 255.7 |
| S · 12 jobs, 0–14, hint | 5.827 | 2.461 | 431.5 | 400.8 | 435.8 | 74 | 247.2 |
| T · 13 jobs, 0–15, hint | 5.384 | 2.477 | 434.0 | 412.6 | 434.4 | 79 | 250.8 |

R, S and T each beat B on build time in all four blocks, by 16.72%, 13.47% and 20.06% across means. All three exceeded both foreground limits. Even the lower-cost S option raised mean and P95 by 2.78% and 2.76%. B's single worst wake was 1.83 ms. This experiment cannot establish actual frame presentation or typing response. The small number of blocks matters, particularly in the tails.

**Energy remains unresolved.** All candidates in this set had higher mean equal-window energy estimates than B at every tested 0–2 s offset. For T the difference ranged from +16.0 to +21.5 J. Every block failed at least one idle matching check. The related registers sometimes fell out of step or disagreed beyond the limit, and CPU activity outside the experiment varied. No policy gets a savings claim. See the [meter analysis](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/meter/README.md) and the earlier [CPU study](../../cpu-december-21/README.md) for context. The latter used different work.

[Confirmed data](confirm.json) · [per-comparison gates](selection.json) · [controller](confirm.py) · [13 offline checks](test_selection.py). To verify the original measurements from this directory, use a low priority core and the archived data only.

```sh
taskset -c 1 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IBS test_selection.py
taskset -c 1 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IBS selection.py | cmp - selection.json
```

## Why these policies

| Study | Main result | Why try another |
|---|---|---|
| [Placement](PROTOCOL.md) · [data](screen.json) | At 12 jobs, unrestricted took 5.848 s, installed 6.635 s, unrestricted with a 754 hint 5.793 s. | Hint reduced the pooled wake P99 from 273 to 75 µs. Foreground checks still slowed compared to B. |
| [More workers and low weight](ROUND2.md) · [data](parallel.json) | Low group weight and 16 jobs with the hint gave 4.810 s. Wake P99 was 1,072 µs, vs 77 µs at 12. | Separate transient group weight changes the relationship with other jobs. Avoid moving the command out of its own terminal's group. |
| [Intermediate](ROUND3.md) · [data](middle.json) | At ordinary weight the 14-job option lost one block. Wake P99 moved from 380 to 612 µs in the [replacement block analysis](REPEAT.md). | Keep a smaller job count. Record the [sensitivity result](middle-repeat.json) alongside the original. |
| [Fresh confirmation](CONFIRM.md) | No arm met the full criteria. | Use the chosen thresholds consistently. The default remains appropriate for foreground work. |

The [staged launcher](eyelinux-build) adds an explicit opt-in for the tradeoff. The [generator](create_launcher.py) checks the original pin. The candidate preserves a tighter inherited mask and utilization limit. The caller still supplies the build's job count. No automatic job injection, changes to the current profile, or new scope. [Real child checks](launcher-test.json) include process identity, argv, priority, a jobserver descriptor, cancellation and a byte-identical normal preview. The first run was refused above the temperature gate and the later run passed with the same limits. [Placement](../placement/README.md) is a separate mock-tested alternative with scope and terminal lifetime questions still open. None of these changes are installed.
