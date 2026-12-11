# Speakers at macOS parity, then daily use: runbook for the agent in Omarchy

December 11, 2026. The owner wants the speakers finished: Linux at 100 % as loud as macOS at
100 %, the same tone at every volume, the same volume scale on both systems, and the speakers on at
every boot. This sitting measures and qualifies that, then switches daily use on.

## What is already established (offline)

- **The scale:** speakerguardd's voicing sink (`sgv2.voicing.j716`) takes the desktop's volume as
  macOS's volume scalar. Its `capture.volumes` maps the desktop's cubic slider straight onto the
  voicing's own volume input, uncapped (`max = 1.0`). So Linux 50 % is macOS 50 %, and 100 % is
  100 %. The voicing changes its tone with the volume, as macOS does (the large low-volume bass
  lift, for example). macOS's keys step 1/16 (6.25 %); Omarchy's step 5 %: the same scale in finer
  steps.
- **Omarchy's volume keys and audio panel move the wrong sink as shipped.** `omarchy-audio-output-sink`
  resolves a DSP sink down to the sink it feeds. With speakerguardd, that is the protect stage's
  input (`alsa_output.platform-sound.RawSpeakers`), so the keys would turn the sound down after
  the voicing and leave the voicing at one level. `ilinux-speakers enable` adds
  `/usr/local/bin/omarchy-audio-output-sink`, which stops at the voicing sink and hands every other
  output to Omarchy's own resolver.
- **The tone (EQ):** measured in this sitting.
  - `ilinux-speaker-parity` renders ten cases through speakerguardd's real voicing plugin with
    this Mac's parameters: pink noise at −20 and −12 dBFS, at volumes 0.125, 0.25, 0.5, 0.75 and 1.0.
  - It runs in a separate PipeWire and WirePlumber with no device, so it is silent.
  - On macOS, `compare_parity.py` compares the six lanes with Apple's own chain (`render_apple.py`):
    third-octave bands from 25 Hz to 20 kHz, and peaks. Pass: within ±0.5 dB.
