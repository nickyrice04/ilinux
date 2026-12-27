# summit/sound: offline audio reliability for the J716c

Status: measured in a private synthetic graph (see Evidence). The per-app tool is tested
offline and in that graph; it is not installed anywhere.

This project checks the installed PipeWire 1.6.11 / WirePlumber 0.5.18 / aurora-audio /
speakerguardd v2 configuration for weak points in sample rates, resampling, channel routing,
software clocks and hotplug, measures them in a private synthetic graph, and provides
`tool/appaudio.py`: per-application audio profiles that change nothing in the audio service.

Nothing here opened, enumerated, played to, recorded from or changed a real audio device,
session, microphone, camera, speaker, application, user file or user configuration. There were
no live D-Bus or PipeWire connections, restarts, system writes, sudo or installs.

## Layout

| Path | What |
|---|---|
| `docs/FINDINGS.md` | Configuration analysis and measured results |
| `docs/MPV.md` | 5.1/7.1 playback in real mpv and eyelinux-play: downmix, channel map, headroom, optional fix |
| `lab/sandbox.sh` | Private namespace: bubblewrap, no devices, no host buses, synthetic passwd |
| `lab/guest.py` | Scenarios run inside it: smoke, rates, channels, xrun, hotplug (6 variants), daw (4 variants), tool, pin-capture; refuses to run outside the sandbox |
| `lab/jackprobe.py` | DAW-like JACK client (ctypes on PipeWire's libjack) |
| `lab/sig.py` | Signal generation, WAV I/O, sine fit, Goertzel, gap detection |
| `lab/run.py` | Host guards: agreed time windows, private lock `lab/.run.lock`, load, SoC temperature (no start at 60 °C or above, abort above 70 °C); writes `evidence/` |
| `lab/summarize.py` | One-screen summary of evidence runs |
| `lab/tally.py` | Cross-run counts and ranges quoted in `docs/FINDINGS.md` |
| `lab/test_lab.py` | Offline unit tests |
| `tool/appaudio.py` | Per-app audio profiles (launchers + manifest, verify, undo) |
| `tool/test_appaudio.py` | Offline tests in a temporary HOME |
| `evidence/` | One directory per lab run: `run.json` (guards) and `result.json` |

## What was found

Numbers and sources are in `docs/FINDINGS.md`. In short:

- **Sample rates.** An idle headphone, USB or HDMI output follows the first app's rate
  (44.1 or 48 kHz) and passes it bit-exact. The speakers stay at 48 kHz and resample cleanly
  (residual about -145 dB). Resampler quality is not the problem.
- **DAWs.** Asking for a latency is not enough. A DAW started while a 44.1 kHz app was playing
  to an idle multi-rate output ran at 44.1 kHz with 128 frames (2.9 ms instead of 5.3 ms).
  Forcing the quantum (`PIPEWIRE_QUANTUM=256/48000`, the `daw` profile) gave 48 kHz and 256
  frames in every run, with a round trip of exactly one period and no xruns at rest.
- **Xruns are under-reported.** PipeWire's libjack did not call a DAW's xrun callback for a
  stall the graph counted, and a 192 ms dropout of an ordinary stream did not move the output's
  error counter. Only the audio content showed it.
- **Downmix can clip.** The default 5.1 to stereo downmix adds centre and rears at -3 dB and
  LFE at -9 dB on top of the fronts: in-phase content at -6 dBFS on all six channels reached
  1.38 times full scale (computed from the measured gains) and clipped about half the samples.
  `channelmix.normalize=true` (the `video` profile) removed the clipping.
- **Hotplug.** Apps without a target follow the highest-priority output and move to the
  speakers when it vanishes, after about 120-270 ms of silence. Pinning with
  `node.dont-fallback` alone is unreliable in WirePlumber 0.5.18: the app was killed in every
  run, mostly while its output still existed. The tool's pin adds `node.linger` and
  `node.dont-move`. With those, the app stayed alive and off the speakers, and it reconnected
  when its output returned, in every run. The pin also reaches the app's recording streams,
  so it is meant for apps that only play.
- **Clocks.** The graph clock followed CLOCK_MONOTONIC within 0.11 ppm, and timesyncd moved
  CLOCK_MONOTONIC by about 8 ppm. aurora's period-interrupt rule exists to work around
  chrony's 8.3 % slew on older Macs; that does not apply while chrony is absent.
- **Speakers.** The speaker path is untouched: the sgv2 voicing sink at a forced 48 kHz, the
  protection stage behind it, and the raw PCMs disabled for WirePlumber. The tool refuses raw
  amplifier, sense, microphone and monitor targets.

## 5.1 and 7.1 movies in mpv

Measured with the real, unmodified mpv 0.41 in the private lab (`docs/MPV.md`):

- **Who downmixes.** mpv and eyelinux-play pass 5.1 and 7.1 to PipeWire unchanged, and
  PipeWire downmixes for stereo outputs.
- **No losses.** No channel is lost, the map is standard (centre and surrounds -3 dB, LFE
  -9 dB), and stereo files stay bit-exact.
- **Clipping on stereo outputs.** Loud correlated passages can exceed full scale on stereo
  outputs: +2.8 dBFS for 5.1 and +4.8 dBFS for 7.1, worst case.
- **Optional fix.** The `video` profile normalizes the downmix: no clipping, all channels kept,
  and works through eyelinux-play unchanged. It costs 8.8 dB (5.1) or 10.8 dB (7.1) of level
  on stereo outputs, so it stays optional. Test without installing:
  `python3 -I -B tool/appaudio.py run --profile video -- mpv movie.mkv`.

## The per-app tool: `tool/appaudio.py`

A profile is a handful of environment variables read at application start by the PipeWire
client libraries (native, ALSA plugin, JACK) and by libpulse. The audio service, its
configuration, devices, default output, volumes, limiters, DSP graphs and speaker protection
stay exactly as they are; quitting the app ends the effect.

| Profile | Sets | For |
|---|---|---|
| `daw` | `PIPEWIRE_QUANTUM=256/48000` | Recording/mixing apps (JACK, ALSA, native). Holds 256 frames and 48 kHz for the whole graph while the app runs, so another app cannot switch the rate under the session. |
| `daw-flexible` | `PIPEWIRE_LATENCY=256/48000` | Asks for 256 frames without forcing anything. |
| `game` | `PIPEWIRE_LATENCY=512/48000`, `PULSE_LATENCY_MSEC=30` | SDL and Wine/Proton (PulseAudio) games: about 10 ms buffers instead of the smallest possible. |
| `video` | `PIPEWIRE_LATENCY=1024/48000`, `PIPEWIRE_PROPS={ channelmix.normalize=true }` | Editors and players: a steady 21 ms quantum, and 5.1/7.1 to stereo downmix that cannot clip. |
| `plain` | nothing | A/B control launcher. |
| `--pin SINK` (not with `daw`, `daw-flexible`) | `PIPEWIRE_NODE`, `PULSE_SINK`, `node.dont-fallback=true node.linger=true node.dont-move=true` | Keep an app on one output (USB interface, headphones). If that output disappears the app goes silent and keeps running instead of moving to the speakers, and it reconnects when the output returns. A mixer cannot move a pinned app; use the app's ordinary launcher for that. Applies to native, ALSA and JACK apps; PulseAudio apps only get the sink as their default. **The pin also holds the app's recording streams, which then get no microphone input** (measured in `pin-capture`), so pin only apps that just play. It is refused with `daw` and `daw-flexible`, and the tool prints a warning with the other profiles. Raw amplifier, microphone and monitor nodes are refused as targets. |

```sh
cd ~/Projects/eyelinux/summit/sound
python3 -I -B tool/appaudio.py profiles
python3 -I -B tool/appaudio.py plan org.kde.kdenlive.desktop --profile video     # dry run, writes nothing
python3 -I -B tool/appaudio.py install org.kde.kdenlive.desktop --profile video --apply
python3 -I -B tool/appaudio.py run --profile game -- some-game                      # one-off, no files
```

`install --apply` writes exactly two new files, refusing to overwrite anything:
`~/.local/share/applications/appaudio-<slug>.desktop` (a second launcher named
"<App> (audio: <profile>)"; the app's own launcher is untouched) and
`~/.local/state/appaudio/<slug>.json` (hashes, profile, and the installed versions of
pipewire, wireplumber, aurora-audio, speakerguardd-v2, alsa-ucm-conf-aurora, bluez and the
kernel).

### Failure signals

- `appaudio.py verify` exits 1 and names the cause: launcher missing or edited, the app's own
  launcher changed by an update, or audio packages changed since install ("requalify").
- A pinned app whose output is absent stays silent and unlinked rather than playing through
  another output, and reconnects when the output returns (measured in `hotplug-dontmove`,
  `hotplug-solo-dontmove` and `tool`). If a pinned app stays silent after its output is back,
  check whether the output's node name changed (for example after a profile change), then
  restart the app or pin the new name.
- A DAW's own xrun counter is not a failure signal under PipeWire: PipeWire's libjack did not
  call the JACK xrun callback for a 30 ms stall the graph counted. Watch the ERR column of
  `pw-top` for the DAW's node instead (it moved for the JACK client; for an ordinary stream
  the output's counter did not, and only the audio content showed the dropout).
- Refusals exit 3 with the reason: unknown app or profile, D-Bus activated launchers, raw
  or input targets, `--pin` with a DAW profile, existing files, symlinked state directories,
  edited launchers on undo.
- `plan`, `install` and `run` with `--pin` print a warning: the app's recording streams get no
  input while it is pinned.

### After an update

Run `python3 -I -B tool/appaudio.py verify`. If it reports "requalify", start the app from the
appaudio launcher, check playback once, then `appaudio.py requalify <name> --apply`. If the
app's own launcher changed, `undo` and `install` again so the new Exec line is used.

### Exact rollback

```sh
python3 -I -B tool/appaudio.py undo <name>            # shows the two files
python3 -I -B tool/appaudio.py undo <name> --apply    # removes them
# by hand: rm ~/.local/share/applications/appaudio-<name>.desktop ~/.local/state/appaudio/<name>.json
```

No other file, setting or service is involved, so there is nothing else to restore.

## Evidence

Each lab run is one directory `evidence/<UTC start>-<scenarios>/`:

- `run.json` holds the guards: window, private lock, load, SoC temperature samples and exit status.
- `result.json` holds the versions, the graph settings, every measurement and check, the
  daemon warnings and the WirePlumber linking lines, with pointers and addresses redacted.

`python3 -I -B lab/summarize.py evidence/<run>` prints one run. `python3 -I -B lab/tally.py`
prints the cross-run counts and ranges that `docs/FINDINGS.md` quotes.

| Start (EST) | Scenarios | Outcome |
|---|---|---|
| 07:13 | first 7 | First pass. It exposed lab bugs: pw-cat's latency syntax and the hotplug wait. Only its clock numbers are quoted. |
| 07:27 | 9 | All pass except `hotplug` (pinned stream destroyed) and `daw-late` (DAW at 44.1 kHz, 128 frames). Both are findings. |
| 07:29, 07:31 | hotplug variants | Pinned-stream behaviour with and without `node.linger`. In the 07:29 run every hotplug variant is labelled `C` (a since-fixed lab bug); its pin properties identify each one. |
| 07:33 | smoke, tool | Profiles and the first pin, checked through the tool itself |
| 07:33 | all 13 | Full replay with the same numbers. `daw-late-quantum` failed only because its check misread -0.0 ppm (since fixed). |
| 07:38 | 6 | The check fix confirmed, plus more pinned-stream samples |
| 07:40 | dont-move x2 | The pin relinks once `node.dont-move` is added |
| 07:41 | smoke, tool x2, dont-move | The final pin validated through the tool |
| 07:42 | all 15 | Full replay with the final pin |
| 09:07 | smoke, pin-capture x2, tool | Final code: a pinned app's recorder gets no microphone input (2 of 2), the plain recorder does, and the pin still relinks |
| 09:25 | mpv | Real mpv and eyelinux-play options, 18 playbacks of 2.0, 5.1 and 7.1 to stereo and 7.1 sinks (`docs/MPV.md`) |

Expected failures are findings, not lab errors:

- `hotplug` and `hotplug-solo`: `node.dont-fallback` alone, and the stream is destroyed.
- `hotplug-linger` and `hotplug-solo-linger`: the stream does not return without `node.dont-move`.
- `daw-late`: a latency request alone leaves the DAW at 44.1 kHz with 128 frames.

Every other scenario passes.

## Reproduce

Needs only installed packages: bubblewrap, pipewire, wireplumber, pw-cat, pw-cli, pw-link,
pw-top, dbus-run-session, python3, and PipeWire's libjack. No root, network or installs.

```sh
cd ~/Projects/eyelinux/summit/sound
python3 -I -B lab/test_lab.py && python3 -I -B tool/test_appaudio.py   # offline, seconds
python3 -I -B lab/run.py --check                                         # guard decision only
nice -n 19 python3 -I -B lab/run.py smoke rates channels xrun daw daw-quantum daw-late \
    daw-late-quantum hotplug hotplug-linger hotplug-dontmove hotplug-solo hotplug-solo-linger \
    hotplug-solo-dontmove tool pin-capture                               # about 3 minutes
python3 -I -B lab/summarize.py evidence/<new run>
python3 -I -B lab/tally.py
```

`lab/run.py` starts only inside the time windows in its `WINDOWS` list (the slots agreed for
this work, America/New_York); edit that list to run at another time. It refuses to start at
60 °C SoC die or above. It stops the sandbox above 70 °C, shortly before the window ends, or
if the temperature cannot be read.

## Limits and follow-ups

- **Bluetooth was not exercised.** The private graph has no BlueZ and no system bus. Headset
  profile switching and codec behaviour need a session with the user's own devices.
- **Real-hardware timing was not measured.** That covers period interrupts versus timer
  scheduling on the headphone jack, USB device clocks, HDMI, and the `uclamp.max = 128` cap
  on PipeWire's threads at small DAW quanta. All of these need real devices and realtime
  scheduling. Next step: run a DSP-heavy session with the `daw` profile and watch the DAW's
  ERR in `pw-top`.
- **Output priorities in the hotplug scenarios are simulated.** The values are headphones 1100
  and speakers 1000 as configured, and 1200 for the USB DAC. A real USB device's priority
  comes from ACP and may rank below the headphones.
- **PulseAudio-only apps** get `--pin` as their default sink only, and they still fall back.
- **`--pin` cannot spare recording streams.** The environment variables apply to every stream
  of the app. Pinning playback only would need a per-app client configuration with
  `stream.rules`, which was not built or tested.
- **The keyboard buzz** (uncertain AC source) was not investigated, and nothing here
  addresses it.
- **If chrony ever replaces timesyncd**, revisit the J716's timer-scheduled outputs. aurora's
  period-interrupt rule covers only the M1-M3 and J616 speakers. chrony's `maxslewrate`
  bounds the slew.
- **Speaker safety, limiters, DSP, volume and headphone policy are unchanged by design.**
