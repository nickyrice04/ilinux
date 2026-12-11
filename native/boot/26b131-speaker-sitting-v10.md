# Speaker sitting under v10: runbook for the agent in Omarchy

December 11, 2026. This sitting unlocks the J716c's speakers on the system on the internal SSD,
which runs v10, as the default. Then it listens through the capped voicing profile (stage A). It
also installs and tries the desktop add-ons (Displays menu, microphones).

The agent in Omarchy runs the commands. The owner gives each cue, listens, and plugs and unplugs.
Nothing here needs the M1.

Background:
- [`research/j716c-speaker-voicing-test-plan.md`](../../research/j716c-speaker-voicing-test-plan.md):
  the A/B method;
- [`research/j716c-speaker-voicing-study.md`](../../research/j716c-speaker-voicing-study.md): why
  stage A;
- `tools/usb1-omarchy/speaker/voicing/README.md`: the profile;
- the kit v9 notes, step 10: the staged test as it ran on the USB kit on December 5.

## Before booting (macOS, optional)

The A/B comparison with macOS needs one excerpt played on both systems. Skip this part if the
owner just wants to listen to their own music in Omarchy.
- **The excerpt:** 30–45 s of bass-heavy music, as a local file the owner chooses. Convert it with
  `afconvert -f WAVE -d LEI16@48000 -c 2 in.m4a excerpt.wav`, and copy it to the EFI partition or a
  USB stick. The owner gets the file; if that means a download, it is the owner's call.
- **Part 1 of the test plan:**
  - built-in speakers, Spatialize Stereo off, one listening position;
  - play `afplay excerpt.wav` at 4/16 (25 %), 5/16 (31.25 %) and 22/64 (34.375 %; Option-Shift
    steps);
  - note the loudness, the bass and any buzz or rattle at each.

## What changed since the speakers last played (December 5, USB kit)

The installed system runs v10: kernel 7.3.0-1-58 and Aura b20. Checked offline:
- **Kernel interfaces:** the speaker gate in `snd-soc-macaudio` (the "Speaker Protection" lease, the
  unlock interface) is the same as in -51, plus a fix that restores volumes after sleep.
  `snd-soc-tas2764` keeps its "Amp Fault Status" controls, its hwmon temperatures and its SN012776
  match. `phram` is still a module.
- **Aura b20** still publishes `/chosen/asahi,speaker-id` and the `adt` phram node that `prepare`'s
  collector reads.
- **speakerguardd's packages** are unchanged (`speakerguardd-v2` 1.0.0alpha.2-20, at or above what
  kernel -58 asks for). Its gate gives the J716c its own voicing stage.
- **The speakers are still locked on the SSD install:** all ten units masked, lease not granted.
  The staged test never ran there.

New: `ilinux-speaker-voicing` applies stage A for one boot. As on December 5, it bind-mounts
(read-only) a wrapped copy of speakerguardd's generator over the original. It is the vendor's own
`gen.py` plus a wrapper that passes the speaker graph through `make_voicing_profile.py`. So
speakerguardd itself generates the capped graph, every time it regenerates. It checks the result
in a scratch folder before it touches the live graph. A graph it cannot cap fails the generator,
which fails closed: no graph, speakers locked. Tests: 9 offline; VM job 112, 14 of 14 on the real
generator.

## The sitting

Each command is shown to the owner before it runs. `SC` is
`sudo python3 -I -B ~/ilinux/tools/usb1-omarchy/ssd/sitting-check/ilinux-sitting-check`. `SV` is
`sudo python3 -I -B ~/ilinux/tools/usb1-omarchy/speaker/voicing/ilinux-speaker-voicing`.

