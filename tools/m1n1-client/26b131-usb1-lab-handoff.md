# USB1 on J716c · M1 and M5 handoff

Use this handoff for the community USB Stage 1 on the 26B131 Lab. RAM2 last showed `R2 10 START CORES`. The new first stage brings up the USB proxy before the second stage attempts to start Linux. M1's previous review covers the two source identities. The [offline evidence](../../native/boot/26b131-usb1-rehearsal.md) covers this package and the two disposable-disk boots.

## Before M5 shuts down

1. M1 stays running. The owner privately supplies **USB1-for-M1.zip** (15,177,432 bytes). Its SHA-256 is `caee3b4cb5b9b0694bb58abe53c4f47fdebc31107dc4a17e619dbd2a0dc14f90`. Expand the outer archive once. Keep the inner `ilinux-usb1.zip` intact. In the extracted folder, run `shasum -a 256 ilinux-usb1.zip diagnostic-stage2.bin` and compare **both** with the [receipt](../../native/boot/26b131-usb1-receipt.json). Keep the inner ZIP available for delivery into the stock Lab user's Downloads folder. Git contains the source and receipts. The binaries travel privately.
2. From the repo root, run `/usr/bin/python3 -I -B tools/usb-lab/pages.py build/usb1-m1-copy-pages` once. This writes `stock.html` and `recovery.html` in a new directory and verifies the text a browser will copy against [stock-command.txt](../usb-lab/stock-command.txt) and [recovery-command.txt](../usb-lab/recovery-command.txt). Use M1's existing private copy-page server for those two pages only. Keep the binary-transfer folder separate from the server. Give the owner the two short private URLs. File availability and the ability to paste are the checks needed before shutting M5 down.
3. Keep recording off during all owner authentication. This is a Lab preparation visit. M1 has no reason to restart, probe USB or send anything during stock return or enrollment.

M1 can independently replay the exact local transfer while M5 is in the stock-return visit. The [delivery checker](../../virtualization/jobs/099-aura-usb-offline/check_usb1_delivery.py) takes the extracted transfer folder and the retained graphics source tarball as its two arguments. It verifies the pins and exercises all nine cases in byte buffers using the Python standard library. It opens no USB port. This additional replay need not delay the stock return.

## One stock desktop visit

When the owner is ready for the **Lab-only** stock return, temporarily select **iLinux Boot Lab** in Startup Disk. Shut down the M5, then hold power until startup options appear. Choose **Options → Continue** for paired Recovery. In **Utilities → Startup Security Utility**, select **iLinux Boot Lab**, set that volume to **Full Security**, and boot the stock Lab desktop. Stop if the target is ambiguous. Macintosh HD must stay at Full Security throughout. This uses the [stock return previously exercised on this M5](26b131-ram2-stock-return.md).

From the **stock Lab desktop**, put the untouched ZIP at `~/Downloads/ilinux-usb1.zip`. Copy the stock one-liner from M1, switch to Terminal and paste once. Wait for **USB1 staged and verified on stock iLinux Boot Lab 26B131.** That single line establishes the running Lab snapshot and build, Lab Data pairing, Full policies, cleared custom boot reference, and the staged image hash. Stop on a refusal, record the first line and leave the Mac running. A second copy cannot overwrite an existing kit.

**Go straight from this desktop to the Lab's paired Recovery for enrollment.** Keep the temporary Lab selection for this transition. Once the owner has approved enrollment, select **iLinux Boot Lab → Reduced Security** in Startup Security Utility. In the Recovery browser, copy the Recovery line, close the browser, open **Utilities → Terminal**, and paste once. The line checks and executes the writer already on the paired Lab Data volume. Enter credentials only in Apple's local prompt for the Lab. If a required volume is unavailable or a check fails, stop and report the message. The expected last line starts with **USB1 Apple writer finished**.

## One return for exact readback

After a successful writer result, use Recovery's Startup Disk to restore **Macintosh HD** as default and return there. Confirm the preference actually names Macintosh HD. From the repository directory run this single read-only check.

~~~sh
sudo /usr/bin/python3 -I -B build/usb1-stock-lab-v1/verify_selected.py --expect usb1 --helper build/usb1-stock-lab-v1/classifier/usb1-classify
~~~

Require `phase_verified: true`, `exact_usb1: true`, Original Full, Lab Permissive and Lab kernel CTRR Enabled. The readback checks the installed bytes and policy. The saved default is confirmed separately in Startup Disk. A failed enrollment or ambiguous readback calls for a return to Macintosh HD and a report. The Lab-only stock Full procedure above remains the recovery route.

## Subsequent Linux observation

Only after exact readback and release for a physical trial, use a one-time Lab selection. The independent **120-second** timer starts when the owner selects the Lab. M1 should distinguish the board-matched first-stage USB contact, the single send with full readback and vector acknowledgement, and the panel actually showing **J716C-26B131-USB1** Linux PID 1. End on completion, unexpected reboot, loss with unknown outcome or the timer. Never resend after an uncertain acknowledgement. M1's sender must use the qualified full-readback path under an outer deadline within the remaining observation budget. A physical USB throughput or deadline result is still outstanding.

Record the storage census, loaded firmware, CPU IDs and pinned work/timers on both the 12 Performance and 6 Super cores, 64 MiB RAM checksum and heartbeats. Keep the camera on the whole panel during this selection. A separate Omarchy trial can then use the matched community kernel, renderer and root. The RAM-only diagnostic intentionally excludes disk-backed roots.
