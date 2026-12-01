# M1 handoff for the J716c RAM2 diagnostic

The RAM1 visit is closed at the board-bound Aura entry banner. The post-return read on M5 found the exact installed RAM1, Lab Permissive with Kernel CTRR Enabled, and Macintosh HD Full. The owner restored Macintosh HD as Startup Disk. System Settings and an independent saved-device comparison agreed. The Lab still contains RAM1. [M1 video findings](../../native/boot/26b131-ram1-native-m1-2026-11-30-result.md)

## M1 can review from its desktop now

1. Pull main. Use the pinned public Aura archive already cached for this project if available. The job 097 source manifest supplies its URL, length and SHA-256. From the repo root run the following with the local archive path. The checker treats the archive as data, applies both overlays in temporary scratch, verifies checkpoint order and compares the source hashes with M5's build receipt.

   ~~~sh
   python3 -I -B kernel/experiments/j716c-inline-candidate/review_ram2.py "/path/to/cached/aura-9da61857f9d9262bd64c023fbc1b18315b12d0af.tar.gz"
   ~~~

2. Review the observations and checkpoint table below. Compare the M5 receipt for the protected-input test, exact-stream replay and Apple file inspection with the source. Attribute M5-private tests to M5. Report your result and the highest-risk remaining assumption. This review needs only the public archive and repo. Keep the camera, copy server and both machines' boot controls idle. [Build and test receipt](../../native/boot/26b131-ram2-offline.json)

3. In the same review, render the RAM2-specific staging, Recovery and installed-image readback tools into a fresh workspace directory. Run their mock tests. These commands only prepare files under the workspace and exercise fixtures. Compare the published Recovery copy with the rendered writer. M5 separately exercised the exact-image classifier against real RAM1/RAM2 and compressed fixtures.

   ~~~sh
   python3 -I -B tools/ram2-enrollment/prepare.py ram2-enrollment-m1-review
   python3 -I -B tools/ram2-enrollment/test_kit.py
   ~~~

   The [one-paste enrollment transport](../ram2-enrollment/recovery-command.txt) is prepared for a later authorized Recovery visit. Review it as text now. The mock test covers the exact downloaded bytes, altered bytes, failed download, unavailable hash tool and invalid syntax. The current stock Lab return uses Apple's utility.

## What changed in RAM2

The original Aura parser assigns a NUL to the newline of an inline configuration record and retains a pointer into it. RAM1's exact boot-argument line lies inside the Mach-O read/execute segment. A Linux userspace test of the pinned parser confirmed both the byte mutation and the retained pointer. Aura also installs its own virtual-memory mappings. In this ELF, the appended payload is beyond the loader's linked read-only data. The file permissions alone cannot establish a fault on the Mac. The reset location and cause remain unknown. [Pinned parser](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/payload.c) · [Aura memory mappings](https://github.com/cameroncooper/aura/blob/9da61857f9d9262bd64c023fbc1b18315b12d0af/src/memory.c)

RAM2 validates the exact line, its position and the 64-byte end marker. It gives the existing parser a persistent writable copy. The regression ran the upstream parser with that adapter against a read-only page followed by an inaccessible guard page, then verified the retained argument after unmapping the input. It exercised duplicate, damaged and truncated data. The build pins the same Image, DT, initramfs and complete appended byte stream as RAM1. Aura's own device-tree ranking and gzip decoder replayed those bytes in an offline ARM64 VM. Five final-tree tests passed. The 128 placement cases model hypothetical addresses. Apple’s local file inspector returned the expected boot geometry. Native RAM2 execution is pending. [Implementation and reproduction](../../kernel/experiments/j716c-inline-candidate/README.md#ram2-offline-diagnostic)

## Interpret a future single observation

| Last readable line | What it establishes and where to look |
| --- | --- |
| RAM2 AURA ENTRY or R2 01 | The board guard passed. 01 also places execution after the original two-second display hold, at the loader-version check. An explicit mismatch reports what the guard rejected. |
| R2 02–03 | The loader version passed. 03 also means the option guard passed and Aura is about to inspect the embedded payload. |
| R2 04–07 or STOP CONFIG | The numbered lines show DT selection, kernel unpack, initrd discovery and exact config acceptance in sequence. STOP CONFIG means the required config was absent or rejected, including an earlier short scan. |
| R2 08–10 | Both kernel and DT were found. 09 precedes CPU frequency initialization. 10 immediately precedes the call that starts secondary cores. |
| R2 11 | Record the full suffix, INCOMPLETE or RETURNED OK. It is Aura’s return status. Linux must independently report online and successfully exercised cores of each type. |
| R2 12–15 | Aura entered DT preparation, then kernel preparation, the final diagnostic DT check and the kernel placement step respectively. Each label precedes its named operation. |
| R2 16 | Aura prepared a kernel entry and completed its final NVMe shutdown check. USB/display/MMU teardown and the actual branch still follow. Framebuffer teardown can clear these lines. |
| Linux PID 1 or collector summary | The unchanged Linux collector still prints RAM1. Capture its banner and the preceding RAM2 loader mark in the same uninterrupted test. Record workers by core type, RAM checksum, timers and liveness. |

For a separately released native test, get the full panel and independent timer in frame before the human selects the Lab. Keep the panel readable from selection through the first outcome. End the attempt on the first unexpected return to the Apple logo, explicit refusal, completed summary or the agreed 120-second limit. Record the last readable line and elapsed time. A short-lived line can disappear between camera frames.

## Physical next step

The next physical visit under the existing RAM1 plan is the **stock Lab return**. Use the named Lab's paired Recovery and Apple Startup Security Utility. Make sure the utility identifies **iLinux Boot Lab** before selecting Full Security for that volume. Complete the stock 26B131 Lab desktop check, then return to Macintosh HD and restore its saved default. From Macintosh HD the existing stock verifier checks both policy modes and an absent custom Lab reference. A refusal leaves stock restoration unverified. Keep Macintosh HD at Full Security throughout. [Reviewed stock-return instructions](../../native/boot/26b131-j716c-ram1-enrollment.md#restore-the-stock-lab)

RAM2 is an offline candidate. Its separate enrollment tools bind the new digest, require a distinct Lab file and verify the installed RAM2 independently. Physical staging, enrollment and testing await stock return and a separate release. Once this Mac produces a native CPU/RAM summary, use the matched Omarchy root for compositor, menu and key-to-screen timings, then compare CPU throughput, memory bandwidth and energy per completed workload on this Mac. The community already reports a working J716c setup. [J716c owner's report](https://github.com/betizzel/omarchy-m5/issues/12) · [Exact-board stack pins](../../native/stack/j716c-community/README.md)
