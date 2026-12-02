# USB1 after the Lab CTRR correction — December 1, 2026

**Observed: native Linux completes with all 18 CPUs online and all 18 workers
passing: 12 Performance and 6 Super.** The private recording also shows Stage 2
reporting `Started` for CPUs 1–17. Worker timers, the 64 MiB RAM checksum and all
60 heartbeats pass, ending at `COLLECTION COMPLETE`. The owner confirms return
to the usual Macintosh HD desktop and Macintosh HD restored as default.

| Check | Before correction | Corrected Lab, unchanged quiet payload |
|---|---|---|
| Lab Kernel CTRR | Enabled | Disabled, exact M5 readback |
| Stage 2 secondary starts | 17 failed | CPUs 1–17 Started |
| Linux online / workers passed | 1 / 1 | 18 / 18 |
| Performance workers | 1 of 12 | 12 of 12 |
| Super workers | 0 of 6 | 6 of 6 |
| Worker check | FAIL | PASS |

The earlier [quiet comparison](26b131-usb1-quiet-native-m1-2026-12-01-result.md)
has human-reported counts; the [baseline recording](26b131-usb1-native-m1-2026-12-01-result.md)
and [trace recording](26b131-usb1-trace-native-m1-2026-12-01-result.md) independently
show the earlier one-core result. This run establishes native multicore execution
and this bounded diagnostic's correctness. Omarchy/Hyprland, accelerated graphics,
storage enablement, sustained performance and macOS performance parity remain
unmeasured.

## Enrollment and exact identity

The [owner authorization](26b131-usb1-ctrr-authorization-2026-12-01.json) covers the
Lab-only correction, same-object enrollment, original/default return, exact
readback and one subsequent quiet trial. After the writer succeeded, an earlier
USB-ready visit ended without an M1 send; the owner returned for readback. M1 then
pulled **ae7ecfb**. Its [M5 readback](26b131-usb1-ctrr-readback-2026-12-01.json)
reports `phase_verified=true`, `exact_usb1=true`, Original Full, Lab Permissive and
Lab Kernel CTRR Disabled. The readback explicitly does **not** independently verify
the saved default or bootability; desktop/default return is human-confirmed.

The enrolled first stage remains the same 153,190,400-byte USB1 object,
SHA-256 **69f90c75f7ba2bb201d90061b235e414db2aacbecd6d474e388afa8122ff9e59**.
The unchanged quiet file is 18,377,034 bytes,
SHA-256 **81aa06e0dfa6bb9225e213f6cb1509aa961caad555deca491fa069ad504d6979**.
Its 4,063,232-byte Stage 2 is
**9c29c777dcd400e3f40b52e08059a74ea243d59c7698b1dfb319b29ff8f84c1d**;
the 14,313,802-byte shared Linux suffix is
**d86a5dda033bf17ccac535c405b56a4e158b64ee576a81f9edf0ceb5c04cdc9a**.
All three payload bindings were reverified at closure. No payload rebuild,
firmware update or alternate send was used for this comparison.

## Transfer and timing

M1 sent once using a fresh consumed receipt. Board/staging guards passed at
1.054 s; all **18,377,038 submitted bytes** passed full readback at **4.336 s**;
vector acknowledgement returned at **4.415 s**. Child exit was **0**. Submitted
bytes include the qualified live run-base patch and appended zero word. Existing
bootstrap includes heap setup and PMU panic-counter reset. No post-vector query,
reconnect, resend or automatic retry followed.

**Timing limitation:** the owner requested immediate sending and confirmed
recording without supplying the elapsed Lab-selection time or independently
confirming the timer. M1 explicitly used a fresh 120-second window from the send
cue, **02:48:19.624349 UTC on December 2**, rather than claiming the original
selection-to-return cap. Admission occurred 0.344487 s later and assigned a
90-second sender deadline with a five-second observation margin. Stop/return was
instructed before that fresh deadline. Actual power-off time, original selection
time and compliance with the original selection-based 120-second cap are not
attested. The clip's 108.658 s duration does not establish those missing times.

