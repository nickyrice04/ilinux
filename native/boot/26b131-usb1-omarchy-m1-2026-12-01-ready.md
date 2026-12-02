# M1 Omarchy desktop readiness — December 1, 2026

**OFFLINE PASS; ready for one owner-started accelerated desktop trial.** The
three delivered private files match the [M5 handoff](26b131-usb1-omarchy-desktop.md)
exactly, and both actual supervisor profiles pass offline preflight with no USB
discovery or port open. This closes the missing-artifact gate in the
[partial review](26b131-usb1-omarchy-m1-2026-12-01-review.md). A native desktop
outcome is not yet claimed.

| Private file | Bytes | SHA-256 |
|---|---:|---|
| Desktop kit | 52,253,425 | `4343b50628bb427ab36e533dd4ae898fa9a97dac6defab0f6204dc28d71dcc4f` |
| Framebuffer kit | 52,253,391 | `43bfae17fa21ba6c87987d4631fe7279124bd842d4d02e2e398bd03023328d43` |
| Base root | 2,819,350,337 | `7ae349d3597f19bae17638dcc0d6ddf32da843850f08c6e6b57d39fa95564ba0` |

Intake uses read-only APFS clones, leaving the delivered originals unchanged.
A normal copy first hit ENOSPC; only its incomplete 10 MiB intake file was removed.
M1 also removed an unreferenced disposable Swift module cache, deleting no frozen
inventory member. After the owner's separate SSD cleanup, free space is **64.7 GiB**.
All inputs, 31 review source pins and **339 files in 13 prior inventories** were
reverified after that cleanup.

M1 independently parsed both delivered kits without executing their contents:

- Stage 2 is byte-identical to the **4,063,232 proven quiet bytes**,
  SHA-256 `9c29c777dcd400e3f40b52e08059a74ea243d59c7698b1dfb319b29ff8f84c1d`.
- Recovered arm64 kernel SHA-256 is
  `623256d6cb8eeaf9c718a382a2bce59de7ab0b3ffb7c2d399cffc4a979292eae`.
- Both device trees retain 18 CPU nodes and disable the onboard SSD, shared
  clock and excluded USB/SEP/ISP devices. Loader-owned GPU/display nodes remain
  disabled on input. Desktop opts into GPU and display handoff; framebuffer asks
  only for display validation. Apart from those chosen values, the trees agree.
- The **27-entry** add-on's public files, modes and symlinks exactly match source.
  Wi-Fi firmware's **38 signed component SHA-384 digests** match its manifest;
  the checked per-unit ticket fields are absent. Trackpad HIDF structure and patch
  point pass. These checks do not re-extract firmware from the restore bundle or
  independently authenticate Apple's signature.
- Stage 2, recovered kernel, add-on and tail are identical across the two variants.
  Both describe the same **2,850,666,032-byte initramfs** and exact default bootargs.

The previously skipped exact-kit method now passes: sender coverage is **21/21**
methods, combining the 20 earlier passes with this fresh artifact check. Image-tool
coverage remains 19 passes and six source/private-output-dependent skips; direct
delivered-artifact checks above add evidence without pretending the original
reference tree or firmware inputs were delivered. The exact root VM boot and
ten complete simulated sender cases remain attributed to M5, not rerun on M1.

Use the reviewed **40-minute limit from one Lab selection**, a **30-minute sender
cap**, up to two minutes for useful display after vector acknowledgement, and up
to five minutes of initial desktop checks at the default CPU ceiling. The owner's
readiness request is current; a fresh physical USB-ready cue is next. The first
trial is `desktop` only. The pinned framebuffer profile is retained for a separate
future decision, with no automatic fallback or resend.

Keep the charger and direct USB cable connected and external storage/SD cards
unplugged. Record the whole display. Select the existing Lab once through Startup
Options, start the independent 40-minute timer at Continue, then report the USB
controller-ready message. M1 sends the qualified root once. No Recovery, enrollment,
policy, firmware or saved-default change is part of this trial.

On a working desktop, run `ilinux-hw-report` and capture its one-screen results.
Keep raw details private. End with a normal Linux shutdown where available and
return to Macintosh HD/default. This is a first functional desktop observation;
GPU acceleration, panel mode, input, connectivity and performance still need
actual native observations. No new boot or USB send occurred during readiness.
