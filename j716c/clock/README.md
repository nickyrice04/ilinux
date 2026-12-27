# Faster response, one clock controller

**Installed December 23, 2026, with the owner's approval. Balanced is the default.** `./check.sh` checks it, `./undo.sh` goes back, `./apply.sh` installs it again. Root is needed. No logout or restart.

**Corrected the same evening (last change 17:51).** The version from the morning had a fault in long builds, see below.

One small C program replaces the two Python clock services. It does three things:

1. **Uses the full clock range on AC.** Heat lowers it, not a fixed limit.
2. **Starts short work at full speed.** After a pause, clocks used to begin near 1.3 GHz and climb too late to help. The desktop and apps now carry a kernel hint (uclamp) that skips the climb. Background jobs do not.
3. **Follows the power menu.** The menu now offers Performance, which was missing.

## The fault in long builds, and the fix

During a long compile the morning version swung between full speed and **1.3 GHz** every 10 to 16 s, although this
page said it never went below 2.1 GHz. Scrolling and typing stuttered. The 45 s test here had missed it, because
a steady maths load runs much cooler than a compiler (56 W against 125 W at full clock).

**Cause:** a change of clock takes about 1.75 s to show in the temperature reading. The old rule cut again every
second while old heat was still arriving, then jumped back to full. **Now** it steers by where the temperature is
heading, counts the cut that cannot show yet, and after a pause resumes near the clock it last held.
`work/fitdelay.py` measures the delay, `work/sim2.py` is the heat model, and `test_clockd.py` fails if the cycle returns.

18-job compile on AC, medians, 40 s or more each:

| | Morning version (2 runs) | Now, Balanced (4 runs) | Now, Performance (final version, 2 runs) |
|---|---:|---:|---:|
| Time under 2.2 GHz | 35, 43% | 0% | 0% |
| Files built per second | 12.3, 11.0 | 14.4, 15.0, 14.5, 15.1 | 15.8, 16.6 |
| Late frames while scrolling | 31% | 5–6% | 2% |
| Key to frame, median, slowest twentieth | 12.6, 27.6 ms | 9, 15 ms | 8, 15 ms |
| Peak | 111 °C | 96–105 °C | 107 °C |

It settles near 3.4–3.6 GHz and 94 °C. The four Balanced runs span three small revisions of the new rule. Before the last one, Performance peaked at 110 °C, so its target is now 2 °C lower.
The safe ceiling, Power Saver, and programs that hold the clock lock still use the old rule unchanged.

## Steady small work no longer gets the full hint

**Added at about 20:00.** The hint made every small burst run at full clock, also in a video call, which is thousands of small
bursts a minute that gain nothing from it. Now each group of programs keeps the full hint for its first five seconds of steady
work and then gets half of it. Two quiet seconds bring the full hint back. The compositor always keeps it.

| | Full hint all the time | Now |
|---|---:|---:|
| 1080p AV1 call, added power | 6.9, 6.4 W | 4.7, 4.5 W on a quiet machine; 4.1, 4.4, 4.8 W beside other work |
| 720p VP9 call, added power | 1.4, 1.7 W | 1.2, 1.6, 1.4, 1.5, 1.5 W, no change |
| Scrolling, key to screen, program start, build speed | | unchanged |

A 720p call is too light to count as steady work, so it keeps the full hint. So the saving is about 2 W, and only for heavier calls.

## What it changes

Medians on AC, quiet machine unless noted. Raw numbers are in `runs/`.

| | Before | After |
|---|---:|---:|
| Large page update after a pause | 38–46 ms | 15 ms |
| Same, slowest tenth | 58–60 ms | 16–19 ms |
| Start a shell, Python, Node, editor (earlier pair, some background load) | 36–51, 44–79, 49–74, 22–30 ms | 25–26, 35, 32–33, 19 ms |
| Compile one C file (same pair) | 387–508 ms | 253–254 ms |
| GPU upload, read-back | 24–30, 27–28 GB/s | 47–48, 42–46 GB/s |
| 18 busy cores for 45 s, Balanced | 1,063 GFLOP/s, 30 W, 69 °C, fans off | 1,522–1,594 GFLOP/s, 55–59 W, 99–101 °C peak, about 2,800 RPM |
| Same, Performance | same as above | 1,690 GFLOP/s, 77 W, 106.5 °C peak, about 5,000 RPM |
| macOS, High Power, saved reference | | 1,705 GFLOP/s, 76 W, 108 °C peak, 5,657 RPM |
| Idle desktop | 8.4 W | 8.6 W |
| Constant scrolling, hint off and on | 21.5–22.4 W | 24.7–27.2 W |
| Controller's own CPU use | about 2% of a core | about 0.4% |

## Profiles

| | Ceiling | Heat target | Fans | Hint |
|---|---|---|---|---|
| Balanced, AC | full | 95 °C | from 86 °C, about half speed | full |
| Performance, AC | full | 104 °C, settles near 102 °C | from 92 °C, full range | full |
| Balanced, battery | 3,696 MHz | 80 °C | from 92 °C | half |
| Performance, battery | full | 92 °C | from 92 °C | full |
| Power Saver, or screen off on battery | 2,100 MHz | 106 °C | from 92 °C | off |

The hard limit is 110 °C everywhere. Then the ceiling drops to the safe level for at least 10 s and the fans go to full.

## Good to know

- Heavy all-core work is hotter and audible now. Power Saver is close to the old quiet behaviour.
- The sensor updates once a second, so a sudden heavy load can pass the 95 °C target by about 10 °C for a moment.
- Chats and benchmarks still get the safe clocks they ask for. A terminal chat waiting for typing holds 2,964 MHz, which its own check expects.
- `eyelinux-boost` now lowers the ceiling instead of raising it. Do not use it with this controller.
- If the program is killed, clocks return to the safe ceiling at once and it restarts within about two seconds.
- Not tested: sustained load on real battery power, and a hot room.

## Long builds on battery: slower on purpose

18 C++ compiles at a time, two runs in opposite order (`runs/effbuild.jsonl`). "Extra" leaves out what the idle Mac draws anyway.

| Clock | Files a second | Laptop | Extra energy per file |
|---|---:|---:|---:|
| 1.99 GHz | 42 | 34–36 W | 0.63 J |
| 2.4 GHz | 51 | 44–46 W | 0.71 J |
| 2.94 GHz | 61 | 57–58 W | 0.80 J |
| 3.3 GHz | 68–69 | 71–72 W | 0.92 J |
| 3.7–3.8 GHz | 77–79 | 85–92 W | 1.03 J |

On battery, Balanced aims for 80 °C. In the heat model a long build then settles between 2.0 and 2.4 GHz without swinging, which costs about a quarter
less energy per file than 3.3 GHz. I expected no saving and wanted to raise the target; the measurement says keep it. In a hurry, choose Performance: the model
settles near 3.2 GHz. Both are predictions for battery, measured only on AC.

## What was tried and left out

- **Lower ceilings.** 3,240, 3,696 and 4,044 MHz were slower for everyday tasks and saved no measurable energy.
- **Moving one busy thread between cores.** This is how macOS stays at 56 °C where Linux reaches 72–78 °C. It matches macOS here too, but gives no extra speed. It belongs in the kernel scheduler.
- **Discarded data.** `runs/burst-quantized-invalid.jsonl` had a 50 ms timing error. `runs/contaminated/` ran beside a stray busy process.
