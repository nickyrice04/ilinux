# Stock iLinux Boot Lab recovery check — M1 observation

November 30, 2026. Source handoff `68b969f`; temporary startup-disk authorization
recorded at `d7755b0`. **STOCK_LAB_BOOT_AND_ORIGINAL_RETURN_HUMAN_CONFIRMED.**

## Human-observed sequence

1. The human initially described only Macintosh HD as available, then clarified
   that Startup Security Utility explicitly named iLinux Boot Lab and required
   it to be the startup disk to change its security policy. This is not evidence
   that the Lab was absent. The first return instruction was superseded by
   holding the prompt and clarifying the permitted default-disk scope.
2. The human explicitly authorized temporarily choosing the existing Lab as
   default to enter its paired Recovery, the already approved one Lab-only GUI
   Full Security change and one stock Lab boot, then Macintosh HD return/default
   restoration. Macintosh HD's security policy was excluded from changes.
3. With the Lab selected in Startup Disk, the human reported a Restart control.
   After the one Restart instruction and Recovery selection if needed, the
   human reported the Recovery utilities window. Whether the earlier custom-
   kernel error recurred in this intermediate transition was not reported.
   No independent default-disk or Recovery-pairing readback was collected.
4. After the named Lab -> Security Policy -> Full Security GUI instructions,
   the human reported: “Lab Full Security change completed successfully.” This
   is human confirmation, not a new M1 policy query or raw result capture.
5. Apple-menu Restart returned to Startup Options with Macintosh HD, iLinux
   Boot Lab and Options. M1 then directed one iLinux Boot Lab -> Continue
   selection. The human reported a macOS login or desktop.
6. The human ran the requested bounded read-only Terminal checks and reported:

   | Field | Human-reported value |
   | --- | --- |
   | Volume Name | iLinux Boot Lab |
   | ProductVersion | 27.2.1 |
   | BuildVersion | 26B131 |

   This confirms a running stock Lab system at the selected OS build as human
   evidence. No screenshot, raw command output or independent M1 target read
   was received.
7. M1 instructed shutdown, one-time Macintosh HD startup, and restoration of
   Macintosh HD as default through Startup Disk, including any requested normal
   authentication/Restart. The human then confirmed **“Macintosh HD desktop and
   default restored.”** Desktop return and default restoration are separately
   represented in the result, both supported by that explicit reply.

## Scope and limits

The stock Lab boot checkpoint passed as human-reported evidence. This does not
qualify boot021, Aura entry, a custom-object install or native Linux on the new
firmware. It does not identify what Apple's GUI did to the earlier missing
custom reference. The final selected-object/policy state, loaded Lab OS firmware,
GPU/DCP firmware and paired Recovery identity were not independently measured.
M5's earlier shared mBoot20457.41.3 observation remains attributed to its record.
Original Full Security remains the prior M5 report and the explicit no-change
scope; M1 has not run a new post-event Original policy query.

No M1 restart, target command, server, USB/proxy, image enrollment, installer
retry, erase, volume change or spent-receipt replay occurred. Linux kernel/PID1,
online-CPU/liveness, native Linux version, physical USB, SMP, GPU and performance
checks remain **NOT RUN**. Prior receipts and evidence remain preserved.

M5 next: reconcile the Lab selected-object, runtime-firmware and policy evidence
before proposing a separately reviewed custom boot. The stock Lab startup and
Macintosh HD desktop/default return are complete as human reports. No further
physical action, automatic retry or Linux cue follows from this report.
