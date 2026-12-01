# RAM1 Lab enrollment and stock return proposal

November 30, 2026. **Prepared for review and owner authorization.**
Use the existing **iLinux Boot Lab** only. Macintosh HD is the return system.
The offline review completed without writing a Lab file, changing a startup
default or changing a policy.

## Qualified starting point

- The mounted Lab System is 26B131. A read-only check confirmed distinct
  internal Macintosh HD and Lab APFS volume groups, a mounted Lab Data
  volume in the Lab group, and System and Data roles in the expected container.
- Apple’s desktop `kmutil inspect` accepted the exact RAM1 Mach-O and
  reported `kcbz=0` and `kcrz=153141248`, matching the producer geometry.
  The input remains 153,190,400 bytes and SHA-256
  `5a8f3d059a89392c7baad2d56bc53be4b017468df4370a7406daa5148337b578`.
  The desktop inspection checks a local file. Recovery enrollment and firmware
  entry remain native outcomes.
- The [stock return](26b131-stock-lab-recovery-m1-2026-11-30.md)
  reached the signed Lab desktop, and the
  [subsequent readback](26b131-stock-lab-post-return-2026-11-30.json)
  reported the Lab custom reference absent. Refresh both displayed policy
  modes and the Lab reference from Macintosh HD before changing anything.

## Enrollment and one observation

The proposed owner approval covers staging one exact private file on the
existing Lab Data volume, temporary Lab startup default selection for paired
Recovery as needed, one Lab-only Mach-O enrollment, one manually timed
RAM1 attempt, then the Lab stock recovery and Macintosh HD default
restoration. Preserve Macintosh HD’s Full Security throughout. Leave the
existing APFS layout, firmware and external drives outside the procedure.

1. From Macintosh HD, verify Full Security for both groups and an absent Lab
   custom reference with the read-only desktop observer. Stage the exact
   file into a new directory on the existing Lab Data volume after approval.
   Use the root-owned copy’s length and SHA-256 in Recovery. Keep the private
   file on M5. Remove any SD card and disconnect external storage before
   RAM1.
2. Reach the named Lab’s paired Recovery with the owner at the keyboard.
   Apple documents selecting the installation as the startup default for
   paired Recovery. A temporary Lab default may therefore be needed.
   Verify the displayed Lab target again at Startup Security Utility. Stop
   if the target, pairing or authorization is ambiguous. Keep Macintosh HD
   outside the policy action.
   [Apple paired Recovery](https://support.apple.com/en-mide/guide/security/sec4cf9d63a6/web),
   [Apple per-volume policy](https://support.apple.com/en-ie/guide/security/sec7d92dc49f/web).
3. The installed Apple `kmutil(8)` manual requires selecting Reduced
   Security for the Lab first. Leave the optional kernel-extension controls
   clear. Use one Apple `kmutil configure-boot` enrollment in Mach-O mode
   for the exact verified file and Lab System volume. The pinned Aura route
   compresses the padded input and Apple prompts the owner for the
   lab-only transition to Permissive. Preserve Kernel CTRR for this Mach-O
   route. Let the Apple writer finish before evaluating any result. The
   Linux observation timer starts later.
   [Pinned Aura enrollment reference](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/docs/recovery-enroll.md).
4. Return to Macintosh HD and restore it as default before selecting RAM1.
   From that desktop perform the read-only RAM1 check. Require Macintosh HD
   Full, Lab Permissive, Lab Kernel CTRR Enabled and exact decoded RAM1 in
   the single file selected by Lab policy. A writer exit status and file
   presence leave this check pending. If the readback refuses or differs,
   take the stock rescue path without selecting RAM1.
5. Use Startup Options for one Lab selection, with Macintosh HD still the
   default. Keep the operator’s 120-second maximum and stop on the
   first completed summary, refusal or unexpected reboot. M1 uses the
   [observation checklist](../../tools/m1n1-client/26b131-j716c-ram1-observation.md).
   Return to Macintosh HD manually after this observation.

## Restore the stock Lab

The stock rescue uses Apple’s Startup Security Utility on the explicitly
named Lab. Have the owner return to the Lab’s paired Recovery, with another
temporary Lab default only if needed and explicitly covered. Select Full
Security for the Lab. This is the standard procedure previously observed
for the Lab. Clearing an installed RAM1 reference remains a native
postcondition.

Apple’s installed `bputil(1)` manual documents an online eligibility check
when reinstating Full Security. If the utility refuses, preserve the error
and use Startup Options to return to Macintosh HD. Record rescue as
unverified and leave its resolution to a later decision. The Macintosh HD
return is separate from Lab eligibility.

After an accepted stock rescue, verify one stock Lab 26B131 desktop.
Then restore the normal Macintosh HD default and verify that Macintosh HD
and Lab both report Full and that the Lab’s custom reference is absent.
Treat those outcomes separately from the boot evidence. boot021 has
no functional qualification on the refreshed firmware.
[Apple Recovery and Startup Security Utility](https://support.apple.com/en-ae/guide/mac-help/mchl82829c17/27/mac/27),
[observed Lab stock return](26b131-stock-lab-recovery-m1-2026-11-30.md).
