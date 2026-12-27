# Recorded inference checks

## Historical Stage 6 hardware baseline on kernel 58

On December 21 at 14:07 EST, the coordinator ran the paired S2 qualification followed by the packed calculation with Stage 6 release `q4-jdfuw822`. The two Vulkan cases, S0 and S7 all passed. The d14 GPU produced the same result as software, with 111 correct dot products and 148 of 148 comparison groups. I verified the receipt against the paired pointer and its on-disk verdict.

* Packed receipt SHA-256 is `8c27274d25c696ddf336ae63f3c1f37522ebba9158a415a908836b5753988f1c`.
* The complete guarded check took 3.73 seconds. It includes admission, compilation, monitoring and the post-dispatch observation period. This number cannot measure shader throughput or model latency.
* The maximum of 27 samples was 51.712 °C on the die, 28.2 °C at the battery and 16.15 W total system power. Zero new kernel lines were observed. No models ran.

### Release transition rehearsal

I applied a proposed inventory change to a disposable copy of the suite for `q4-koph3q5n`, manifest `de5f68e3db01180b7252f390ba2b756bb99a5ceacc5c756fcc7c937c34b5b493`. The candidate contains 53 extensions with 20 native modules. The addition is `eye_readthread.so`. All 48 tests passed, the original desktop receipt failed the new provenance check, and all four candidate 79 paths still refused entry. The rehearsed stack fingerprint is `929e2f9eccf4356b078f7f05900fab3c193857376761c6048752c92fdb370807`.

The installed desktop validation enumerates modules from the release manifest and the public CLI retains its JSONL structure. Activation checks, the live desktop receipt and the paired hardware measurements must be repeated for the new inventory. The Stage 6 result remains historical. This rehearsal changed no active launcher, installed receipt, approved guard or model state.

## Offline checks before the Stage 6 hardware run

The original signed 79 boot measured device presence. The following qualification work took place after returning to 58. No inference client, model, render device, GPU job, boot writer, service or watchdog was used in these offline checks.

| Check | Observation |
|---|---|
| Passive preflight under the Python audit hook | 204 ms total, exit 0, six prohibited-action controls detected. The running adaptive CPU policy produced the expected stock-clock hold before handoff. |
| Archived bundle inspection | Both arm64 modules carried the reviewed live build IDs, vermagic and GPU accounting format strings. The packaged J716c board tree and planned J716s handoff preserved the expected root and G17C compatible properties. |
| Unit and negative tests | 48 passing tests at 14:02 EST. This includes synthetic 58 and 79 receipts, a newer S2 attempt, altered layers and outputs, a cross-driver substitution, time limits, thermal and AC stops, an interrupted trial and a recorded attempt that cannot be reused. |
| CPU Vulkan fixture | 148 of 148 comparison groups passed inside the software-only sandbox. All five corrupt controls failed exactly where expected. |
| S2 handoff | The checked compiler output, graphics identities and graphics test binary matched. With no paired S2 run yet present, the passive packed check returned exit 2 without attempting a hardware launch. |

### Pinned reference for the standalone math test

| Item | SHA-256 |
|---|---|
| Compiled shader | `2621ee36aaade23e8edae6c7ead61bf124fd6f6febe12e433e504b4d3c263f08` |
| Rebuilt executable | `8391037587d4e239c31f7fb998bcd82b4f155a67a43e4fba58b67d07a7cdd326` |
| Test code and preflight inventory | `7d1ba7adc4bed9a7971344d8f84c9ba129cd5261987dfd5da1aa8620f8b84a01` |
| ML stack at that time | `cee18483445248795be9923d28d6164763f8ca8ef7e0e5e80d7d85012f8849d3` |
| Private d14 driver | `fb086459bd6b2ecfcab964b8c416de3559f15dfb0fbba07a3b0bf7da56a204b7` |

| Software control | Valid groups | Rejected groups | Output fingerprint |
|---|---:|---:|---|
| Correct dispatch | 148 | 0 | `c3ac503c9cd67c2a` |
| Flipped result | 147 | 1 | `5bd99e4aba54f8e4` |
| Skipped dispatch | 111 | 37 | `0eb139fc48094975` |
| Wrong expert | 111 | 37 | `801ed57e2d214c46` |
| 128-value groups read as 64 | 111 | 37 | `8ea70071ad9ff22b` |
| High nibbles read as low nibbles | 111 | 37 | `2c32d4c3fa592e34` |

### Why test private Vulkan separately

The ABI comparison identifies no breaking change for this d14 build in the checked interfaces. It records appended command fields and the reuse of a VM creation padding field. The existing 58 software already exercises those interfaces. I also checked the private Mesa commit `53d0ae50e04548032bc649f8d0fae3baca530808` in the local graphics source mirror. The designated initializer in `src/asahi/lib/agx_device.c` zeroes the unused field. The newer timestamp bits are read in `src/asahi/vulkan/hk_frame_anatomy.c` during optional frame telemetry. The normal MLX and GGUF environments omit the telemetry flags and the packed runner rejects overrides.

The ABI reading supports a bounded test. It cannot establish runtime feature support, GPU counters under a model load, memory pressure behavior or prompt throughput. Actual 58 and 79 packed receipts, when generated, live in the private shape evidence directory. Use [the operator procedure](shape/README.md) to distinguish an archived receipt from a current-boot pass.
