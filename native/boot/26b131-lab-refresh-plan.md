# 26B131 refresh for the existing iLinux Boot Lab

Prepared November 30, 2026. Target device is the MacBook Pro 16-inch M5 Max,
J716cAP. The selected control is macOS Golden Gate 27.2.1, build **26B131**,
with the exact Aura OS-loader and loaded-firmware requirements documented in
the [J716c firmware contract](../../research/attempt31ay-firmware-2026-11-15.md).
The currently installed Lab OS is **26.6.2 / 25G83**. The prior readback
identified its configured payload as exact boot021.
[Prior lab baseline](attempt31az-readiness-followup-2026-11-30.md).

## Installer evidence

| Item | Result |
| --- | --- |
| Apple Software Update product | `142-52990`, public ramped product |
| English distribution | `27.2.1`, `26B131`, includes `J716cAP` |
| MobileAsset row | Exact board/build entry, with system firmware included |
| Installer type | `com.apple.pkg.InstallAssistant.macOSGoldenGate` full installer |
| Exact expected package | 17,806,604,888 bytes |
| Apple catalog SHA-1 of the compressed XAR table | `702c76e089fbd2e7a81fe2617480c930569340d2` |
| Apple integrity sidecar | 1,699 SHA-256 chunks, exact total package length |
| Package envelope | RSA signature over the XAR TOC verified. Software Update leaf and intermediate verified against Apple's published root. Native certificate trust check passed. |
| Bounded package bytes | First 10 MiB matches its Apple SHA-256 chunk. Ranged `PackageInfo` matches the signed TOC’s archived hash. |
| Complete package | Staged as `build/macos-26b131-verification/InstallAssistant-26B131.pkg`. All 1,699 SHA-256 chunks and the exact package size passed. |
| macOS trust assessment | Package signature verified as signed Apple Software. Gatekeeper accepted, source Apple Installer. |
| Complete package SHA-1 | `11fbe07071c9ba65368e4e7510c94279182a98ca` |
| Complete package SHA-256 | `d39551187029ba411041bd0af2a76705bc445eecc01d1bf7ecc4eead5b442542` |

The package's internal component version `26.1.131` and its OS version are
separate values. The OS version and build come from Apple's distribution and
the matching MobileAsset row. The catalog also offers different builds at the
same marketing version. This plan pins one exact product. [Apple release](https://developer.apple.com/news/releases/?id=11092026d),
[Apple full installer package](https://swcdn.apple.com/content/downloads/57/06/142-52990-A_M5PDCSKEVA/zkg1s5t3ro2xe0lskvh7wyyc6cf37j4i4f/InstallAssistant.pkg),
[Apple certificate authority](https://www.apple.com/certificateauthority/).

On November 30 the approved download completed directly from Apple's HTTPS CDN.
Two reads of Apple's catalog reported the same SHA-1 field. For this product it
matches the compressed XAR table of contents, which the package signature covers.
The first verifier incorrectly compared it to the whole package SHA-1. The
corrected [verifier](../../tools/macos26b131/verify_installer.py) checks that table
and separately verifies each SHA-256 chunk, then runs both native trust checks.
The [staged workspace receipt](../../build/macos-26b131-verification/full-package-verification.json)
pins the downloaded bytes. Neither the installer package nor installer app was
launched. [Apple signature verification guidance](https://support.apple.com/en-gb/102130).

## Installation handoff

After the restart error, the mounted Lab was verified as 26B131. Its current
policy selects a missing configured boot file. The new
[stock Lab recovery check](26b131-stock-lab-recovery-2026-11-30.md) documents
the incident and supersedes the earlier restart cue below.

The owner confirmed the external backup and authorized the existing Lab
refresh on November 30. Package staging completed. The complete Golden Gate
app in the running system’s Applications folder contained the exact verified
SharedSupport package. The duplicate Lab application lacked SharedSupport.
The project verifier authenticated five signed package entries, matched the
installed app to its signed payload, and verified three Apple-anchored
executables. The generic custom-resource-rule rejection was retained. The
normal Apple app launch succeeded with no security override.

The owner confirmed Apple’s displayed license. In the OS installer, the volume
selector and installation text both identified iLinux Boot Lab. The next
screen requested local administrator authentication. The owner authenticated
and Apple’s installer began preparation, still naming iLinux Boot Lab as the
OS destination. Preparation completed and the installer showed Restart Your
Mac, Ready to install, with an explicit Restart button. The owner retains
control of that restart. The OS update and post-restart checks remain pending.

## Refresh boundary and sequence

The owner must separately authorize installation. Macintosh HD is the running
startup volume and retains its existing Full Security policy. The permitted
destination is the **existing iLinux Boot Lab System volume**. The two volumes
have distinct APFS volume groups. The shared container had 503 GiB free during
preparation. Apple's board row reports about 20.7 GB of installation data,
independent of the workspace copy of the package. Setup remains the authority
for the live space and destination check.

1. Confirm a readable external Time Machine backup and its completion date.
   The configured destination exists, but this session could not read its
   latest completed backup. Keep the M1 and cable available if needed for
   recovery. Retain the known exact boot021 file and project receipts in the
   workspace.
2. After approval, use the verified Apple package to place the signed Golden
   Gate installer app. Check the app before opening it. At the Apple installer's
   destination screen, open **Show All Disks** and select **iLinux Boot Lab**.
   Confirm it is the existing lab group before letting the installation begin.
   If the lab is unavailable or Apple requests an erase or a different
   destination, stop at the prompt. [Apple separate-volume procedure](https://support.apple.com/en-us/118282).
3. Apple's approved installer may update shared system firmware and perform
   its own restarts. A separate Lab destination protects the original volume
   from being the upgrade target. It cannot isolate system firmware. Keep
   Macintosh HD's Full Security policy and preserve its return path. The owner initiates
   the installer’s restart. The Lab refresh requires no manual security-policy
   change.
4. After any approved refresh, start the stock Lab once and record its
   `26B131` build, its loaded OS firmware and its paired Recovery. Return
   separately to Macintosh HD and confirm its policy and normal desktop.
   Reconfirm the intended default and requalify boot021 against the new lab
   environment before preparing an Aura boot. Prior policy receipts do not
   carry over across the refresh. [Apple paired Recovery](https://support.apple.com/guide/security/paired-recoveryos-restrictions-sec4cf9d63a6/web).

A whole-device IPSW Restore is outside this refresh plan. The approved Lab-only installation is ready for the owner’s restart. After
Apple completes its installation, validate the stock Lab and Macintosh HD
return before any native Linux boot proposal.
