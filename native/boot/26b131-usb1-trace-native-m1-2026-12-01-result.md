# USB1 secondary-entry trace — M1 native result

December 1, 2026. **Both trace samples passed their controls and showed zero secondary-core progress marks or acknowledgements. Linux completed with one Performance core and zero Super cores.** The owner confirms return to the usual Macintosh HD desktop and its saved default. This attempt is consumed; no repeat was instructed. [Machine-readable result](26b131-usb1-trace-native-m1-2026-12-01-result.json) · [Reviewed test and interpretation](26b131-usb1-secondary-entry.md)

M1 pulled `06fc9e7`, verified the exact private image, ran nine supervisor methods and four panel methods, and passed offline preflight without USB contact. The panel suite compiled and ran the original C report fixture. M5's VM writer, ELF and transfer simulations were reviewed as producer evidence, not rerun on M1. The 14,313,802-byte Linux suffix is byte-identical to both preceding packages.

| Component | Bytes | SHA-256 |
| --- | ---: | --- |
| Complete trace transfer file | 18,377,034 | `95027ca54f7bd914bfdd8209f55b4906aa1a75a38ba75cffbba75f7ea2c8fdd0` |
| Trace Stage2 | 4,063,232 | `7b9693f3b97d65cf22190ebe9c75e25426dd47debf794b31b43826523b33b389` |
| Shared Linux suffix | 14,313,802 | `d86a5dda033bf17ccac535c405b56a4e158b64ee576a81f9edf0ceb5c04cdc9a` |

After the owner confirmed the camera, cable, timer and unplugged storage, M1 cued one Lab selection. The owner reported USB controller ready. One sender ran: board/staging guards passed at 1.050 seconds, full 18,377,038-byte submitted-image readback passed at 4.081 seconds, vector call began at 4.159 seconds and its acknowledgement returned at 4.160 seconds. The child exited zero. No subsequent target query or resend occurred. These sender-relative timings are separate from the outer-window error below.

The private 87.230-second, 1920×1080 recording was sampled at 34 distinct times; contact sheets and selected full-resolution frames were reviewed. Audio was not analyzed. At 15 seconds both complete T3 pairs are clearly readable, with corroborating frames at 11 and 16 seconds. Each pair was independently passed through the committed stdin-only decoder.

| Field | End sample | Late sample |
| --- | --- | --- |
| valid / list / self / control / unknown | `1 / 3ffff / 00001 / 00001 / 00` | `1 / 3ffff / 00001 / 00001 / 00` |
| reset / stack / C / init / preflag / ack | `00000 / 00000 / 00000 / 00000 / 00000 / 00000` | `00000 / 00000 / 00000 / 00000 / 00000 / 00000` |
| Decoded secondary physical slots, every phase | empty | empty |
| Observed secondary acknowledgements | 0 | 0 |

The panel shows CPU 1–17 start failures. The primary's control and 18-slot topology pass, and the late sample adds no secondary marks. **Inference:** the next investigation belongs before observable secondary Stage2 entry, including the first-stage handoff, reset destination/image visibility and visibility of shared trace data. The passing primary control does not prove secondary visibility. Missing marks do not distinguish no entry, execution of another image, a fault before the first store completes, or an invisible store. This is not evidence of a firmware prohibition, and the hooks/barriers may perturb timing. [Original trace implementation](../../kernel/experiments/j716c-inline-candidate/trace_slots.S) · [Primary sampling](../../kernel/experiments/j716c-inline-candidate/trace_report.h) · [Decoder](../../tools/m1n1-client/usb1_trace_panel.py)

Linux PID1 is visible at 20 seconds. Its independent panel reports one online CPU and one successful worker: Performance 1/12, Super 0/6; overall worker check **FAIL, 1/18**. The available worker's timers and 64 MiB checksum pass. Heartbeats advance to 60/60 and **COLLECTION COMPLETE** is visible at 85 seconds. Kernel is `7.3.0-j716c-bringup-unified`; OS loader `mBoot-20457.41.3` is marked MATCH. Both block census counts are zero and ANS is disabled in the device tree. DT IDs incomplete=0 and no-longer-online=0 describe the observed one-core set; they do not establish the missing cores. No Omarchy desktop, GPU, full-bandwidth benchmark or performance parity was tested.

**Timing exception:** M1's ad hoc outer-budget check subtracted stored monotonic readings that were not comparable across tool executions. Its 0.264-second elapsed value is invalid. UTC cue and receipt file times place the consumed sender marker about **157.749 seconds after the cue**, and completion about 162.278 seconds after it, beyond the intended 120-second window. Actual human selection time and independent timer history are unknown; the recording begins during Stage2 and cannot establish the complete selection-to-return duration. M1 disclosed the error and instructed stop/return. The 90-second sender-process cap remained in force and the sender exited normally, but whole-trial timing compliance is not claimed. Preserve the original receipt with this correction. Before any new trial, use a comparable persisted UTC deadline for admission, fail closed on expired/invalid time, then enforce remaining time with one-process monotonic timing. No fresh trial follows from this report.

The earlier quiet trial used the same invalid cross-execution subtraction: its recorded 0.178-second cue elapsed value is also invalid. Its UTC/file-time intervals were about 47.639 seconds to consumed marker and 52.704 seconds to sender completion, within 120 seconds for the transfer. The full observation duration remains unknown. Its readback, acknowledgement and reported one-core outcome are unchanged; all older receipts remain intact.

M5 next: analyze the pre-entry/shared-visibility boundary offline and seek the successful same-board owner's exact first-stage packaged digest or reproducible build/enrollment recipe. Preserve the working one-core loader and compare inherited secondary state; do not infer a security change or repeat console/timeout variants. M1 rehashed 109 previous frozen evidence files unchanged. Media, frames, image and raw private artifacts remain local. No new enrollment, security change, M1 restart or automatic retry occurred.