- **Full volume:** the ladder's −6 dBFS minute at 100 % (`ladder --full`), unmuted.
  - On December 11 every step up to −12 dBFS played clean, but the owner muted the −12 step.
  - The community's own J716c run held 100 % for 300 s at −6 dBFS with no amplifier fault
    (speakerguardd's gate, the playback row for AID41).

Tools (all run from `~/ilinux` after `git pull`):

| Tool | Path | sudo |
|---|---|---|
| Staged test | `ilinux-speaker-test` (installed) | no (it asks sudo itself) |
| Parity render | `~/ilinux/tools/usb1-omarchy/speaker/parity/ilinux-speaker-parity render` | no |
| Daily switch | `~/ilinux/tools/usb1-omarchy/speaker/ilinux-speakers enable\|disable\|status` | yes |
| Sitting check (`SC`) | `~/ilinux/tools/usb1-omarchy/ssd/sitting-check/ilinux-sitting-check` | yes |

Run Python tools as `python3 -I -B <path> …`, with `sudo` in front where the table says so.

## The sitting

Start from a fresh boot of v10. On December 11, a second unlock in the same boot after `off` did not
bring the speaker graph back. Close every app that plays sound. Show each command to the owner
before it runs.

| # | Who | What | Expect, or stop |
| --- | --- | --- | --- |
| 1 | Agent | `git -C ~/ilinux pull`; `git -C ~/ilinux log -1 --format=%h` | The commit the macOS agent named |
| 2 | Agent | `ilinux-speaker-test status` | Ten units masked, lease not granted, no amplifier fault |
| 3 | Agent | `ilinux-speaker-test prepare`, then `switchtest`, then `arm` | No sound. The tuning bundle is already collected, so nothing downloads. "ready for the first sound" |
| 4 | Agent | The parity render (no sudo) | Silent, about 3 minutes. "Rendered 10 cases into ~/ilinux-speaker-parity-…". It refuses if a capped profile is applied: none should be |
| 5 | Owner cues | `ilinux-speaker-test quiet`, then `kill` | As on December 11 |
| 6 | Owner cues | `ilinux-speaker-test ladder --full`: −40, −30, −20, −12 and −6 dBFS at 100 %, the last for 60 s | **Unmuted throughout.** Ear protection, or standing back, is fine, as long as a rattle would still be heard. **Ctrl-C at any rattle, buzz, pop or smell.** Pass: "ladder passed at full volume" |
| 7 | Owner cues | `ilinux-speaker-test on`, then the owner's music, at 30 %, 50 %, 75 % and 100 %, about a minute at 100 %. Set each level with `wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.5` and so on, **not the volume keys** (they move the protect stage until step 9) | Loudness, bass and any rattle at each level, in the owner's words, compared with macOS. **Mute and Ctrl-C at any rattle** |
| 8 | Agent | `ilinux-speaker-test off` | Ten units masked again |
| 9 | Owner's go | `ilinux-speakers enable`, then `ilinux-speakers status` | Only if steps 6 and 7 passed. "Speakers enabled for daily use". Status: ten units unmasked; volume keys: the voicing sink |
| 10 | Agent | Copy the results: `sudo cp -r ~/ilinux-speaker-2* ~/ilinux-speaker-parity-* /boot/efi/ilinux-logs/`, then the notes | — |
| 11 | Owner | Restart into iLinux Boot Lab. The agent resumes with `cd ~/ilinux && claude -c` | — |
| 12 | Agent | `ilinux-speakers status`; `wpctl status`; `omarchy-audio-output-sink` | Supervisor active; default sink "MacBook Pro Speakers"; the resolver prints `sgv2.voicing.j716` |
| 13 | Agent | Before any sound, unity after the voicing: `pactl set-sink-mute alsa_output.platform-sound.RawSpeakers 0; pactl set-sink-volume alsa_output.platform-sound.RawSpeakers 100%` (if pactl lists it). Then `wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.3` | The protect stage's input at 100 % (earlier key presses may have lowered it); the speakers at 30 % |
| 14 | Owner | Music, with the volume keys this time | The OSD and `wpctl get-volume @DEFAULT_AUDIO_SINK@` move together. Loud at 100 %, like macOS |
| 15 | Agent, owner talks | `SC mic --seconds 10` | speakerguardd's microphone (`sgv2.mic.j716`) is the default; peaks about −30 to −10 dBFS |
| 16 | Agent | If step 15 passed, remove the add-on's microphone rule (it failed on this Mac): `rm ~/.config/wireplumber/wireplumber.conf.d/60-ilinux-j716-mic.conf ~/.local/share/ilinux/audio/mic-j716.json && systemctl --user restart wireplumber` | Without the rule, a boot where speakerguardd's microphone fails falls back to the raw microphone, instead of a filter that records nothing |
| 17 | Agent | Copy the notes again | — |

Back in macOS the owner runs `stage-from-macos --logs`. The macOS agent then runs
`compare_parity.py` on the copied `ilinux-speaker-parity-…` folder: the tone, case by case and lane
by lane, against Apple's chain.

## Stop rules

- **Any buzz, rattle, pop or smell:** Ctrl-C (or `wpctl set-mute @DEFAULT_AUDIO_SINK@ 1`). Note the
  step, the volume and the place in the music. Do not re-run that stage.
- **A protection event:** a stage that stops, a health flag, an amplifier fault or a temperature
  limit. The staged tool locks the speakers itself. Report it.
- **The owner may stop at any time.**
  - Before step 9, `ilinux-speaker-test off` locks everything.
  - After step 9, `sudo … ilinux-speakers disable` locks everything, this boot and every boot after.

## Undoing daily use

`sudo python3 -I -B ~/ilinux/tools/usb1-omarchy/speaker/ilinux-speakers disable`:
- stops the engine and masks the ten units again (the kit's lock);
- removes the five boot links and the volume-key resolver.

The next boot is locked, as before this sitting.
