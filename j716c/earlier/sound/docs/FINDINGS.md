# Audio findings for the J716c (offline)

Tags: **[pkg]** installed package database, **[cfg]** system configuration files read
without starting anything, **[sim]** measured in the private synthetic PipeWire graph
(`lab/`), **[lab]** earlier lab evidence in this repository. No live audio device, session,
D-Bus or PipeWire connection was used. No microphone, camera, speaker, user media or user
configuration was opened, enumerated or changed.

## Installed stack [pkg]

| Package | Version |
|---|---|
| pipewire, libpipewire, pipewire-pulse, pipewire-jack, pipewire-alsa | 1:1.6.11-2.3 |
| wireplumber, libwireplumber | 0.5.18-1 |
| aurora-audio (WirePlumber rules, mic DSP, jack switching) | 4.1.aurora2-24 |
| speakerguardd-v2 (speaker protection and voicing, default stack) | 1.0.0alpha.2-20 |
| aurora-speaker-upgrade | 0.1-0.36 |
| alsa-ucm-conf-aurora | 10.aurora2-10 |
| bluez | 5.87-2 |
| lsp-plugins-lv2, bankstown, triforce-lv2 | 1.2.37-1.1, 1.1.0-1, 0.3.2-1 |
| rtkit | 0.14-1 |

Time synchronisation is `systemd-timesyncd` (enabled); chrony is not installed.

## What the system configuration does [cfg]

1. **Sample rates.** `/usr/share/pipewire/pipewire.conf.d/99-asahi.conf` (same file for
   pipewire-pulse) sets `default.clock.allowed-rates = [ 44100 48000 88200 96000 176400 192000 ]`
   with `default.clock.rate = 48000`, for every device. An idle multi-rate output (headphone
   jack, USB DAC, HDMI/DisplayPort receiver) therefore switches the graph to the first
   stream's rate. The speakers are different: speakerguardd v2 generates its voicing sink
   `sgv2.voicing.<board>` with `audio.rate` and `node.force-rate` equal to the tuning's rate
   (48 kHz), so the speaker graph never follows a 44.1 kHz client (the generator's comment:
   otherwise the amplifiers could never start).
2. **Resampling and channel mixing.** Client and pipewire-pulse defaults are untouched:
   `resample.quality = 4`, `channelmix.normalize = false`, `channelmix.mix-lfe = true`,
   `channelmix.upmix = true` (psd), `lfe-cutoff = 150`, `fc-cutoff = 12000`,
   `rear-delay = 12 ms`.
