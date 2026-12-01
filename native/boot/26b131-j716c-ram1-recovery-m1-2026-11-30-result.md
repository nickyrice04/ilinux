# RAM1 Recovery guard refusal and Macintosh HD return

November 30, 2026. Based on main 1d86534. **GUARD_REFUSED_BEFORE_ENROLLMENT;
MACINTOSH_HD_DESKTOP_AND_DEFAULT_CONFIRMED.** This is a Recovery admission
failure, not a Linux boot failure. Native RAM1 Linux is **NOT RUN**.

## Observed sequence

The authorized handoff at 4826b24 reported the exact private RAM1 candidate
staged on Lab Data and the temporary Lab default prepared by M5. Human entered
Recovery, clearly identified iLinux Boot Lab, and confirmed choosing Reduced
Security with both optional kernel-extension controls unchecked. These are
human GUI observations; M1 did not query M5 policy or operate its GUI.

The original 7,892-byte paste showed repeated fragments in three photos. Input
corruption versus Terminal rendering remains Unknown. The human reported no
exact-file marker, Apple writer/authentication prompt or completion marker.
Cancellation and a fresh window were instructed; no writer outcome is inferred
from the paste display alone.

The first short launcher downloaded all 7,892 bytes but stopped at missing
`/usr/bin/openssl`, before executing the downloaded file. The owner-run
read-only capability command reported `/sbin/sha256`. The corrected short
launcher used that tool, required exact script SHA-256 and bash-n, then ran the
unchanged reviewed file. No enrollment flag, target or guard was altered.

The final photo explicitly shows:

> RAM1 enrollment stopped at Macintosh HD Full Security. Keep the Linux test on hold.

The source ordering places this refusal after the named internal volume,
Lab 26B131, group separation, container/role and read-only policy-command
checks. It is before the Lab Reduced/pairing check, staged private-candidate
file/hash check, final target check, verification marker and Apple enrollment
command. Therefore the candidate's fresh Recovery hash check and Apple writer
are **NOT RUN for this verified file invocation**. The earlier M5 staging
hash is attributed to its handoff, not a completed Recovery verification.

M1 instructed no repeat, restore command or further security change, and
manual return to Macintosh HD. Human separately confirmed its usual desktop
and default Startup Disk. M1 stopped its owned page server; process absence
and closed listener verified. Recording stayed off; no Linux selection cue,
M1 restart or USB/proxy action occurred.

## Policy interpretation and next M5 work

The refusal means the Recovery parser could not establish Original Full. It
does not distinguish a policy mismatch from an unrecognized output format.
Actual policy text was not captured. Macintosh HD's current Full status is
therefore **UNCONFIRMED by this check**, not evidence that its policy changed.
Lab Reduced is supported by the human GUI result; there was no final policy
query or stock Lab Full restoration in this visit.

A six-case pure offline comparison found one concrete vocabulary difference:
`Security Mode: Full (smb0): false` is accepted as Full by the desktop checker
and refused by the Recovery wrapper. Full, Full Security, absent and zero
fixtures pass both; a Reduced fixture does not establish Full. This is a
reproducible code discrepancy, but it explains the native stop only if Recovery
actually emitted the false form. That native format and root cause remain
**Unknown/Hypothesis**, not a diagnosis. No production parser was repaired or
weakened, and no live policy command ran on M1.

M5 next: a bounded read-only check of both named policy modes and Lab custom
reference from Macintosh HD, retaining actual formatting privately, then
independent offline qualification of the exact Recovery parser. Keep Original
Full outside any write scope. Do not repeat enrollment, reapply security,
restore boot021, select Lab or restart automatically. Review policy state and
any necessary Lab stock return before a separate human-started continuation.

Selected RAM1 readback, firmware/Aura entry, Linux/kernel/PID 1, online/exercised
CPU counts, RAM checksum and measured 60-second liveness remain **NOT RUN**.
No performance or firmware-prohibition conclusion follows. Stock Lab rescue
this visit is **NOT RUN**; Macintosh HD return/default success is separate.

## Preservation

523 earlier, 17 closed stock/inline and 36 retained RAM1 review files verify
unchanged, including consumed receipts. Current private session is closed and
its retained files are hashed in an ignored closure inventory. No private image,
raw policy, media, personal identifier or local server address enters Git.
Earlier page/transport reports remain historical checkpoints, superseded by
this result. There was no automatic retry or spent-receipt reset.
