# USB1 on J716c · M1 and M5 handoff

Use this handoff for the community USB Stage 1 on the 26B131 Lab. RAM2 last showed `R2 10 START CORES`. The new first stage brings up the USB proxy before the second stage attempts to start Linux. M1's previous review covers the two source identities. The [offline evidence](../../native/boot/26b131-usb1-rehearsal.md) covers this package and the two disposable-disk boots.

## Stock staging v3 after the publication-helper refusal

1. At the owner's request, M1 repaired the v2 publisher and prepared **ilinux-usb1-stock-v3.zip** (696,424 bytes), SHA-256 `78acddc3797b00218c487a94273325197a4cbe89e7575712d4a0068aaa8ceb2a`. The owner remains at the stock Lab desktop; no extra restart is needed. Keep the ZIP intact for that user's Downloads folder. The [v3 receipt](../../native/boot/26b131-usb1-stock-v3.json) pins all four members and commands. Image/writer/Stage 2 remain unchanged. See the [v2 refusal and repair report](../../native/boot/26b131-usb1-stock-v3-m1-repair-2026-12-01.md). Older visits remain consumed.
2. From the repo root, run `/usr/bin/python3 -I -B tools/usb-lab/pages.py build/usb1-m1-copy-pages-v3` for a new preparation. M1's current v3 session already serves the verified pages; do not replace or duplicate it. Compare served text against [stock-command.txt](../usb-lab/stock-command.txt) and [recovery-command.txt](../usb-lab/recovery-command.txt). Give the owner a distinct short stock-v3 URL. The stock text names the v3 ZIP. Enrollment text is byte-identical. Keep the binary folder separate from the server.
3. M1 stays running. Keep recording off during owner authentication. USB transmission and the 120-second observation belong to the later physical test.

M1 can use the [original delivery checker](../../virtualization/jobs/099-aura-usb-offline/check_usb1_delivery.py) with the preserved v1 transfer folder and pinned graphics archive for an optional offline replay. The v2 stock fix changes none of its USB inputs.

## One stock desktop visit

The owner is already at the stock Lab desktop after v2's publisher refusal and has requested the replacement there. Stay at that desktop. Macintosh HD stays at Full Security. If the owner has instead returned to Macintosh HD, use one-time Startup Options → iLinux Boot Lab → Continue to reach the stock Lab; a new security change is not needed for staging.

From the **stock Lab desktop**, put the untouched ZIP at `~/Downloads/ilinux-usb1-stock-v3.zip`. Copy the v3 stock line from M1, switch to Terminal and paste once. Wait for **USB1 staged and verified on stock iLinux Boot Lab 26B131.** That line establishes the running Lab snapshot and build, Lab Data pairing, Full policies, cleared custom boot reference and staged image hash. The no-write publisher probe must also pass before Lab copies begin. On refusal, record the first error and leave the Mac running.

**Proceed directly from this desktop to the Lab's paired Recovery once staging succeeds and the owner approves enrollment.** From the Lab desktop, temporarily select **iLinux Boot Lab** in Startup Disk. Shut down, hold power for startup options and choose **Options → Continue**. In Startup Security Utility select **iLinux Boot Lab → Reduced Security**. In the Recovery browser copy the Recovery line, close the browser, open **Utilities → Terminal** and paste once. The line checks the writer already on Lab Data. Authenticate only in Apple's local prompt for the Lab. Stop on an ambiguous target or a refusal. The expected completion line starts with **USB1 Apple writer finished**.

## One return for exact readback

After a successful writer result, use Recovery's Startup Disk to restore **Macintosh HD** as default and return there. Confirm the preference actually names Macintosh HD. From the repository directory run this single read-only check.

~~~sh
sudo /usr/bin/python3 -I -B build/usb1-stock-lab-v1/verify_selected.py --expect usb1 --helper build/usb1-stock-lab-v1/classifier/usb1-classify
~~~

Require `phase_verified: true`, `exact_usb1: true`, Original Full, Lab Permissive and Lab kernel CTRR Enabled. The readback checks the installed bytes and policy. The saved default is confirmed separately in Startup Disk. A failed enrollment or ambiguous readback calls for a return to Macintosh HD and a report. The [Lab-only stock Full procedure](26b131-ram2-stock-return.md) remains the recovery route.

## Subsequent Linux observation

Only after exact readback and release for a physical trial, use a one-time Lab selection. The independent **120-second** timer starts when the owner selects the Lab. M1 should distinguish the board-matched first-stage USB contact, the single send with full readback and vector acknowledgement, and the panel actually showing **J716C-26B131-USB1** Linux PID 1. End on completion, unexpected reboot, loss with unknown outcome or the timer. Never resend after an uncertain acknowledgement. M1's sender must use the qualified full-readback path under an outer deadline within the remaining observation budget. A physical USB throughput or deadline result is still outstanding.

Record the storage census, loaded firmware, CPU IDs and pinned work/timers on both the 12 Performance and 6 Super cores, 64 MiB RAM checksum and heartbeats. Keep the camera on the whole panel during this selection. A separate Omarchy trial can then use the matched community kernel, renderer and root. The RAM-only diagnostic intentionally excludes disk-backed roots.