The sender now requires a payload/run-bound `--selection-cue` JSON file with
aware UTC time when armed. It checks remaining time immediately before launch,
then enforces the child deadline with one process's monotonic clock. Stored
monotonic readings from other tool executions are ignored. Fourteen fake-only
supervisor methods passed, including expiry at the earlier erroneous 157.749 s,
missing-cue refusal, payload/run binding and process-group timeout coverage.
This corrects the [earlier timing error](26b131-usb1-trace-native-m1-2026-12-01-result.md);
its consumed receipts remain unchanged. The new guard bounds sending; it cannot
establish a human's selection or power-off time by itself.

## Recording evidence

The 1920×1080, approximately 30 fps private clip lasts **108.658 s**. M1 inspected
contact sheets at 69 distinct extracted frame times and selected full-resolution
frames. Audio was not analyzed. Raw media, addresses, identifiers and frame
captures remain private.

- Around **33.67–34.00 s**, the Stage 2 start sequence shows CPUs **1–17 Started**.
  No failed secondary is observed in that sequence.
- The same transition prints **CPU 1 could not run the heap probe**, ESR
  **0x8600000c**, then reports an armed CTXR execution window and continues.
  The exact pinned payload identifies this diagnostic as secondaries confined
  at EL2. It is followed by a successful Linux boot, rather than the handoff's
  hypothetical unanswered-probe stop. Ghosting prevents a reliable new CTRR_D
  range-length transcription; no new length is claimed.
- At **35.5 s**, `LINUX PID 1 STARTED` and the USB1 storage census are visible:
  block class **0**, block numbers **0**. The final panel continues to report
  onboard ANS DT **DISABLED**.
- At **40 s**, the CPU/RAM panel already reports **18 online / 18 workers**,
  **12/12 Performance**, **6/6 Super**, worker/timer/RAM PASS.
- At **100–108 s**, the cleared final panel shows `COLLECTION COMPLETE`,
  **DT core IDs incomplete 0**, **no longer online 0**, **60/60 heartbeats** and
  **249 ms worker overlap**. Kernel is **7.3.0-j716c-bringup-unified** and OS loader
  **mBoot-20457.41.3 (MATCH)**. The overlap is diagnostic evidence of concurrent
  work, not a throughput or performance-parity measurement.

The owner separately reports **the keyboard works in Linux**. Record this as
**Human-reported**, with device/interface/driver unspecified. A dedicated typing
or input-device test was not performed; the sampled screen output does not by
itself establish which input path handled the keyboard.

## Interpretation and M5 handoff

**Confirmed for this run:** all 18 native Linux CPUs execute the diagnostic's
workers with the expected two core classes. **Strongly supported:** the Lab CTRR
policy/enrollment correction resolves the previous one-core failure with the
same first-stage identity and unchanged quiet/Linux payload. This intervention
does not independently trace the exact earlier faulting instruction. It also
shows that a firmware update was unnecessary for this multicore result.

Follow the successful branch of the [reviewed decision table](26b131-usb1-kernel-ctrr.md#one-native-trial-afterwards):
preserve this working Lab and prepare an **offline Omarchy root / matched graphics
proposal**. Reuse the demonstrated loader/kernel bindings and review the observed
confinement diagnostic for the intended kernel configuration. Do not spend another
trace fallback, re-enrollment or boot to repeat this result. The next desktop or
performance experiment requires its own concrete plan and boot cue.

Macintosh HD/default return is human-confirmed; no fresh target policy/default
query was issued after return. All **173 files in nine earlier frozen inventories**,
including consumed receipts, verify unchanged. The copy server is stopped. The
current trial and private review are closed with new inventories; binaries,
recording and private diagnostics are not published.
