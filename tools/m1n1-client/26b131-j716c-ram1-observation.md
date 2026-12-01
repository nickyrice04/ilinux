# RAM1 observation and return checklist

**Planning only.** Review this with both Macs running normally. Use it during
a later owner-approved RAM1 test after the Lab enrollment and stock recovery
procedure has been reviewed.

The M1 [source review](../../native/boot/26b131-j716c-ram1-m1-offline-2026-11-30.md)
passed at `982c5fd`. A separate, read-only M5 audit parsed the actual Mach-O
and verified the embedded loader, Image, DT, initramfs, boot arguments and
padding against the [producer evidence](../../native/boot/26b131-j716c-ram1-offline-2026-11-30.json).
The private file is 153,190,400 bytes, SHA-256
`5a8f3d059a89392c7baad2d56bc53be4b017468df4370a7406daa5148337b578`.
M1 did its source review without the private file. The file stayed on M5.

## Observe one boot

- Confirm current framing and exposure, then confirm the camera is recording
  before the Lab boot cue. Keep authentication and personal screens out of
  the recording. Start a separate stopwatch when the owner selects the Lab.
  The proposed maximum observation window is 120 seconds after selection.
- Record Aura entry, Linux PID 1, and the completion panel if each appears.
  Record any tagged refusal and the last confirmed stage. Refusals include
  `WRONG BOARD`, `UNEXPECTED BOOT OPTIONS`, `OS LOADER MISMATCH`,
  `FINAL DT REJECTED`, `ANS SHUTDOWN STOPPED`, `DISPLAY HANDOFF STOPPED`,
  and `LINUX HANDOFF STOPPED`. The early board check can stop before the
  display is initialized. Blank or unreadable output leaves the stage unknown.
- Keep online and exercised CPU counts separate, with both core types,
  unknown or departed counts, timer and RAM results, and loader and ANS
  status. Treat the completion panel's displayed 60 seconds as the nominal
  number of heartbeat iterations. Use monotonic timestamps if visible,
  or the difference between video timestamps for the first and last readable
  heartbeat milestones. Label a PID 1-to-completion measurement separately.
  If neither timing source is readable, record elapsed heartbeat time as
  unmeasured.
- End the attempt at a refusal, a readable completion, or the owner-approved
  deadline. An unexpected reboot also ends the attempt. Avoid a second
  Lab selection in the same test.

## Return

If the test system is unresponsive, Apple documents holding the power button
until the Mac turns off, then holding it again to reach Startup Options.
Choose **Macintosh HD** for the manual return. Verify arrival at its desktop
and restoration of its usual startup default as separate outcomes. The Lab's
stock rescue is a separate operation. [Apple startup options and shutdown](https://support.apple.com/en-sg/102518).

Any temporary default change for paired Recovery belongs in the fresh Lab
authorization. Macintosh HD’s Full Security policy is outside the lab scope.
The previous stock recovery is the evidence for the Lab rescue, and boot021
functionality on 26B131 is unverified. [Apple paired Recovery requirements](https://support.apple.com/en-mide/guide/security/sec4cf9d63a6/web),
[observed stock recovery](../../native/boot/26b131-stock-lab-recovery-m1-2026-11-30.md).
