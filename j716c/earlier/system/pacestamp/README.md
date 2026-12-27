# Can an ordinary window catch wrong frame times? · 22 December 2026

**Yes, with the `pace` tool as it is.** No C patch or rebuild is needed. The visible trial is four runs, about a minute in total. It can show that build 58 reports impossible times. It cannot show why.

**Do not use the trial in versions/README.md.** In my model its steady GPU load never exposes the fault, and a heavier steady load wrongly clears the driver. Its command also runs outside the lab's temperature and lock checks.

Nothing here has run on the screen. The results below come from made-up records.

## What each saved value can tell us

| Value | Use | Limit |
|---|---|---|
| Frame time (`present_ns`) | Two frames under 8.08 ms apart are impossible on this screen | Shows a wrong time, not its cause |
| Whole microseconds | Driver times always have them. The desktop's own clock almost never does. | |
| Counter (`msc`) | 0 means no real flip. The same value twice means one flip answered two frames. | Build 58 works it out from the reported time, so it is not independent proof |
| `clock_id` | Must be 1 for Hyprland | |
| `refresh_ms` | With `--hz 100`, a result of 10 means the desktop gave no rate, as with variable refresh | Keeps only the last rate given |
| Flags | Not saved, and little is lost | The display library always claims a hardware clock for normal flips, even for build 58's estimate |
| JSON summary alone | Not enough | It has no gaps between shown frames |

**Why no patch:** saving flags, per-frame refresh and arrival times could help explain a fault. It would not change what to do about it.

## The trial

The delay has to be irregular. `pace` can already do that by rebuilding a 16 MiB buffer on every fourth frame.

| Run | Settings |
|---|---|
| All four | `--present wayland --hz 100 --warmup 120 --frames 1320 --csv <file on disk>` |
| 1 and 4, quiet | add `--events none` |
| 2, late | add `--events alloc --event-every 4 --instances 75000` |
| 3, late | add `--events alloc --event-every 4 --instances 125000` |

The instance counts are estimates from one archived run. The reader refuses a late run whose GPU time is over 5 ms.

**Before it can run,** the coordinator must add a visible-desktop mode to the lab's guard, with its lock, AC and temperature checks, plus a memory limit. The current runner only opens a private desktop. I did not write that mode.

**For the owner:** build 58, no external display, variable refresh off, window visible, hands off for a minute. Stop at any stutter that bothers you.

Save each run's printed JSON as `pace.json` beside its `frames.csv`. Then run `stamps.py 58 run1 run2 run3 run4`.

| Reader says | Do this |
|---|---|
| Wrong times reported | Move to build 80 or later, or bring its change back. Both use the firmware's time, whichever cause it is. |
| Not seen | Leave build 58 alone on this point |
| No verdict or unclear | Fix the stated reason and repeat once at most |

"Wrong times" needs at least 10 impossible gaps in both late runs, none in either quiet run, and at least 90% of them the size build 58's 0–1 ms guess would make.

## How it did on made-up records

There are 24 trials per message delay, half with the desktop's drawing held up behind the window's.

| Truth | Wrong times | Not seen | No verdict or unclear |
|---|---:|---:|---:|
| Build 58, completion message 0.3, 1 or 1.5 ms after the frame | 72 of 72 | 0 | 0 |
| Build 58, message after 2 ms | 0 | 21 | 3 |
| Correct times, message after 0.3 ms | 0 | 18 | 6 |

- **"Not seen" does not mean correct.** With a 2 ms message delay the times are still off, but neighboring frames differ by under 0.3 ms. The earlier report thinks a delay near 2 ms is likely, so expect this result.
- **The late clock reading is not tested.** With the recorded build delays it left only a few isolated gaps, so 11 of 12 modeled trials came back unclear. I left the 12-job build out because the remedy is the same.
- The reader also rejects or sets aside variable refresh, other display rates, the wrong clock, desktop-made times, cancelled and repeated flips, uneven quiet runs and isolated gaps.

## Two more corrections to the earlier report

- **Its "real data gave no false alarm" is not evidence.** Those private runs have a counter of 0 throughout, and times the private desktop generated. The new reader rejects both.
- **Its check counts one flip answered twice as an impossible gap.** That is a false alarm.

## Compared with macOS

Both let an app ask when its frame appeared. Apple's page says Metal returns [0 for a dropped frame](https://developer.apple.com/documentation/metal/mtldrawable/presentedtime). Build 58 gives a dropped frame a normal-looking time. No Mac recording exists here to compare.

## What failed, and what is left

- My first model used a steady load and found no impossible gaps at all, even with times wrong by 1 ms. That exposed the problem with the earlier plan.
- My first reader mistook lost flips for late frames. Fixed and tested.
- **Assumed, not measured here:** the 8.33 ms minimum comes from a driver comment about another M5 Max. The delay sizes come from four archived buffer rebuilds.
- **Still physical:** the guarded trial above.

## Recheck

```sh
taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- \
  python3 -IBS summit/system/pacestamp/test_stamps.py
```

All 24 tests pass, and they caught nine deliberate faults put into the reader. The Hyprland 0.56.2 and Aquamarine 0.15.1 files I relied on for flags and times match their public release tags.

## Integrated caller

Use the prepared caller and its hold conditions for any future visit. The integrated test rejects masked negative results and preserves reasons for refusing a completed run. Only CPU containment and synthetic checks have run.
