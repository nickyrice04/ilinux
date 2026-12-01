# M1 review: published J716c USB route — 2026-12-01

Reviewed main **`985180e`**. **Available source identities PASS; integration and
native readiness remain HOLD.** This review follows the
[new M5 handoff](26b131-ram2-community-usb.md), reuses earlier component evidence,
and does not authorize or initiate a restart, enrollment or USB contact.

## Independently checked

The primary GitHub commit records agree with both published tree identities:

| Role | Revision | Verified tree |
| --- | --- | --- |
| USB Stage 1 | `613799ecc8990ccdc04d54ad81ed44a583b9b79e` | `5a59db0bc94d443498491ea06f5194019c32aff6` |
| Sender | `77e769dc6ed1fd204119fa50f930eb1a56ce7861` | `49f6f62834d549d4959b14b6ef9d5a023805f2c0` |

Downloaded changed files were checked by Git blob identity and read as data;
no downloaded code executed on M1. The Stage-1 change is confined to `src/main.c`:
blank factory configuration, non-chained/non-debug entry, existing deferred USB2
admission, T6050 and exact Mac17,6 model bind the scheduled proxy path. This is
consistent with the proposed USB-first flow; it does not prove enumeration.
[Stage-1 source](https://github.com/cameroncooper/aura/commit/613799ecc8990ccdc04d54ad81ed44a583b9b79e)

The sender's `chainload.py` matches blob
`ec0022361db612d6e8ae92046994937df9c3b7cb` and is byte-identical to the copy in
the already hash-verified graphics archive `9da61857f9d9`. Its J716c-specific
option requires raw/relocate/vector-only mode, preserved SEPFW, board/model/
chip agreement, EL2/revision-3 BootArgs, no live secondary, and bounded geometry
for the inherited CTXR region, ADT, firmware blobs and staging heap. It vectors
without a next-stage proxy request. These are source checks, not target results.
[Sender source](https://github.com/cameroncooper/aura/commit/77e769dc6ed1fd204119fa50f930eb1a56ce7861)

The new original composer passes one compile-only syntax check. Its code binds
the retained Stage 2 and exact kernel/DT/initramfs, checks the AURALOAD header,
and invokes the existing payload verifier. All four private inputs are absent
at their recorded M1 paths, so recomposition, actual package digest, classifier,
DT and runtime behavior were **NOT reproduced on M1**. M5's 26 Cooper tests,
48 comparison tests, composition/damaged-input results and Apple file inspection
remain attributed producer evidence. No suite or VM was rerun.

## Integration checks before release

1. **Bound the complete sender externally.** The reviewed transport helper
   temporarily sets its serial timeout to unlimited during remote decompression.
   Individual proxy timeouts therefore cannot establish a wall-clock deadline.
   The final controller needs a tested outer deadline and finite failure path;
   no reconnect or second vector after uncertain completion.
2. **Name exactly what is verified.** This sender checks decompressed length,
   then reads back the staged AURALOAD header and BootArgs. Those checks are not
   a measurement of the complete staged-package digest. The integration receipt
   should distinguish source-file hash, protocol/decompression checks, runtime
   identity and the actual extent of target readback. Exercise damaged payload,
   lost transport and failure before vector in the pending simulated run.
3. **Bind the new test pair explicitly.** The committed job-099 input inventory
   still pins the earlier Stage 1, not the newly selected `ad423526…ae1c3f` raw
   image. Publish the fresh input manifest/command for the reported new-pair run
   rather than presenting the old default invocation as its reproduction.
   Static inspection of 128 test Python files in the retained graphics archive
   found no reference to the dedicated J716c sender option/function. This is
   consistent with M5's stated coverage gap, not 128 executed tests.
4. **Finish final-DT and stock-Lab workflow qualification.** M5 already owns
   the assembled-package replay, storage/foreign-unit-data exclusion and
   unmodified Stage-2 integration proof. The new stock-Lab stager and exact
   installed-image readback are not supplied by this commit. The old stager's
   Macintosh-HD-root assumption cannot stand in for a new Lab-root check.
   Select and pin the actual enrollment image/layout before preparing copy text.

The shorter proposed flow is coherent: qualify signed Lab 26B131 if reset is
needed, stage from that qualified environment, use paired Recovery once for
enrollment, then return to Macintosh HD and verify its saved default and exact
selected object. Its new environment-specific guards still need review. No
stock return, security change, page server or enrollment is started here.

## Proposed observation boundaries

Prepare a whole-panel recording and independent 120-second selection timer,
with recording off during authentication. One later released test should label
three separate outcomes: **qualified USB Stage-1 contact**, **verified send/vector
acknowledgement**, and **native Linux PID 1/collector evidence**. A vector reply
is not Linux execution. Retain panel capture after the handoff because Linux
USB control is unqualified. End at the first failed boundary, unexpected reboot,
completion or deadline; do not loop or reselect. The concrete sender deadline
and command must be supplied by the completed integration, not improvised live.

For native acceptance capture firmware identity, online IDs and pinned successful
work/timers on all 12 Performance and 6 Super cores, the 64 MiB checksum and
advancing heartbeats. Omarchy renderer/input/latency and parity measurements are
later outcomes. The consumed RAM2 recording remains a pre-SMP observation.

**904 prior preservation checks across 24 groups PASS unchanged.** Twelve new
ignored review files are frozen; earlier receipts remain consumed. No device,
server, recording, VM or restart ran on M1. M5 owns remaining integration; leave
M5 at Macintosh HD until a completed reviewed handoff. See
[machine-readable review](26b131-community-usb-m1-review-2026-12-01.json).