3. **Quantum.** PipeWire defaults: 1024 frames at 48 kHz, min 32, max 2048;
   pipewire-pulse `pulse.min.quantum = 256/48000`. `99-asahi.conf` also loads
   `libpipewire-module-rt` with `nice.level = -11` and `uclamp.max = 128` ("keep PipeWire on
   e-cores"): the audio threads are capped to about 1/8 of a core's capacity, which matters
   for DAW quanta of 256 frames and below with DSP chains (not measurable offline).
4. **Software clocks.** `99-aurora-speaker-irq.conf` switches the MCA/AOP speaker PCMs of
   M1-M3 and the J616 to period interrupts (`api.alsa.disable-tsched`), because a
   timer-scheduled sink paces itself on CLOCK_MONOTONIC and chrony's default 8.3 %/s slew
   produced repeated xruns. The J716 is not in that list; its speaker PCMs are owned by
   speakerguardd v2, which sets its own scheduling, and the kit's
   `/etc/wireplumber/wireplumber.conf.d/59-ilinux-speakers-locked.conf` keeps WirePlumber off the
   raw speaker and sense PCMs. The headphone jack (`hw:AppleJ716,0`), USB and HDMI outputs
   stay timer-scheduled. This machine runs systemd-timesyncd, whose kernel PLL slews
   CLOCK_MONOTONIC by at most 500 ppm, not chrony's 8.3 %.
5. **Hotplug and headphones policy.** aurora-audio gives the jack's Headphones node
   `priority.session = 1100` (above the voicing sink's 1000) and `asahi.jack.switch-on-plug`,
   which writes it as the configured default when something is plugged in; on unplug nothing
   is written and the jack node stays (its unplugged route stays selected,
   `asahi.routes.select-unplugged`), so sound does not jump to the speakers by itself. USB,
   Bluetooth and HDMI outputs follow WirePlumber's stock policy: a stream without a target
   follows the default; a stream whose target disappears falls back to the default unless it
   sets `node.dont-fallback`.
6. **Bluetooth.** WirePlumber stock settings: `bluetooth.autoswitch-to-headset-profile = true`
   (a headset drops to the headset profile while something records from it),
   `bluetooth.profile-preference = quality`. Not exercised offline (no Bluetooth stack in the
   private graph).
7. **Speaker safety, DSP and volume** are outside this project's reach on purpose: the raw
   speaker PCMs are disabled for WirePlumber, the voicing sink carries the volume inside its
   DSP chain (`capture.volumes`), and the protection stage sits behind it. Nothing here
   changes, bypasses or targets them.

## Measured in the private synthetic graph [sim]

Private PipeWire 1.6.11 + WirePlumber 0.5.18 with the installed system configuration
(`/usr/share` and `/etc` drop-ins read-only), inside bubblewrap with new user, PID, network,
IPC and UTS namespaces, empty `/sys`, no `/dev/snd`, no host buses, a private
`dbus-run-session`, niced 19, idle I/O, no realtime. Outputs are null sinks; "recordings" are
their monitors. Signals are synthetic tones and impulses. Runs are listed in the README.

1. **Signal path.** 2 s of stereo through a null sink and its monitor: exactly 96 000 frames,
   level 0.000 dB, residual -156.7 dB (the 32-bit floor), channel leakage below -100 dB, no
   gaps.
2. **Sample rates.** With the installed `allowed-rates`, an idle multi-rate sink switched the
   graph to 44 100 Hz for a 44.1 kHz stream and passed it bit-exact (-156.7 dB). A sink held at
   48 kHz with `node.force-rate` (as the sgv2 voicing sink is) stayed at 48 000 Hz and resampled
   with residual -146 dB at quality 4 and -145 dB at quality 10 for 997 Hz and 15 kHz, level
   flat to 0.00 dB: resampler quality is not a practical problem; which rate the graph runs at
   is.
3. **Channel routing.** 5.1 to stereo: front 0 dB to its side, centre -3.01 dB to both,
   LFE -9.03 dB to both, rears -3.01 dB to their side, no cross-feed between fronts. Without
   normalization, in-phase content at -6 dBFS on all six channels clipped 23 326 of the 48 000
   samples in one second of the 32-bit integer recording (the mix reaches 1.38 times full
   scale, computed from the gains above); with `channelmix.normalize=true` the peak was 0.50
   and nothing clipped. Mono to stereo: 0 dB on both sides. Stereo into a 5.1 sink:
   front left/right only; centre, LFE and rears stayed silent (no upmix).
4. **Xruns.** A native client stalled for 200 ms at a 256-frame quantum left a 192 ms gap of
   digital silence in the output (detected from content), but the sink's error counter
   (`pw-top` ERR) stayed 0, and the client's could not be read after the stall (it was not in
   `pw-top`'s listing): an ordinary stream's underrun does not show up as a graph error.
   A JACK client that stalled for 30 ms in its process callback showed ERR 9 on its node
   afterwards (read after the stall, with a 44.1 kHz stream also playing), but PipeWire's
   libjack never called the client's xrun callback (0 in every run): a DAW's own xrun counter
   stays at zero.
5. **DAW latency (JACK through PipeWire's libjack).** `PIPEWIRE_LATENCY=256/48000` gave a
   256-frame buffer; the round trip out, through a sink and back from its monitor, was exactly
   256 frames for every impulse (130/130); no xruns in 8 s. Started while another app was
   already playing 44.1 kHz on the idle multi-rate output, the JACK client came up at
   44 100 Hz with a 128-frame buffer: 2.9 ms instead of the 5.3 ms it asked for. With
   `PIPEWIRE_QUANTUM=256/48000` it came up at 48 000 Hz and 256 frames, and the 44.1 kHz app
   was resampled instead. A 44.1 kHz app started after the DAW never changed the DAW's rate in
   either mode.
6. **Software clock.** Graph frames against CLOCK_MONOTONIC: within 0.11 ppm, cycle start
   times within 0.5 us of a straight line over 4-8 s (15 DAW runs). CLOCK_MONOTONIC against
   CLOCK_MONOTONIC_RAW: +8.1 to +8.7 ppm (timesyncd's correction while running), far from the
   500 ppm limit and from chrony's 8.3 %. Process callbacks started 59-236 us (median) after
   the cycle start, at most 1.7 ms, in a 5.3 ms period (niced, no realtime, other jobs
   running).
7. **Hotplug (WirePlumber policy as installed).** Priorities are those configured for the jack
   (1100) and the voicing sink (1000), and 1200 for the simulated USB DAC (a real one gets its
   priority from ACP). A stream with no target followed the highest-priority output: headphones (1100) to the 48 kHz speakers-like sink (1000) when the
   headphones vanished (heard there after 116-213 ms, 50 ms analysis windows, 28 runs), to a
   new USB DAC (1200) when it appeared, back to the speakers when it vanished and back to the
   DAC when it returned. A stream that named the DAC as its target but without
   `node.dont-fallback` moved to the speakers when the DAC vanished (127-269 ms, 16 runs) and
   returned when it came back.
8. **Pinned streams.** With `node.dont-fallback=true` alone, WirePlumber destroyed the stream
   (the client got "defined target not found" and exited) in all 10 runs, in 8 of them while
   the target sink still existed, before or within milliseconds of linking it; its log shows the
   defined-target lookup failing for the pinned stream while the same sink was being picked
   for another stream. With `node.linger=true` added the stream was never destroyed and never
   reached the speakers, but stayed unlinked and silent after the sink returned (10 of 10). In
   WirePlumber 0.5.18 `node.dont-move` is read in exactly one place, `find-defined-target.lua`,
   where it skips the `target.object`/`target.node` lookup in the default metadata. With
   `node.dont-fallback=true node.linger=true node.dont-move=true` the stream linked, went
   silent when the sink vanished, never reached the speakers and relinked by itself when the
   sink came back, in 8 of 8 runs, and in 3 of 3 runs through `appaudio.py run --pin`. As that
   metadata lookup is the only code `node.dont-move` changes, a default-metadata target for
   the stream's node id (its writer was not identified) had been overriding the stream's own
   target. This is what `appaudio.py --pin` sets; the cost is that a mixer cannot move a
   pinned app. Counts per variant: `python3 -I -B lab/tally.py`.
9. **A pin reaches recording streams too [cfg, sim].** `PIPEWIRE_NODE` and `PIPEWIRE_PROPS` apply
   to every stream a process opens. For a recording stream whose `target.object` names a sink,
   `find-defined-target.lua` matches only nodes of the direction that `getTargetDirection`
   returns ("output", unless `stream.capture.sink` is set). A sink is never matched, so with
   `node.dont-fallback` and `node.linger` the recording stream waits instead of using the
   default microphone, and it never records the sink's monitor. Measured (`pin-capture`, 2 of
   2 runs): with a simulated microphone as the default source carrying a 440 Hz tone, a plain
   `pw-cat --record` linked to it and recorded the tone (in 37 analysis windows of 50 ms, peak
   0.20). The same
   recorder started through `appaudio.py run --pin sim.usb` stayed running, linked to nothing,
   recorded digital silence (0 windows, peak 0.0), and WirePlumber logged "waiting for defined target as
   dont-fallback is set". Neither recorder touched a sink monitor. The tool therefore refuses
   `--pin` with the DAW profiles and warns with the others.

## Gaps and what to do, by use

| Use | What was found | What to do | Basis |
|---|---|---|---|
| Ordinary apps | No gap: native rate passed bit-exact on idle multi-rate outputs, clean resampling into the speakers' fixed 48 kHz, exact mono and stereo routing | Nothing | sim |
| DAWs | A latency request alone left the DAW at another app's 44.1 kHz with 128 frames. The DAW's own xrun counter stays at 0 under PipeWire's libjack. | `appaudio.py` `daw` profile (forces 256 frames at 48 kHz). Watch the DAW's ERR in `pw-top`. Choose the interface inside the DAW (no `--pin`). | sim, tool validated |
| Gaming | No measured gap. Native streams default to 1024 frames; PulseAudio games get the latency they request, down to pipewire-pulse's 256-frame minimum. | Optional `game` profile (512 frames at 48 kHz, `PULSE_LATENCY_MSEC=30`): more headroom against crackles under load, about 10 ms | Quantum validated in sim; real games not run |
| Video editing and movies | The default 5.1/7.1 to stereo downmix can exceed full scale and clips where nothing downstream limits it. Real mpv 0.41 (and eyelinux-play) leaves the downmix to PipeWire: +2.8 dBFS (5.1) and +4.8 dBFS (7.1) worst case, no channel lost, stereo bit-exact (`docs/MPV.md`). | Optional `video` profile (`channelmix.normalize=true`, 1024 frames): no clipping, all channels kept, 8.8 or 10.8 dB quieter on stereo outputs | sim, tool and mpv validated |
| USB and headphone switching | Unpinned streams fall back to the speakers after about 120-270 ms of silence. `node.dont-fallback` alone kills the app; with `node.linger` added the app never comes back. | `--pin SINK` (dont-fallback, linger and dont-move) for apps that only play | sim, tool validated |
| Bluetooth | Headset-profile autoswitch while recording; quality profile preferred. Not exercised (no BlueZ offline). | Follow-up with the user's own devices | cfg only |
| Software clocks | No gap: graph clock within 0.11 ppm of CLOCK_MONOTONIC; timesyncd moves it by about 8 ppm | Keep timesyncd. With chrony, bound `maxslewrate`. | sim, cfg |
| Small quanta under `uclamp.max = 128` | Not measurable offline (no realtime, no devices) | Follow-up: a DSP-heavy session with the `daw` profile, watching ERR | cfg only |
| Speaker safety, limiters, DSP, volume, headphone policy | Unchanged; the tool refuses raw amplifier, sense, microphone and monitor targets | Nothing | cfg, tests |
