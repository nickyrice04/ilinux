# J716c speaker voicing: test plan for the next sitting

December 6, 2026. This plan goes with [`j716c-speaker-voicing-study.md`](j716c-speaker-voicing-study.md).
It is input for whoever plans the sitting: the steps, what to record and when to stop. It is not a
sitting document. Every audible step waits for the owner's cue. Nothing in it bypasses
speakerguardd, the protection lease or the cutout path. On macOS nothing changes without the owner:
the owner sets the volume and presses play, and our tools only read.

## What it answers

1. **A/B:** does Omarchy sound like macOS at the same loudness, with the same excerpt, once the
   loudness limit sits in front of the voicing (stage A)?
2. **Peaks:** where do that excerpt's peaks fall against the per-lane ceilings? Exactly, offline
   through Apple's chain, and on the Mac through the live voicing plugin in an isolated graph.
3. **Parity:** does the live voicing plugin render this Mac's tuning like Apple's chain? This is the
   only claim in the study still resting on the community's attestation.

## Before the sitting (offline, on macOS, silent)

1. **Choose the excerpt with the owner.**
   - Use the December 5 clip's bass-heavy passage if possible, 30–45 s, as a local file. Playing
     the same file on both systems avoids the browser's loudness normalization.
   - Getting the file is the owner's step. If it needs a download, ask first, with the file name,
     source and size.
   - Convert it to 48 kHz stereo with macOS's own `afconvert`, so neither system resamples.
2. **Render it through Apple's chain** with the study's harness (`build/speaker-voicing-study/`) at
   the A/B points below. Count samples above the stage A ceilings in each lane. Expect none.
   - If some lanes go over, lower the A/B points for this excerpt rather than raising a ceiling.
   - Keep the renders private; the excerpt is the owner's audio.
3. **Make the profile.** Run `make_voicing_profile.py --stage A` on the vendor's live generated
   file.
   - How it gets into the boot (a boot-local override like December 5's capped generator, or
     replacing the file and restarting the graph session) is the sitting planner's choice.
   - The protect stage must come out byte-identical; the tool checks this, and refuses otherwise.

## A/B points

macOS sets volume in sixteen steps, or 64 with Option-Shift. At stage A the Linux slider reaches the
chain as `0.35 × x`. So the matched Linux slider is `x = s_mac / 0.35`, set as a cubic slider value
with `wpctl set-volume <sink> x`, as the staged tool does.

| Point | macOS volume | dB (both systems) | Linux slider at stage A |
|---|---|---|---|
| 1 | 4/16 = 25 % | −31.75 | 71.4 % |
| 2 | 5/16 = 31.25 % | −28.00 | 89.3 % |
| 3 | 22/64 = 34.375 % | −26.27 | 98.2 % |

Later stages add points once their ladder steps pass:

| Stage | macOS volumes | Linux sliders |
|---|---|---|
| B (`s_cap` 0.45) | 6/16 = 37.5 % and 7/16 = 43.75 % | 83.3 % and 97.2 % |
| C (`s_cap` 0.575) | 8/16 = 50 % and 9/16 = 56.25 % | 87.0 % and 97.8 % |

## Part 1: macOS reference (before booting Omarchy)

1. **The owner sets up the reference:**
   - built-in speakers as output, nothing else playing, Spatialize Stereo off;
   - one fixed listening position, for example the lid at about 110° and the head centred about
     50 cm from the keyboard. Use the same position in Part 3.
2. **Record the state, read-only:**
   - the volume scalar and dB, with the study's `halcontrols` query or
     `osascript -e 'output volume of (get volume settings)'`;
   - the output device and its rate.
3. **Play each point.** The owner sets the volume with the keys, then plays
   `afplay excerpt.wav` (unity gain).
4. **Notes per point:** loudness, the amount of bass, any buzz or rattle (where in the excerpt), and
   overall impression.
5. **Optional, with the owner's OK:** a recording of each point with the built-in microphone, for a
   later relative comparison of band levels.

## Part 2: Omarchy, silent

Boot as on December 5. Over temporary SSH:

1. **Vendor state first.**
   - `ilinux-speaker-test status`: all ten units masked, lease ungranted, no amplifier fault.
   - Save the vendor's generated file.
