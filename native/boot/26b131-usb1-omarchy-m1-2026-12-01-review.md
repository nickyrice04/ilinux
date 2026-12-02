# M1 review of the Omarchy desktop handoff — December 1, 2026

**Partial offline PASS; exact private-file intake is still required before a
native test.** M1 pulled **59ae4e5** for the owner's request to prepare the next
major test. This is the full Omarchy RAM desktop, with GPU/internal-panel handoff,
rather than another CPU diagnostic. The working USB1 enrollment is retained;
no Recovery visit, policy change, default-disk change or firmware update is needed.

The [M5 handoff](26b131-usb1-omarchy-desktop.md) pins two 52 MB boot kits and one
2.8 GB base root. None of those three exact files is present in M1's intake yet.
Task-specific searches of the workspace and Downloads found no delivered copies.
The owner has been asked for their delivery location. No port was opened and no
native trial was started.

## Checks completed

- **31 new source/document/overlay pins** captured at 59ae4e5 and unchanged.
- **Sender suite: 20 passed, one skipped, 21 methods total.** The skipped method
  parses the actual private kits. Rendering tests used the existing exact upstream
  source as text, with no upstream host execution.
- **Image-tool suite: 19 passed, six skipped, 25 methods total.** Five require the
  private reference device tree/kit outputs; one requires the private firmware
  outputs. Synthetic DER/firmware/archive, overlay and command-line checks passed.
- Frozen upstream member inventory and all eight sender edit sites verify. The
  rendered sender digest is
  **13efc7dd46e6c256ba534804c056e36385aa898285a4e5d1b2867507372d19e8**.
- All **339 files in 13 previous frozen inventories**, including consumed trial
  receipts, verify unchanged. The old diagnostic supervisor is unchanged.

The source review follows staging above the entire client heap on a 32 MiB
boundary, the 8 GiB upper margin, separate head/base/tail readback, 1 MiB base
steps, the cache-clean timeout and the single vector call. The base digest must
match before the event filter accepts its completion. Default mode performs no
USB discovery or port open. The one-shot parent kills the whole child process
group on timeout; existing run directories cannot be rearmed. No actionable
sender defect was found in this review, subject to the missing exact artifacts.

M5's ten isolated-VM sender rehearsals and full-root default-target boot are
producer evidence reviewed through the committed sources/handoff, not repeated
on M1. The simulated `base-changed` case changes the base length; it is not a
general proof against concurrent modification of an input file. M1 must finish
copying and pin all private inputs before sending, then leave them unchanged.

## Intake still required

| File | Bytes | SHA-256 |
|---|---:|---|
| `omarchy-kit.bin` | 52,253,425 | `4343b50628bb427ab36e533dd4ae898fa9a97dac6defab0f6204dc28d71dcc4f` |
| `omarchy-kit-framebuffer.bin` | 52,253,391 | `43bfae17fa21ba6c87987d4631fe7279124bd842d4d02e2e398bd03023328d43` |
| `omarchy-base.cpio.zst` | 2,819,350,337 | `7ae349d3597f19bae17638dcc0d6ddf32da843850f08c6e6b57d39fa95564ba0` |

Keep these private under the handoff's ignored intake directory. Verify complete
lengths and SHA-256 before parsing. Independently compare Stage 2 with the proven
quiet bytes, recover/check the kernel and device trees, inspect add-on entries
without executing them, and run **both** offline supervisor profiles with the
existing pinned venv/toolchain. Do not substitute a rebuild or older root.
The actual full preflights remain **NOT RUN** because their inputs are absent.

## Replacement timing rule for the proposed desktop trial

The old 120-second diagnostic rule is unsuitable for this larger transfer.
Use **40 minutes maximum from one Lab selection**, with the charger's power and
an independent timer. The sender itself is capped at **1,800 seconds** (30 minutes),
including discovery, all readback and the bounded cache clean. Transfer duration
is unmeasured; the handoff estimates several minutes, potentially around 16.

After vector acknowledgement, allow up to **two minutes** for a desktop or useful
Linux text. If necessary use the handoff's text-console key sequence and collect
`ilinux-hw-report`. Limit the first working desktop check to **five minutes**,
keeping the default CPU ceiling. End by the overall limit, preferably with a
normal Linux shutdown, then confirm Macintosh HD desktop/default. This timing
rule is procedural; the sender's process cap alone cannot attest human selection
or shutdown time.

The first trial uses the accelerated `desktop` profile once after exact intake
and preflight PASS and a fresh physical cue. Have recording, direct USB cable,
charger and unplugged external storage/SD cards ready. A failure consumes that
attempt: no resend after an uncertain acknowledgement, automatic framebuffer
fallback, repeated Lab selection, re-enrollment or frequency experiment.

The desktop, GPU, panel mode, Wi-Fi association, trackpad and battery driver are
still **unverified on this unit in this configuration**. Device presence in the
hardware summary is distinct from functional input, accelerated rendering,
network connectivity or measured performance. Preserve raw reports privately
and sanitize any findings before publication.
