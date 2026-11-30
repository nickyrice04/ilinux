# Lab installer restart: custom-kernel error and Macintosh HD return

November 30, 2026. Human-observed result, recorded by M1 against main
`163e4a3`. **CUSTOM_KERNEL_BOOT_FAILURE_REPORTED; DESKTOP_RETURN_CONFIRMED.**
This is an installer/startup incident report, not a controlled 31AZ RAM-boot
attempt or an identification of the failing payload.

The human identifies **iLinux Boot Lab** as the installation destination and
states that the M5 agent operated the installer using computer use. M5 owns
that installation record. Its exact application/version, completed operations
and current installed-object/firmware state were not observed by M1; correlate
this result with M5's local evidence rather than asking the human to reconstruct
those details or treating the earlier published baseline as a post-install read.

## Observed sequence

1. The human clicked Restart in the installer. The button was grayed out while
   the desktop initially remained visible. The earlier desktop answer referred
   to this state, not a completed restart.
2. The screen went black, then showed an Apple progress bar. M1 instructed the
   human to keep power connected and the lid open and allow it to finish.
3. The human reported the wording **“custom kernel failed to boot”**, followed
   by choices for Recovery or Startup Disk. This is a typed human description;
   no photo, exact error code, full wording, log or timing was received.
4. M1 instructed **Startup Disk → Macintosh HD → Restart**, with no Lab retry,
   reinstall, security change or Recovery command. In reply to that return
   request, the human confirmed **“yes I have returned.”** The usual desktop
   return is confirmed. No separate Startup Disk settings-page confirmation or
   post-return version/policy query was collected.

## Interpretation and next owner

**Confirmed as human report:** the installer-triggered startup did not complete
normally and the manual Macintosh HD return worked. **Unknown:** the exact
failing boot object, firmware/installer stage, error cause and which installation
steps completed. No Linux kernel text or userspace milestone was reported.

The previous `163e4a3` report observed Lab 26.6.2/25G83 and exact boot021 before
this incident. Those earlier observations do not identify what the later
installer attempted to boot or prove that the payload/firmware stayed unchanged.
The Git handoff still said native restart readiness false; the human's later
M5-managed installation context is not fully represented there. Do not infer
that its separate authorization was absent, or that the firmware transition
succeeded, from M1's incomplete view.

M5 next: correlate this error with its installer app/version, selected Lab,
destination/transaction receipts and actual completion state; reconcile that
evidence before proposing a repair. Keep this return and all prior closed
receipts intact. No new boot, installer retry, custom-object replacement,
policy change or restore follows automatically from this report.

M1 ran no launcher, USB handshake, RAM-root transfer, Recovery writer, firmware
update or target query. Native Linux/live target-version/SMP/GPU/performance
checks remain **NOT RUN**; native custom-payload entry is **UNCONFIRMED**.
Original Full Security is the retained prior report, not a new post-event
measurement. M1 made no target settings/security/volume changes.
