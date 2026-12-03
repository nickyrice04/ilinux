# macOS SMC power rails, December 2, 2026

**Measured on macOS.** This is what each SMC power key reads on this MacBook Pro (Mac17,6, M5 Max)
in ordinary desktop use. `ilinux-power-check` compares a Linux session against it (kit v9 and
later). The keys were read with [`smcread -L P`](../../src/smcread.c) once a second for 30 s,
and the SMC was only read.

Conditions: macOS 26.6.2 (25G83), on AC with the battery charged, display at 50% brightness. The
desktop was in use with applications open (load average about 1.9), so this is not an idle
machine. The idle phase of the [thermal reference](../macos-2026-12-02-thermal/README.md) drew
8.7 W of total system power.

## Why this exists

Kit v8's Linux session drew about 30 W of total system power at idle, against 6.8 W in kit v7
and 8.7 W on macOS, and about 22 W more than macOS in every phase of the thermal qualification.
The community device tree reads only three power keys. Kit v9 reads all 79 below, so a Linux
session can see which rails carry the difference.

## The largest readings

| Key | Mean | Range | Meaning |
| --- | ---: | ---: | --- |
| `PDTR` | 9.63 W | 8.02–11.33 W | AC input power (community label) |
| `PSTR` | 9.59 W | 8.02–11.33 W | Total system power (community label) |
| `PPSM` | 2.66 W | 1.56–3.73 W | not known |
| `PHPC` | 2.52 W | 1.44–3.58 W | "Heatpipe Power" (community label) |
| `PDBR` | 2.24 W | 2.24–2.25 W | not known; steady whatever the load, as a display backlight at fixed brightness would be (unverified) |
| `PZC0` | 1.93 W | 0.65–2.92 W | not known |
| `PHPS` | 1.93 W | 0.64–2.91 W | not known |
| `PZC1` | 1.90 W | 0.74–2.61 W | not known |
| `PTHS` | 1.79 W | 1.60–2.60 W | not known |
| `PSVR` | 1.56 W | 0.31–2.61 W | not known |

All 79 keys, with the mean, minimum and maximum of the 30 readings, are in
[`reference.json`](reference.json). The raw readings are in [`samples.jsonl`](samples.jsonl).
`PMVR` read 0 here; the community's J716s tree labels it "3.8 V Rail Power".

## Limitations

- One 30-second window during normal use. Brightness, load and charging all change these values.
- Apple does not document these keys. Some rails clearly overlap: the listed readings add up to
  more than `PSTR`. Only the community's labels are given as meanings.
- 15 keys read 0 at this load. They may carry power under other loads, or under Linux.
- Two more keys are left out because they are limits, not readings: `PHPB` read 200 and `PZT0`
  read 343 at rest.