2. **Apply stage A.** Then, with the sink muted:
   - The sink's properties carry `ilinux.voicing.profile = "stage A; …"`.
   - At sliders 1.00, 0.50 and 0.20, `pw-dump` shows `voicing:volume` at 0.35 times the slider.
   - The six ceilings read `ilc0`–`ilc3` = ±0.4121 and `ilc4`, `ilc5` = ±0.1462.
   - `pw-dump` keeps a snapshot of `voicing:volume` (speakerguardd's README notes this). The filter
     graph's info log shows every write, as job 106 used it.
   - The protect stage's text equals the saved vendor file's, outside the voicing module.
3. **Isolated parity render.** This is the method of December 5's −24 dBFS check. Run a separate
   PipeWire instance with no hardware devices, holding only the vendor's uncapped voicing module and
   a six-channel null sink. The real plugin loads this Mac's published parameters.
   - Play the excerpt at chain scalars 0.25, 0.3125 and 0.34375, and record the six lanes.
   - Copy the recordings to the Mac's private study folder.
   - **Pass:** each lane's third-octave band levels are within ±0.5 dB of Apple's chain, peaks are
     within ±0.5 dB, and no sample is above a stage A ceiling.
   - **On a miss**, keep the profile off and report the lane and band. The difference is then in
     the chain, not the profile.

## Part 3: Omarchy, listening (each step on the owner's cue)

1. **Arm.** Use the staged tool's usual sequence (prepare, switch test, arm), with the independent
   watcher as on December 5: lease, health mask, amplifier faults, die and coil temperatures.
2. **Play each A/B point.** Use the same excerpt with `pw-play excerpt.wav` into the default sink
   (the voicing sink), at the Linux slider from the table. The owner listens from the same position
   and notes the same four things as on macOS.
3. **Peaks.** For the lane peaks at each point, use the Part 2 isolated render of the same file at
   the same scalar: same plugin, same parameters, deterministic. A live tap would add a link to the
   protected graph, which the supervisor may refuse, so take none.
4. **Optional probe.** If Omarchy still sounds bassier than macOS at a matched point, rebuild the
   profile with `--bass-trim-db -3` and repeat that one point. Record it as a probe only.
5. **Stop rules:**
   - **Any buzz or rattle:** mute (`wpctl set-mute <sink> 1`) and note the point and the place in the
     excerpt.
   - **Any protection event:** stop the supervisor. The cutout path withdraws the lease, as tested
     on December 5.
   - **The owner may stop at any time.**

## Part 4: only if the owner wants it louder

The ceilings rise only with the ladder, and the ladder qualifies macOS's 100 % voicing, so it runs
on the vendor's uncapped sink:

1. Profile off.
2. Run `ilinux-speaker-test ladder`. Its −12 dBFS step qualifies stage B.
3. Profile on at stage B, then the stage B points from the table.
4. `ladder --full` qualifies stage C in the same way.
5. A cap above stage C, up to macOS's own chain with no ceiling, is an owner decision on everyday
   use, not a test step.

## What to record

For each point:

| Field | macOS | Omarchy |
|---|---|---|
| System and build | 26.6.2 (25G83) | kernel, v9.1 tree, speakerguardd version |
| Volume | scalar and dB (read-only query) | slider, `voicing:volume` control, dB from the law |
| Voicing | AID41, speaker module 0 strip, Spatialize Stereo off | profile tag (stage, `s_cap`, ceilings, trim) and the vendor file's digest |
| Excerpt | file digest, player, unity gain | the same file digest, `pw-play`, unity gain |
| Peaks | offline render per lane | isolated render per lane |
| Protection | — | lease, health mask, amplifier faults, die and coil temperatures (watcher) |
| Listening | loudness, bass, buzz or rattle, overall | the same |

## Pass criteria

- **Parity:** the isolated render matches Apple's chain within ±0.5 dB per lane band and peak.
- **Peaks:** the isolated render and the offline render agree within 0.5 dB. No lane reaches its
  ceiling at any A/B point.
- **Listening:** no buzz or rattle at the stage A points. The tone is judged the same as macOS, or
  the differences are written down per point.
- **Protection:** the lease is granted only while playing, health is zero, there are no amplifier
  faults, and coil temperatures stay within the ladder's recorded range.
