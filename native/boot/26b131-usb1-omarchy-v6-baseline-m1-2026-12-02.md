# Omarchy v6: first bounded native measurements, December 2, 2026

**Measured:** temporary key-only SSH enabled collection. Capped CPU, memory,
hardware OpenGL and local network tests completed. The full-frequency baseline stopped at its
reported temperature limit; it is incomplete and was not repeated.

The owner explicitly expanded the successful Wi-Fi trial to SSH and baseline
measurements before returning. These are native Linux results on J716c, kernel
`7.3.0-j716c-bringup-unified`, 18 CPUs, AC connected/battery charging. CPU ceilings
were **1992/1980/1992 MHz** for every completed throughput measurement below.
The same machine's macOS reference used High Power and unrestricted frequencies.
The percentages describe these operating conditions, not maximum Linux parity.

| Measurement | Linux, capped | macOS reference | Linux / macOS |
| --- | ---: | ---: | ---: |
| CPU FMA, 1 thread | 54.533 GFLOP/s | 122.654 GFLOP/s | 44.5% |
| CPU FMA, 18 threads | 766.405 GFLOP/s | 1685.27 GFLOP/s | 45.5% |
| Memory STREAM copy, 18 threads, median | 286.86 GB/s | 372.18 GB/s | 77.1% |
| Memory STREAM triad, 18 threads, median | 267.48 GB/s | 350.51 GB/s | 76.3% |
| OpenGL shader ALU | 2.063 TFLOP/s | 12.650 TFLOP/s | 16.3% |
| OpenGL blend fill | 46.22 Gpix/s | 206.10 Gpix/s | 22.4% |
| OpenGL draw calls | 0.08929 M/s | 2.546 M/s | 3.5% |
| Texture upload | 8.906 GB/s | 49.81 GB/s | 17.9% |
| GPU readback | 0.8405 GB/s | 11.51 GB/s | 7.3% |

STREAM copy counts combined read/write traffic, not an independent read speed and
write speed. Best copy/triad results were 311.09/288.03 GB/s; the table compares
medians on both systems. Arrays were 1024 MiB each, ten repetitions with the warmup
discarded. The 2 GiB latency sweep reached its 90-second bound after the 512 MiB
sample; the requested largest sample is incomplete and is not compared with the
macOS 2 GiB result.

OpenGL identifies **Apple M5 Max (G17C B1)**, OpenGL 4.6, Mesa
`26.3.0-devel (git-10161a78e6)`. The original benchmark uses a surfaceless context
and a 2592×1458 target. This verifies hardware-renderer execution for this test;
GPU clock limits and the cause of the performance gap are unknown. No devfreq
clock readout was exposed by the collected interface. CPU submission limits and
driver maturity are hypotheses, not diagnoses. macOS OpenGL and Linux Mesa have
different implementations; the separate Metal reference is not substituted here.

## Thermal guard and fan observations

The capped portion completed. Soon after the full-range phase began, the **SoC
die TCMb input reported 101.278°C**, triggering the automatic stop at 206.83 s of
the baseline. Only the full-range 4.195 GHz clock estimate completed. No full-range
FMA, memory or GPU throughput result is claimed.

Safe restoration exited 0, and actual CPU ceilings were independently rechecked
at 1992/1980/1992 MHz. A subsequent reading was 50.993°C. Remaining memory/GPU
tests stayed capped, used a stricter 80°C guard and peaked at **61.106°C reported**.
The GPU test completed in a separate 15.76-second probe after the latency bound;
it had not run before and was not a repeated GPU measurement.

Both fan inputs reported **0 RPM throughout the collected samples**. The owner
says the case did not feel hot. Temperature calibration and fan-readout accuracy
are not independently verified; these observations do not establish physical
overheating or fan malfunction. Matching hwmon and thermal-zone die values may
share one underlying source. No fan override, forced sensor bypass or full-range
retry was performed. Investigate sensor decoding, fan feedback, idle behavior and
DVFS before another full-range test.

The capped SMC power phases report **9.84 W idle / 19.81 W during 18-thread FMA**,
using the mean of the final 25 seconds of each 60-second phase. Browser closure
and a reported Omarchy animation occurred during the initial phase; exact UI
timing is unverified, so idle-power comparison is provisional. The macOS reference
was 13.75/77.64 W with a different CPU ceiling and open applications. No efficiency
parity conclusion follows.

## Network and N1

Two 32 MiB HTTP transfers in each direction, entirely in RAM over the local
M1/access-point path, measured:

- M5 receive: **107.74 / 112.63 Mbps**.
- M5 transmit: **179.81 / 173.56 Mbps**.
- Radio: 5220 MHz (5 GHz), signal −33 to −34 dBm.

This is a single-TCP-stream LAN measurement, not ISP speed, isolated M5 radio
capacity or a maximum N1 result. M1, the access point and CPU/protocol overhead can
limit it. No network identifier, address or raw journal is published.

**N1 internal utilization is unknown.** The collected survey output contained no
usable airtime counters; no per-chip busy percentage was obtained. Network byte
counters, a working SSH connection and Wi-Fi proximity temperature do not measure
internal N1 utilization.

## Reproduction and next work

The preinstalled v6 baseline ran once. After its sensor stop, only missing memory
and GPU measurements were run with the original test arguments at the safe cap.
Extra sampling read temperature, fan and power inputs without controlling fans.
Transient services imposed runtime limits and safe-cap cleanup. No package was
installed, no internal SSD was exposed and no boot-policy change was made.

Sanitized raw rows, environment and source hashes are in
[`benchmarks/results/linux-2026-12-02-omarchy-v6-capped/`](../../benchmarks/results/linux-2026-12-02-omarchy-v6-capped/).
The adjacent JSON records bounds, partial results and limitations.

M5 next: preserve working networking and the safe CPU cap; investigate thermal/fan
telemetry and the full-range transition; then analyze GPU submission/clock/driver
limits and network throughput. Do not infer maximum performance from this capped
run. The owner confirms return to the usual Macintosh HD desktop and Macintosh
HD selected as the default in Startup Disk. Temporary test endpoints are closed
and generated local session keys are deleted. The session is closed; no further
benchmark, SSH rearm or independent post-return policy query was performed.