| # | Who | What | Expect, or stop |
| --- | --- | --- | --- |
| 1 | Agent | `git -C ~/ilinux pull`, then `git -C ~/ilinux log -1 --format=%h` | The commit the macOS agent named |
| 2 | Agent | The add-ons line, `tools/usb1-omarchy/desktop/install-command.txt` (no sudo) | "Installed. …"; sound pauses a moment |
| 3 | Owner | With the TV plugged in: Super + Space, Setup > Displays. Try Extend to the left, Extend above, Mirror, then Automatic | Each applies at once; the current one has a check mark. Note anything odd |
| 4 | Agent, owner talks | `SC mic --seconds 10` | Before: −59 dBFS peaks on the raw source. Now the default source is "MacBook Pro Microphone", about −32 dBFS peaks (+26.8 dB at its default volume, as VM job 111 measured), more if the owner talks closer |
| 5 | Agent | `SC baseline` | No FAIL: v10's tree, USB by role switches, HDMI and SD expected |
| 6 | Agent | `ilinux-speaker-test status` | Ten units masked, lease not granted, no amplifier fault. Otherwise stop |
| 7 | Agent asks the owner | "`prepare` downloads about 26 MB of Apple's speaker tuning (this model's restore image, `updates.cdn-apple.com`). OK?" | Only on the owner's yes |
| 8 | Agent | `ilinux-speaker-test prepare` | No sound. "tuning compiled and the engine's quick checks passed; the speakers are still locked". If it cannot tell the speaker ID: stop, the owner reads it on macOS later (`ioreg -l \| grep speakerID`) |
| 9 | Agent | Close every app that plays sound, then `ilinux-speaker-test switchtest` | No sound; audio restarts once. "wiring test passed …" |
| 10 | Agent | `ilinux-speaker-test arm` | No sound; supervisor on, speakers muted |
| 11 | Agent, owner talks | `wpctl status` (Sources), then `SC mic --seconds 10` | `prepare` may have built speakerguardd's own microphone graph, which runs Apple's processing on this Mac's tuning and replaces the add-on's. Note which source is the default and its level |
| 12 | Owner cues | `ilinux-speaker-test quiet`, then `ilinux-speaker-test kill` | Hardly audible; the kill stops the sound at once |
| 13 | Owner cues | `ilinux-speaker-test ladder` (−40, −30, −20, −12 dBFS at 100 %) | Each a clean hiss from both sides, louder than the one before. **Ctrl-C at any rattle, buzz, pop or smell, or if a side is silent.** The −20 step qualifies stage A; the owner may stop after it |
| 14 | Agent | `SV apply A`, then `SV status` | "Stage A is on for this boot"; the live sink `sgv2.voicing.j716` carries `stage A; s_cap 0.35 …` |
| 15 | Agent | Silent check, sink muted: `wpctl set-mute @DEFAULT_AUDIO_SINK@ 1`. In `/run/speakerguardd-graph/pipewire/sgv2-j716.conf`: `max = 0.350000` in `capture.volumes`, four clamps at ±0.412097519 (woofers, −7.7 dBFS) and two at ±0.146217717 (tweeters, −16.7 dBFS). Then at sliders 1.00, 0.50 and 0.20 (`wpctl set-volume`), `pw-dump` the sink | `voicing:volume` reads 0.35 x the slider. `pw-dump` can hold a stale snapshot of it (speakerguardd's README notes this): if it never moves, record that rather than retrying |
| 16 | Owner cues | `ilinux-speaker-test on` (30 %, watched); the owner plays their music and moves the volume | The slider's 100 % is macOS's 35 %. Note loudness, bass, any buzz or rattle. **Mute and Ctrl-C at any rattle.** Ctrl-C locks the speakers again |
| 17 | Owner, optional | With the excerpt: while `on` runs, `pw-play excerpt.wav` at Linux sliders 71.4 %, 89.3 % and 98.2 % (the macOS points above) | Same notes as on macOS, same position |
| 18 | Agent | `ilinux-speaker-test off`, then `SV revert` | All ten units masked, lease not granted. The vendor generator is back. A restart would also undo the bind |
| 19 | Agent, owner talks | `wpctl status`, then `SC mic --seconds 10` | A microphone is still the default source |
| 20 | Agent | Copy the results, then the notes: `sudo cp -r ~/ilinux-speaker-* /boot/efi/ilinux-logs/` | The owner runs `stage-from-macos --logs` in macOS afterwards |

## Stop rules

- **Any buzz, rattle, pop or smell:** Ctrl-C (or `wpctl set-mute @DEFAULT_AUDIO_SINK@ 1`). Note the
  step, the slider and the place in the music.
- **Any protection event:** a stage that stops, a health flag, an amplifier fault or a temperature
  limit. The staged tool locks the speakers itself; do not re-run that stage. Report it.
- **The owner may stop at any time.** `ilinux-speaker-test off` locks everything.
- **The ladder runs on speakerguardd's own voicing**, not stage A. If stage A is on and the ladder
  has to run again, `SV revert` first.

## What to record (the agent's notes)

- Each step's output line, and the owner's own words about the sound.
- Step 11: which microphone source was the default, and both levels.
- Step 16: the slider positions used, and the loudness and bass compared with macOS.
- `SV status` before and after step 18.
- Nothing private: the speaker results carry no serial number, and the notes stay free of IDs.

## After the sitting

- Daily use needs a decision after this sitting:
  - the speakers unlocked at every boot;
  - stage A, or B after the ladder's −12 dBFS step, applied at boot by a unit rather than by hand.
- If the owner wants it louder: Part 4 of the test plan (stage B after the ladder's −12 dBFS step,
  stage C after `ladder --full`).
