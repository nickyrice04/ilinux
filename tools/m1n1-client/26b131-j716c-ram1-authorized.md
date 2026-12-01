# RAM1 authorized Recovery handoff

**First startup is into Recovery.** The owner approved one RAM1 enrollment on
iLinux Boot Lab, one later 120-second Lab test, and the separate stock Lab
rescue. Keep Macintosh HD at Full Security. M1 stays running and observes the
sequence. Keep recording off during Recovery and authentication.

RAM1 was staged as one private file on M5 Lab Data. Startup Disk selected
iLinux Boot Lab as a temporary default and a separate read-only check agreed.
M5 had not restarted when this handoff was prepared.

## M5 first startup

1. Shut down M5 from the Apple menu. Once it is off, hold the power/Touch ID
   button until Startup Options appears. Choose **Options → Continue**. If
   asked to choose a system, choose **iLinux Boot Lab** and authenticate on
   M5. Keep the password in the local prompt.
2. In **Utilities → Startup Security Utility**, confirm the selected target
   says **iLinux Boot Lab**, then choose **Reduced Security** for that
   system. Leave the optional kernel-extension controls clear. Stop if the
   target is ambiguous or only Macintosh HD is shown.
3. Use the [complete Recovery paste block](../../tools/ram1-enrollment/enroll_recovery.sh).
   Open its raw text, copy the whole block, close the browser, then paste it
   into **Utilities → Terminal**. Keep recording off. The block checks
   the named volumes, Lab 26B131, Original Full Security, paired Lab
   Recovery, the absent prior custom reference and the staged file’s exact
   hash before one Apple Mach-O enrollment. When Apple prompts for an
   installation, choose iLinux Boot Lab. If a named volume is locked or
   unmounted, use Disk Utility to unlock or mount that existing volume
   before opening Terminal. If Recovery still cannot identify it, report
   the exact stop. Keep the volume names and paste block intact.
4. Wait for the Apple writer. The 120-second test clock starts on a later
   startup, after selecting the verified RAM1 Lab entry. If the writer
   completes, choose **Macintosh HD** in Recovery’s Startup Disk control
   or use Startup Options to return there. Restore Macintosh HD as default
   and then send M5 the exact result. If the writer refuses, return the
   same way and hold the Linux test.

## After returning to Macintosh HD

The read-only verifier checks the selected Lab payload, Lab Permissive,
Lab Kernel CTRR Enabled, and Macintosh HD Full. Require
`phase_verified=true` for RAM1, as well as a confirmed Macintosh HD
default, before giving the operator a separate Lab startup cue. M1 records
the [observation checklist](26b131-j716c-ram1-observation.md) on the later
test. The [enrollment plan](../../native/boot/26b131-j716c-ram1-enrollment.md)
covers the separate stock Lab rescue and Original default restoration.
