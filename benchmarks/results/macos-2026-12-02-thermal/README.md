# macOS thermal reference, December 2, 2026

**Measured on macOS.** This shows how hot the SoC hotspot gets on this MacBook Pro (Mac17,6, M5 Max),
when the fans start, and what power the system draws under the loads the Linux thermal
qualification uses. Collected with
[`benchmarks/macos/run_thermal_reference.sh`](../../macos/run_thermal_reference.sh). The SMC was only
read, by [`smcread`](../../src/smcread.c), once a second. The run used macOS 26.6.2 (25G83) in High
Power mode, on AC with the battery charging at 97%. Other applications stayed open (load average
2.3 at the start).

| Phase | Hotspot max | Hotspot, last minute | Fans max | Fans start | System power, last 25 s |
| --- | ---: | ---: | ---: | ---: | ---: |
| idle-120s | 41.9 °C | 40.6 °C | 0 RPM | — | 8.74 W |
| fma-1t-180s | 56.2 °C | 55.2 °C | 0 RPM | — | 18.33 W |
| cool-120s | 66.8 °C | 48.9 °C | 0 RPM | — | 8.70 W |
| fma-18t-300s | 108.1 °C | 102.0 °C | 5657 RPM | 16 s | 75.81 W |
| cool-180s | 102.2 °C | 44.4 °C | 4378 RPM | at once | 8.83 W |

The hotspot is SMC key `TCMb`, the same value Linux shows as hwmon "SoC die TCMb". Fans are
`F0Ac`/`F1Ac` and power is `PSTR`, total system power. The JSON beside this file is what
`ilinux-thermal-qual` compares against on the Mac.

Throughput held for the whole load: **1704.6 GFLOP/s** for 18-thread FMA (the 60-second parity
reference was 1685.3), and **125.9 GFLOP/s** for one thread. powermon put CPU energy at
64.4 W and 7.2 W on average during those loads.

## What macOS does under sustained all-core load

- The hotspot rises from 46 to 80 °C in about 2 s, then roughly 1 °C a second.
- The fan target (`F0Tg`) goes to 1350 RPM at 10 s, at about 91 °C. The fans turn at 16 s, at
  about 97 °C, and the target then climbs about 47 RPM a second.
- The hotspot stays near **108 °C for about 40 s** (38–71 s) while the fans speed up. System
  power stays at about 75 W, so this run shows no clock reduction.
- With the fans at 4400–4950 RPM (100–130 s) the hotspot falls to 99.5 °C. It then holds about
  **102 °C with the fans near 4000 RPM** until the load ends.
- After the load, the hotspot is at 51 °C within 20 s, and the fans stop after about two minutes.

The power-management processor's configuration (read from the I/O registry) gives a fast
die-loop hotspot target of 110 °C for each CPU cluster and a sensor alarm at 125 °C. The 108 °C
peak sits just below that target.

## Limitations

- One run. Ambient temperature was not measured.
- The cool-120s phase is disturbed: a static analysis job ran on the same Mac during it. Its
  66.8 °C peak and its power are not an idle reference. The other phases had only the open
  applications.
- "300 s" is the nominal length. cpubench sizes its work on one fast core, and the 18-thread run
  took 401 s because the threads on the slower clusters needed longer. The Linux qualification
  uses the same binary and arguments.
- `TCMb` is the SMC's computed hotspot, not the processor's raw sensors. Apple does not document
  what it combines.
- The log also records `PDTR`, `TH0x`, `TB0T`, `TCHP` and `TW0P`. Their meanings are not verified
  here, and nothing above relies on them.
