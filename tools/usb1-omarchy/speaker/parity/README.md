# Speaker parity: speakerguardd's voicing against Apple's chain

Does Linux voice this Mac's speakers as macOS does, at every volume? The same signals go through both
chains, and the six speaker lanes are compared band by band.

| File | Where it runs | What |
|---|---|---|
| `parity_signals.py` | both | The cases: pink noise at −20 and −12 dBFS RMS (independent channels, the staged test's generator), at volumes 0.125, 0.25, 0.5, 0.75 and 1.0. Python's own seeded generator, so both sides make bit-identical signals |
| `render_apple.py` | macOS | Each case through Apple's own speaker chain: the voicing study's offline host loading macOS's AudioDSP units with this Mac's strip (AID41, speaker module 0), at the volume scalar and macOS's law. Private output: `build/speaker-parity/apple/` |
| `ilinux-speaker-parity render` | the Mac, in Linux | Each case through speakerguardd's real voicing plugin with this Mac's parameters, after `ilinux-speaker-test prepare`. It runs in a PipeWire and a WirePlumber of its own, with no device monitor and their own runtime, configuration, state and D-Bus. So it is silent, and the desktop's volumes are untouched. The volume is set with `wpctl`, as the desktop sets it |
| `compare_parity.py` | macOS (numpy) | Per case and lane: alignment, third-octave bands from 25 Hz to 20 kHz (those within 40 dB of the lane's strongest), peak and RMS, Linux minus Apple. Pass: ±0.5 dB |

```bash
python3 -I -B tools/usb1-omarchy/speaker/parity/render_apple.py
../apple-silicon-linux-research/tools/venv/bin/python3 -I -B tools/usb1-omarchy/speaker/parity/compare_parity.py build/m5-efi-logs-<stamp>/ilinux-speaker-parity-<date>
```

What it does not cover: the acoustic path, from the amplifiers to the room. The digital chains
match or they don't; the sitting's listening steps judge the rest.

Tests:
- `test_parity.py`:
  - the signals, with the standard library;
  - Apple's renders against themselves, delayed and padded: under 0.01 dB;
  - a lane raised 1 dB: caught in exactly that case, at 1.0 dB.
- VM job 113 (`virtualization/jobs/113-j716c-speaker-parity/`): the render in the kit root with a
  stand-in module (a different gain per lane, the volume on the left lanes). The lane order, the
  cubic volume and all ten cases come out exact to 0.000 dB.

The sitting: `native/boot/26b131-speaker-parity-sitting.md`.
