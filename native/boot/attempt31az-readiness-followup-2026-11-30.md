# 31AZ readiness follow-up — November 30, 2026

**Hold native restart.** The current lab build differs from the exact J716c
community control. The current lab's configured payload is boot021. Aura's
software tests and the corrected Omarchy VM image pass offline.

## Firmware and current boot021

- Validated the mounted lab as a distinct APFS System volume and read its
  `SystemVersion.plist`. It is macOS **26.6.2 / 25G83**. The running installation
  is Macintosh HD, also 26.6.2 / 25G83. The separate system firmware property
  reports **mBoot-20457.1.29**. These observations do not establish the lab's
  currently loaded OS iBoot or paired Recovery runtime.
- The selected stack requires the community's **27.2.1 / 26B131** lab firmware
  with **OS mBoot-20457.41.3** and its GPU/DCP checks. A fresh bounded read of
  Apple's public asset catalog lists J716cAP for 26B131 in the public and
  asset sets. Current installer trust and on-device personalization were not
  tested. [Apple's 26B131 release](https://developer.apple.com/news/releases/?id=11092026d),
  [lab firmware adoption record](../../research/attempt31ay-firmware-2026-11-15.md).
- User-run readback returned `payload_relation=EXACT_BOOT021`. The configured
  lab IMG4 file is 3,935,081 bytes and contains the exact 3,932,160-byte
  project payload. Its extra metadata is opaque. This corroborates the earlier
  [confirmed restore and desktop return](attempt31au-recovery-2026-11-15-result.md).
  Fresh bootability and default selection were not tested.
- Checked the SHA-256 of the retained raw boot021 and ran five focused 31AX
  rescue controller fixtures with that actual binary. Five passed, including
  the current-object no-op, independent rescue after candidate/decode/initial
  readback failures, and refusal on changed Original metadata. The 18 typed
  policy fixtures also passed. These checks never invoke Recovery or a writer.

Macintosh HD security and all boot settings were left untouched. No installer,
boot-object writer, firmware transition or restart ran in this pass.

## 31AZ recipe correction

M1's [review at 6c1b2a9](attempt31az-m1-offline-2026-11-30.md) showed that an
arbitrary failure of the optional compositor upgrade could be mislabeled as a
clean dependency refusal. Job 098 now requires the existing Hyprland 0.56.2-7,
removes the optional upgrade entirely and compares the final five package
versions against the expected profile. Graphics package signature checks and
the real ALPM guard refusal remain.

The v4 image assembled and passed the same diskless ARM64 boot smoke test
with eight virtual CPUs, 16 KiB pages and software EGL 1.5. The minimal config
check passed. The timer fixture and full Omarchy config still exit 139 after
parsing. An on-screen session remains untested. V3 and the earlier M1 evidence
stay available as historical results.

V4 private archive: `build/j716c-31az-build-v4/job/out/omarchy-31az.cpio.zst`.
Size **2,819,350,337 bytes**, SHA-256
`7ae349d3597f19bae17638dcc0d6ddf32da843850f08c6e6b57d39fa95564ba0`.

## Aura test result

[Job 099](../../virtualization/jobs/099-aura-usb-offline/README.md) verified
12 inputs, then ran **33 tests with zero failures, errors or skips**. Coverage
includes CDC wire requests, ACK-before-reconnect, carrier ownership, stale
port/identity refusal, transfer state, fallback, chainload memory lifetime
and relocation instruction execution on ARM64 Linux. The artifact cases
used matching Stage1 and Stage2 raw/ELF versions and mocked readback against a
synthetic device tree. The existing T8140 placement fixture retains its own
board scope. The host and guest both exited 0.

The actual kernel/root boot smoke runs directly through Virtualization.framework.
The pre-kernel tests exercise software components with simulated USB and RAM.
Neither exercised J716c USB, actual Stage1-to-Stage2 entry, the post-kernel
control channel or the native device tree for this machine.

## Restart sequence still to qualify

1. Obtain and verify Apple's exact compatible full installer for **26B131**.
   Qualify a supported upgrade targeting the existing lab and its paired
   Recovery under a separate approval. Verify the backup and account for
   shared firmware effects before proposing the upgrade. [Apple full installer
   guidance](https://support.apple.com/en-us/102662),
   [paired Recovery](https://support.apple.com/guide/security/paired-recoveryos-restrictions-sec4cf9d63a6/web).
2. Verify a stock lab start and independent Macintosh HD return on the chosen
   firmware. Requalify boot021 functional fallback there. Today's readback is
   evidence for the current lab.
3. Bind the matching Aura images and local DT/firmware to a new lab-only test.
   Qualify the actual M1 USB link and early receipt before relying on the full
   RAM-root transfer. Keep a finite observation window, guardian/manual rescue,
   and independent return in the proposal.

M1 can review the adjusted recipe and new test source now. The immediate work
is an exact installer and refresh feasibility check. Native readiness,
restart readiness and approval for firmware changes are false.
