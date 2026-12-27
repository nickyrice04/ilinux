# 5.1 and 7.1 playback in mpv on the J716c (offline)

Question: does real multichannel playback clip or lose channels with the current, unmodified
player, who downmixes (mpv or PipeWire), how does eyelinux-play behave, and is there a safe
optional fix?

## Method [sim]

- **Player.** Real `/usr/bin/mpv` 0.41.0 (package mpv 1:0.41.0-6), unmodified, run inside the
  private lab (`lab/sandbox.sh`). The sandbox has no devices, no host buses and a temporary
  HOME, so no user mpv configuration exists there. The system `/etc/mpv` is bound read-only:
  `hwdec=auto-safe` and the mpris plugin, on a private D-Bus.
- **Two invocations.**
  - Regular `mpv FILE`.
  - The eyelinux-play software route for `.mkv`: the `BASE` options parsed from
    `summit/media/playback/options.py`, then `--demuxer=lavf --demuxer-lavf-format=matroska`.
    The environment is filtered the way `player.py`'s `environment()` does it, which keeps
    every `PIPEWIRE_*` variable.
  - eyelinux-play itself was not run (its ownership checks need the real root-owned files) and
    its source was not changed.
- **Files.** Disposable files, generated in the sandbox's tmpfs: 16-bit 48 kHz WAV with an
  explicit WAVE_FORMAT_EXTENSIBLE speaker mask, and the same audio as FLAC in Matroska made by
  the system ffmpeg.
  - `st`: stereo, 997 Hz left and 1499 Hz right at -6 dBFS.
  - `s51` (FFmpeg "5.1", FL FR FC LFE SL SR) and `s71` ("7.1", FL FR FC LFE BL BR SL SR), each
    in three segments:
    - A: a distinct tone per channel at -12 dBFS, for the channel map and lost channels.
    - B: the same in-phase 440 Hz on every channel at -6 dBFS, for worst-case headroom.
    - C: front left and right only at -6 dBFS, for the level of ordinary content.
- **Outputs.** A stereo null sink (`sim.phones`, the default output) and then a 7.1 null sink
  (`sim.hdmi`, which becomes the default, like a receiver being plugged in). Recordings of
  their monitors are float, so samples above full scale are counted instead of clipped.
- **Optional fixes compared.**
  - The `video` profile of `tool/appaudio.py` (`PIPEWIRE_PROPS={ channelmix.normalize=true }`,
    `PIPEWIRE_LATENCY=1024/48000`), applied to the eyelinux-play invocation.
  - mpv's `--audio-normalize-downmix=yes`, alone and with `--audio-channels=stereo`.

Run: `nice -n 19 python3 -I -B lab/run.py mpv`; the evidence is in `evidence/*-mpv/result.json`.

## Results

Run `evidence/20261221T142500Z-mpv` (09:25:00-09:26:19 EST, nice 19, private lab lock, SoC die
44.4-52.5 °C, no GPU): 18 playbacks, all exit 0. Print it with
`python3 -I -B lab/tally.py evidence/20261221T142500Z-mpv`.

**Who downmixes.** Neither regular mpv nor the eyelinux-play options downmix in mpv. mpv opened
PipeWire with the file's own layout (`AO: [pipewire] 48000Hz 5.1(side) 6ch s16`, and
`7.1 8ch s16`), and PipeWire's stream channel mixer did the downmix. eyelinux-play's options
(`--no-config`, no audio options) gave results identical to regular mpv in every number.
mpv's `--audio-normalize-downmix=yes` alone therefore changes nothing.

**Unmodified player to a stereo output** (headphones, USB, or the speakers' 2-channel voicing
input):

| | Stereo file | 5.1 | 7.1 |
|---|---|---|---|
| Channels lost | none | none | none |
| Map, dB to left/right | identity | FL 0/-, FR -/0, FC -3.01/-3.01, LFE -9.03/-9.03, SL -3.01/-, SR -/-3.01 | as 5.1, plus BL -3.01/-, BR -/-3.01 |
| Front-only content | bit-exact (largest sample difference 0) | 0.00 dB | 0.00 dB |
| All channels in phase at -6 dBFS | - | peak 1.384 (+2.8 dBFS), 48.5 % of samples above full scale | peak 1.737 (+4.8 dBFS), 60.8 % above full scale |

