# USB1 stock-preflight follow-up and safe return — 2026-12-01

**Human-reported:** the read-only mounted-root snapshot query returned **0**.
The owner then confirmed the usual Macintosh HD desktop and Macintosh HD
selected as the default in Startup Disk after the instructed restart.

This completes the pending diagnostic/return observations in the
[original staging refusal](26b131-usb1-stock-refusal-m1-2026-12-01.md), published
at `e508119`. That report remains unchanged as publication-time evidence.

## Diagnostic scope

The first diagnostic photo shows `- plist` split into separate arguments.
`diskutil` printed usage and returned 1; that result does not qualify the root
query. The corrected command omitted the option:

```sh
/usr/sbin/diskutil apfs listSnapshots / >/dev/null; echo $?
```

The owner reported **0**. Output was discarded; no raw snapshot metadata,
identifiers, snapshot membership or plist schema was captured. This establishes
reported success for the mounted-root query without `-plist`, not success of a
repaired stager. The original underlying-System-device call's photo-observed
mount-point-required error **-69854** remains a separate result.

M5 still needs to qualify the mounted-volume query with the required output
format and bind the running snapshot using the actual identifier/member fields.
Add the unmounted-device refusal fixture and preserve the guard before
persistent Lab staging/publication. Regenerate script, archive and copy-command
pins before a new handoff. No old live command was repaired or repeated by M1.

## Return and closure

The owner confirmed Macintosh HD desktop/default after being instructed to use
System Settings → General → Startup Disk → Macintosh HD, authenticate and
Restart. This is human confirmation, not an independent M1 saved-default or
final-policy readback. M5 may qualify the return state read-only.

The old copy server was already stopped with exit 0, its owned process absent
and listener closed. The private session is now closed: 26 evidence files
frozen; 918 prior preservation checks across 26 groups remain unchanged. These
are preservation checks, not test cases or unique-file counts. No consumed
receipt was reset. Photos, transfer binaries and private paths stay ignored.

The stock invocation did not reach persistent Lab staging/publication by the
reviewed control flow. Its temporary outer ZIP unpack is recorded separately;
cleanup was not independently inspected. **USB1 enrollment, physical USB
transfer and native USB1/Linux execution remain NOT RUN.** No restore writer,
Recovery enrollment, retry or new native cue follows from this result. M5 owns
the offline correction and next pinned proposal.

See [machine-readable follow-up](26b131-usb1-stock-return-m1-2026-12-01.json).
