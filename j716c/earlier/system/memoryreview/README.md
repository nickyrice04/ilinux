# Memory and the browser · 22 December 2026

**The biggest risk is that Chromium on Linux gets no low-memory warning, so background tabs stay loaded until the kernel starts killing programs.** This machine has no swap to slow that down. Chromium's Mac build does get a warning from macOS.

**Nothing here should be installed yet.** No saved record says how much memory the browser uses on this machine, so I can't show a measured saving. The comparison below uses made-up tabs and jobs.

## What the evidence shows

| Finding | Kind | Source |
|---|---|---|
| 122 GiB RAM, no swap, 110 GiB available, no stalls | Saved reading, one moment | [Headroom sample](../../resilience/headroom/sample-20261221-161312.json) |
| Chromium 153 creates no memory-pressure source on desktop Linux | Source | `cr_sys_evaluator.cc:44` |
| Its emergency tab discard is on by default, but it waits for that signal | Source | `cr_urgent_policy.cc` |
| Every tab process gets kill score 300, including the one in use. Only ChromeOS ranks tabs by use | Source | `cr_child_launcher_linux.cc:103` |
| Other user processes were at 200 | Saved reading | [Graphics limits audit](../../bridge79/graphics/limits/v1/AUDIT.md) |

**Why tabs can go first.** The kernel adds a tenth of RAM, 12.2 GiB, to a tab's size when ranking it against a program at 200. A 300 MiB tab is therefore killed before any single program smaller than about 12.5 GiB. Among tabs, the largest goes first, even if it is on screen. If one program is larger than that, it is killed instead, as in the [incident](../../resilience/README.md).

This is calculated from the kernel source. It has not been observed here.

## Compared with macOS

- **Agree:** both systems let an ordinary app listen for memory pressure. Linux offers stall notices, which [GLib](https://gitlab.gnome.org/GNOME/glib/-/blob/main/gio/gmemorymonitorpsi.c) and [systemd](https://systemd.io/PRESSURE/) already wrap. Apple offers a [dispatch source](https://developer.apple.com/documentation/dispatch/dispatchsource/makememorypressuresource(eventmask:queue:)).
- **Differ on timing:** macOS warns when uncompressed available memory falls below half of the total it counts as available. Linux reports time already lost to stalls.
- **Differ on slack:** macOS [compresses memory and swaps to disk](https://support.apple.com/guide/activity-monitor/check-if-your-mac-needs-more-ram-actmntr34865/mac). This machine had no swap.
- **Differ on who goes first:** when pressure rises, macOS closes idle background services that opted in, one per second. The Linux kernel ranks by size and score.
- **Differ in the browser:** Chromium listens on macOS and not on Linux.

These are source and documentation comparisons. There is no matching Mac measurement.

## Strategies compared

[model.py](model.py) runs 40 made-up tabs (16.1 GiB) against jobs that need 3,000 MiB more than is free. "Lost" counts killed tabs, killed jobs and discarded tabs with typed form text. A discarded tab only reloads when visited.

| Strategy | Slow growth, 10 programs | Quick growth, 10 programs | One large job | Reloads when nothing was wrong | Checks per hour, healthy |
|---|---|---|---|---|---:|
| As shipped | 4 lost, with the active tab | 4 lost, with the active tab | Job lost | 0 | 0 |
| Memory Saver, 4 hours | 0 | 0 | 0 | **24 tabs** | 0 |
| Browser extension, every 30 s | 2 forms lost | 4 lost | Job lost | 4 | 120 |
| Mac-style notice, one tab per 5 s | 0 | 3 lost | Job lost | 4 | 720 |
| Free enough to reach 5% | 0 | 0 | 0 | 4 | 720 |
| **Same, with relaxed checks** | **0** | **0** | **0** | **4** | **80** |
| Same goal, started by stall notices | 0 | 1 lost | 0 | 0 | 0 |
| Growth-aware | 0 | 0 | 0 | 12 | 720 |

Growth is 40 MiB/s, 1,000 MiB/s and 300 MiB/s. The reload column is the worst of three cases where everything would have fit.

- **Best candidate:** free enough tabs to reach a 5% reserve, and check less often while plenty is free. It lost nothing at any of the 60 check timings tried. It worked until the shortage passed 12,000 MiB, which is about all the tabs it may discard.
- **Copying the Mac behavior is not enough.** One tab every five seconds is too slow for quick growth. ChromeOS already discards to a target.
- **Stall notices cost nothing while idle but come late.** The result depends on my guess that stalls begin at 1 GiB free. At 2 GiB it lost nothing, and at 256 MiB it lost four tabs.
- **Rejected: the extension.** Chromium's discard call for extensions skips the typed-text protection (line 251).
- **Nothing here helps at incident speed.** At 5,900 MiB/s every strategy lost the job. The [job limits](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/budget/README.md) remain the answer for that.

## What you can do now

Memory Saver is built into Chromium, needs no privileges and can be switched off again. It is off by default in this source. I did not read your setting. It keeps typed text, pinned tabs and audio, but it reloads old tabs even when memory is plentiful. With 110 GiB available, I would leave it as it is until the first check below.

The best candidate belongs inside Chromium. It needs a Linux pressure source and the ChromeOS target path enabled for Linux. I did not write or build that patch, since a Chromium build is far beyond the limits for this task. It suits an upstream proposal.

This complements the [memory notice](../../resilience/headroom/README.md), which uses the same 5% line but only warns.

## Still needs a physical check

1. Browser memory on a normal day, from Chromium's own Task Manager. If it is only a few GiB, this work can stop.
2. The kill scores of real tabs.
3. How much free memory remains when stalls begin on this kernel.
4. How much memory a discarded tab really returns, and how long it takes to reload.

Do not test this by filling memory on the live desktop.

## Limits and mistakes

- The model ignores file cache, shared memory between tabs, GPU memory and the time a discard takes. All of these could make real results worse.
- Tab sizes, ages and growth rates are invented. The active tab is the largest by design, which is why it is killed first.
- My first fault test passed for the wrong reason: a rounding error in one check made every version look broken. It is fixed, and each of the seven faults now names the check that caught it.
- Public downloads and test commands used the CPU and memory limits. A few plain file reads and file writes did not.
- I read no live memory, process, browser or settings data, and changed nothing outside this folder.

## Tests

Rules, source checks and deliberate faults all pass. The parts are independent and take about five seconds together.

```sh
cd summit/system/memoryreview
L="taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
for p in rules sources faults; do $L python3 -IB tests/test_model.py $p & done; wait
$L python3 -IB model.py     # about 15 seconds
```

Full results · JSON · Sources and hashes
