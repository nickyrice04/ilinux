# Was the 5–7 J saving real? · 22 December 2026

**Update, 05:45 EST.** The six-block run is complete. System energy was equivalent within the prespecified margin of 1 J per build. The choice retains a measured speed and memory advantage. This page preserves the analysis that prompted the new run.

**Most of it was background work that landed on two baseline runs.** B (priority flag, 8 jobs) measured 5.1–6.9 J below A (stock order, 12 jobs) across the five timing offsets. Two of the four blocks point the other way, and about 70% of the gap arose after the builds had finished. The earlier verdict, "energy savings remain unverified", stands.

**One more run is worth doing within six hours, but only on a quiet laptop.** It takes about 17 to 25 minutes with its pilot under [the new protocol](PROTOCOL.md). If other agents stay active, skip it, because it would almost certainly end without a result. B was chosen on time and memory, so that choice does not depend on this.

This was an offline review of saved receipts. Nothing ran live, and no file outside this folder changed.

## Where the gap came from

Measured, B minus A in joules:

| Block | Earlier window, no offset | One value per meter update | After removing background CPU |
|---|---:|---:|---:|
| ABDC | +3.7 | +1.4 | −1.6 |
| BCAD | +0.5 | +3.1 | −1.1 |
| CDBA | −18.0 | −18.1 | −3.3 |
| DACB | −13.8 | −15.0 | −2.9 |
| **Mean** | **−6.9** | **−7.1** | **−2.2** |
| 95% interval | −23.7 to +9.9 | −24.6 to +10.3 | −3.9 to −0.6 |

- Of the −7.1 J, −2.1 J arose while the builds ran and −5.1 J after they ended. In the last two blocks, A's recovery period caught bursts of about 5 W. Background processes used 5.6 and 4.6 CPU seconds in those two A windows, against 1.5 and 1.1 in its first two.
- C and D also look cheaper than A, by 6.3 and 9.0 J. They share the same two affected A runs, so they are not independent support. Neither are the five offsets, which reuse one set of readings.
- The last column is a lead, not a finding. I chose that correction after seeing the data, and four blocks cannot give a sign test below p = 0.125. It suggests a real saving nearer 2 J per build than 7 J.

## How the two meters move

- **They are one measurement.** In all 3,077 updates across 133 receipts, the system reading equals the adapter reading it follows, within 2 mW. Battery flow was zero throughout.
- **The adapter register shows the average of the last second.** Against CPU use, a 0.9 to 1.0 s average with 0.05 to 0.1 s of delay fits best. The system register fits the same way one second later. One steady clock within 0.25% of 1.000 s fits every receipt.
- **macOS shows the same delay.** All 64 consecutive pairs in an archived Mac log match exactly, so the delay comes from the controller rather than Linux. That log has no matching build, so it cannot help with the energy question.
- **The old 2.5% agreement check compared the same readings one second apart.** It tested the window edges and could not test accuracy. The new protocol counts each adapter update once and checks the link directly.

## Control range and sensitivity

These are estimates, scaled from 13 s windows in saved four-arm blocks to the planned 16 s.

| Quantity | Quiet, background at most 0.30 CPU s/s |
|---|---:|
| 95% range between two identical runs | ±6.0 to 6.7 J |
| 95% range for the mean of six blocks | ±3.2 to 3.6 J |
| Chance of detecting 5 J | 64 to 71% |
| Chance of detecting 7 J | 88 to 93% |
| Chance of a false claim | 0.4% |

With five builds per run, B's lower CPU time alone predicts about 5 J. The corrected column above predicts about 11 J, with a wide range of 3 to 19 J. An "unresolved" result is therefore possible even in good conditions.

## What improves resolution

| Change | Effect in saved data |
|---|---|
| Refuse busy runs | paired noise at 13 s falls from 13.7 to 2.8 J |
| Subtract background CPU at a fixed 3.48 J per CPU second | 13.7 to 5.3 J alone, 2.8 to 1.2 J with the limit |
| Five builds per work period | expected difference grows fivefold |
| Same exit time in every arm | recovery periods no longer favor one arm |
| Compare within blocks of three | readings from neighboring runs correlate at 0.38, falling to 0.06 four runs apart |

Faster polling, the second register and extra time offsets add no information. Each block counts as one observation.

**"stock8" should take 2.4 to 2.5 s per build.** This comes from replaying the saved stock order through eight slots. The same replay lands within 2.1% of all four measured policies. Five builds should then end between 12 and 13 s, inside the 14 s limit.

## Is it worth running?

- **For:** the cost is small, and stock8 answers a question the first trial left open: whether the gain comes from fewer jobs or from the priority flag. Its build time and memory are useful even if energy stays unresolved.
- **Against:** the result covers one project on an uncalibrated meter.
- **Quiet matters most.** In the quietest saved set, 7 of 8 overlapping three-run sequences met the limits, which gives about a 98% chance of six good blocks in nine attempts. Across all saved sets it was 26%, which gives about 1%. The quiet figure rests on about 10 minutes of data.

## What failed, and what still needs a physical check

- My first edge rule, a 2 W spread, would have refused half the blocks in the quietest set. A 2 W limit on the before-and-after average still refused 9 of 77 quiet runs, and a one-off check found no drop in noise. The protocol uses 4 W, set before any new data.
- My first link check assumed both registers change in the same poll. In 15 updates the change fell between the two reads, so the check now allows one poll.
- No session or guest exists for this protocol. The pilot must confirm stock8's build time, setup time for five source trees and `/output` use.
- Ten seconds of continuous 12-job work has not been tried in this project. Saved runs with similar CPU time peaked at 57.7 °C, against the 68 °C stop.
- Absolute accuracy needs an external meter.

## Reproduce

[traces.py](traces.py) holds the analysis, [traces.json](traces.json) the numbers and [inputs.json](inputs.json) the hashes of the 133 receipts. [meter.py](meter.py) is shared with [the scorer](score.py). The 29 tests in [test_energy.py](test_energy.py) use synthetic runs only, including lost, frozen and shifted readings. Run from this directory.

```sh
run() { taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IBS "$@"; }
run traces.py | cmp - traces.json
run test_energy.py
```
