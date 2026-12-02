# USB1 Omarchy kit v6: Wi-Fi fix plus a matched performance baseline, December 2, 2026

Offline work only. Kit v6 is kit v5 (the
[Wi-Fi fix](26b131-usb1-omarchy-wifi-fix.md)) plus one tool, `ilinux-baseline`, and the
programs it runs. The base root, Stage 2, kernel, device tree and command line are
unchanged. No Recovery visit, policy, firmware or partition change is involved.

## Why

The first desktop boot showed the CPUs and GPU working, but not how well. One boot should
answer both open questions: does Wi-Fi connect now, and how does this system perform next
to macOS on the same Mac? Each boot costs the owner and the M1 a full cycle, so the session
should leave numbers behind, not only photos.

## Matched test set

`benchmarks/native-parity-set.txt` lists the tests once. Both sides read that file and run
the same commands in the same order: `benchmarks/macos/run_native_parity.sh` under macOS,
and `ilinux-baseline` in the J716c session.

- **CPU:** `cpubench`, built with the same flags on both sides (`-O3 -mcpu=apple-m4
  -pthread`, static on Linux). It covers the clock estimate, FMA, integer, sort, SGEMM and
  SME, on 1, 6, 12 and 18 threads, plus thread ping-pong and system-call cost. Neither side
  pins threads, so each scheduler places them as it would for any program.
- **Memory:** `membench` STREAM on 1, 6 and 18 threads, and the random-access latency sweep
  up to 2 GiB.
- **GPU:** `glbench`, the same OpenGL 4.1 code (CGL on macOS, EGL on Linux): shader ALU,
  fill, draw calls, upload and readback. macOS's OpenGL runs on top of Metal, so the Metal
  numbers are kept beside it as a macOS-only reference.
- **Power:** total system power once a second, during a minute idle and a minute each of
  1- and 18-thread FMA. macOS reports it from the battery controller's telemetry
  (`SystemLoad`), Linux from the SMC key `PSTR`. Screen brightness is a confound, so keep
  it the same.

## The macOS reference, measured today

Run with `benchmarks/macos/run_native_parity.sh` on this Mac. Settings: macOS 26.6.2
(Macintosh HD), High Power mode, on AC with the battery charging, Apple clang 21. Other apps
stayed open, with a load average near 2.7 at the start. Raw results and the reference used in
the session are in
[`benchmarks/results/macos-2026-12-02-native-parity/`](../../benchmarks/results/macos-2026-12-02-native-parity/).

| Metric | macOS |
| --- | ---: |
| Clock estimate, 1 thread | 4.37 GHz |
| FMA, 1 / 6 / 12 / 18 threads | 122.7 / 688 / 1,187 / 1,685 GFLOP/s |
| Integer mix, 1 / 18 threads | 20.5 / 268 Gop/s |
| SGEMM, 1 / 18 threads | 59.2 / 693 GFLOP/s |
| SME FP32, 1 thread | 2,131 GFLOP/s |
| System call / pipe ping-pong | 83 ns / 4.36 µs |
| STREAM triad, 1 / 6 / 18 threads | 123 / 345 / 351 GB/s |
| Random access latency, 2 GiB | 112 ns |
| OpenGL ALU / fill / draws | 12.65 TFLOPS / 206 Gpix/s / 2.55 M/s |
| OpenGL upload / readback | 49.8 / 11.5 GB/s |
| Metal FP32 / FP16 FMA (reference only) | 14.85 / 17.67 TFLOP/s |
| System power: idle / 1-thread FMA / 18-thread FMA | 13.8 / 23.4 / 77.6 W |

The idle figure includes the open apps and the screen, so it is a working-desktop idle, not
the lowest the Mac can reach. macOS's power reading refreshes only about every 26 seconds.
Each power phase therefore lasts 60 s, and the mean of its last 25 s is reported.

## In the session

`ilinux-baseline` takes about ten minutes. Close other programs first.

1. It records the environment: clusters, frequency ceilings, sensors, battery, idle driver.
2. **As booted** (ceiling near 2 GHz): the single-thread clock and single- and 18-thread FMA,
   then a minute idle and a minute of 18-thread FMA for power.
3. **Full range** (`ilinux-cpu full`, only if a temperature sensor answers): the whole matched
   set, then the three power phases: a minute idle and a minute each of 1- and 18-thread FMA.
4. It restores the safe ceiling at the end, even after an error. It stops at 100 °C on any
   sensor.
5. It writes `~/ilinux-baseline-<time>/summary.txt` with each result beside the macOS value
   and a percentage, and keeps every raw result next to it.

The macOS values come from `macos-reference.json`, made from this Mac's run today.

## Offline results

- **Benchmark programs:** [job 102](../../virtualization/jobs/102-native-bench-build/run.sh)
  built `cpubench` and `membench` as static aarch64 Linux programs in the project VM, with
  the macOS flags (clang 23.1.1 there, Apple clang 21 on macOS). Short runs in the VM
  printed their results. Digests are pinned in `build_kit.py`.
- **Kit v6:** the add-on archive grows from 30 to 37 entries:
  - the tool;
  - its directory;
  - the two programs;
  - `glbench.c`, compiled in the session against the root's EGL and OpenGL;
  - the test list;
  - the comparison script;
  - the macOS reference values.

  Everything in the boot path stays as in v5.
- **VM:** the exact v6 root booted to its default target, and the Wi-Fi module still loads.
  `ilinux-baseline` ran end to end as the desktop user. The VM has no frequency driver or SMC,
  so the tool refused the full-range phase, recorded the as-booted results and restored the
  ceiling setting at the end. `glbench` built against the root's libraries. It could not get
  an OpenGL 4.1 context in the VM, which has no GPU, so whether it draws on the Mac's GPU is
  first known at the next boot. A failure there is recorded in the summary, not fatal.
- **Tests:** 32 image-tool tests and 21 sender tests pass. The new ones check:
  - the program pins;
  - that both sides read the same test list and the same power phases;
  - the comparison arithmetic;
  - the power averaging over the end of each phase.

## M1 handoff

Kit v6 replaces kit v5. If v5 was already delivered, it is superseded unused. Keep the base root
`omarchy-base.cpio.zst` (7ae349d3…4ba0) where it is. Add two private files to
`build/usb1-omarchy-m1/` (delivered as the folder `usb1-omarchy-m1-v6`, with a `SHA256SUMS`):

| File | Bytes | SHA-256 |
| --- | --- | --- |
| `omarchy-kit-v6.bin` | 54,099,717 | `1a80d27fccae258fa4098558dbb9024cffab5074961a25f275fadb5ae5554573` |
| `omarchy-kit-v6-framebuffer.bin` | 54,099,683 | `9392f675822a8de3bd7b9250718e69094bc5ad268ba7c5e5ebd70f339d5975c5` |

The supervisor's profiles now name these files. Run the sender tests and both offline
preflights as before. The sender, its rendered digest and the timing rules are unchanged.
The v5 review points in the [Wi-Fi fix](26b131-usb1-omarchy-wifi-fix.md#m1-handoff) still
apply. New: the add-on's baseline files and [job 102](../../virtualization/jobs/102-native-bench-build/run.sh).
The session itself now takes about 10 minutes longer. A physical run needs the owner's
go-ahead and a fresh cue.

## What to do in the session

1. Join Wi-Fi. Run `ilinux-hw-report`; if Wi-Fi is not OK, run `ilinux-wifi-report retry`.
2. Close other windows and run `ilinux-baseline`. Leave the Mac alone for about ten minutes.
3. Photograph the summary. With Wi-Fi up, the whole result folder can also be copied off.
4. Shut down normally.