The mix stays in float inside PipeWire. It clips where it is converted to integer without a
limiter in between: the headphone jack, USB DACs, HDMI stereo. The speakers' protection stage
sits behind the voicing sink and was not part of this test. The in-phase case is a worst case;
real mixes reach it only in loud, correlated passages.

**Fixes compared on the same stereo output:**

| | Peak, all channels in phase | Front-only level | LFE | Stereo file | Applies to eyelinux-play unchanged |
|---|---|---|---|---|---|
| PipeWire normalization: `appaudio.py` `video` profile (`channelmix.normalize=true`) | 0.50, nothing above full scale | -8.84 dB (5.1), -10.82 dB (7.1) | kept (-9.03 dB re fronts) | bit-exact | yes, the environment passes through |
| mpv `--audio-normalize-downmix=yes` | 1.384 / 1.737 (no effect) | 0.00 dB | kept | - | no (needs an mpv option) |
| mpv `--audio-channels=stereo --audio-normalize-downmix=yes` | 0.50 | -7.66 dB (5.1), -9.89 dB (7.1) | **dropped** (below -114 dB) | bit-exact | no, and forces stereo on surround outputs |

**7.1 output (HDMI receiver):** mpv sent 5.1 and 7.1 unchanged, and every input channel
arrived on its own output at 0.00 dB with nothing above full scale, with and without the
`video` profile. Normalization costs nothing there because there is no downmix. A 5.1(side)
file used FL FR FC LFE SL SR and left RL/RR silent (no upmix).

## Answer and optional fix

- **No channel is lost and stereo stays bit-exact** with the current player, regular or through
  eyelinux-play.
- **Multichannel playback on stereo outputs can clip.** PipeWire's default downmix adds the
  centre and surrounds at -3 dB and the LFE at -9 dB without normalization. Correlated loud
  passages can reach +2.8 dBFS (5.1) or +4.8 dBFS (7.1).
- **The safe optional fix is PipeWire-side normalization for the player process only.** It
  keeps all channels including the LFE, leaves stereo files and surround outputs untouched,
  needs no change to mpv, eyelinux-play or the audio service, and ends when the player quits.

No-install tests (nothing written):

```sh
cd ~/Projects/eyelinux/summit/sound
python3 -I -B tool/appaudio.py run --profile video -- mpv movie.mkv
python3 -I -B tool/appaudio.py run --profile video -- ~/.local/bin/eyelinux-play -- movie.mkv
```

Optional per-user launcher for regular mpv, and its exact removal:

```sh
python3 -I -B tool/appaudio.py plan mpv.desktop --profile video           # dry run
python3 -I -B tool/appaudio.py install mpv.desktop --profile video --apply
python3 -I -B tool/appaudio.py undo mpv-video --apply
```

The launcher is a second menu entry, "mpv Media Player (audio: video)", with
`Exec=env PIPEWIRE_LATENCY=1024/48000 "PIPEWIRE_PROPS={ channelmix.normalize=true }" mpv
--player-operation-mode=pseudo-gui -- %U`. It has no MIME types, so file associations and the
regular mpv entry stay as they are. `PIPEWIRE_LATENCY=1024/48000` equals the graph's default
quantum.

## Reasons to withhold installation

- **Level cost.** On stereo outputs every multichannel film becomes 8.8 dB (5.1) or 10.8 dB
  (7.1) quieter, dialogue included, because normalization is a fixed attenuation and not a
  limiter. Stereo files are unaffected.
- **Clipping risk depends on content.** It was measured with a worst-case synthetic signal,
  not real films. On the internal speakers a protection stage already follows the voicing sink.
- **Coverage is partial.** The launcher covers only mpv started from that entry. Double-clicked
  files, eyelinux-play and its Nautilus scripts keep the default unless started through
  `appaudio.py run`. A launcher for eyelinux-play would need its own entry, which was not
  created because its source must not change.

Recommendation: try the no-install command on a film that crackles on headphones or a USB DAC,
and install the launcher only if it helps. Do not make it the default.
