# RAM1 v3 Recovery enrollment result — 2026-11-30

**Observed: Apple writer completed. Human Macintosh HD desktop return confirmed.
Exact selected-image readback and independent saved-default verification pending.**

M1 coordinated the single owner-started v3 enrollment using handoff `22bd9eb`
and readiness review `c1a8864`. No production source or command changed after
review. The exact reviewed v3 script is 9,390 bytes, SHA-256
`dce9528147770567e11af7d179d6189692cb072cf9436acab13608c08284e3b3`.

## Evidence and limits

The human's Recovery photograph shows these non-identifying milestones:

- The exact-file verification marker names iLinux Boot Lab.
- Apple accepts a valid Mach-O, compresses and wraps the payload, updates the
  Lab boot policy, and prints its installing/done sequence.
- The script prints **RAM1 Apple writer finished** and returns to a shell prompt.

The last marker is reachable only on success of the single reviewed Apple writer
invocation. Thus a successful command exit is supported by the source branch and
photo; no separate numeric writer exit was printed. Authentication completed, but
no account name, credential, raw policy, media or private boot-object data is
retained in this public report or copied into the workspace.

Reaching the pre-writer marker also supports passage of this invocation's guarded
Original Full/Lab Reduced, Lab-paired one true Recovery, absent custom reference,
named-volume bindings and staged exact-file checks. This is inferred from reviewed
control flow; the photo does not contain separate raw policy measurements.

The private staged candidate remains the same 153,190,400-byte RAM1 fileset,
SHA-256 `5a8f3d059a89392c7baad2d56bc53be4b017468df4370a7406daa5148337b578`.
Staged-file verification and writer completion do not prove that the selected
installed bytes decode as exact RAM1, the final policy is correct, or firmware
enters Aura/Linux. Those observations remain outstanding. No Lab boot or
enrollment retry was instructed or reported in this visit.

## Return and closure

The human was directed to quit Terminal and use Recovery Startup Disk →
Macintosh HD → authenticate if requested → Restart. The human confirms the
usual Macintosh HD desktop was reached by that flow. Independent saved-default
verification remains assigned to M5; the human return is not substituted for it.

The owned copy server stopped successfully; its process is absent and port
listener closed. The current session is closed. The prior 523/17/36, 56/2/13,
21/2 and 20/2 pinned groups verify unchanged. No receipt was reset or reused.
No M1 restart, target query, proxy, VM or settings action occurred. Readiness
tests are reused; no unnecessary repeat of the unchanged offline suites.

## M5 next step

On the M5 Macintosh HD desktop, independently check its saved startup default
and perform the already-reviewed read-only selected-image verification from the
repository root:

```sh
sudo /usr/bin/python3 -I -B tools/ram1-enrollment/verify_selected.py --expect ram1 --helper build/ram1-specimen-classifier-v1/ram1-classify
```

Require exact selected RAM1, Original Full, Lab Permissive, Lab CTRR Enabled and
a verified phase, plus Macintosh HD saved as default. Publish the sanitized
result. If writer/readback state fails qualification, hold the boot and follow
the reviewed stock-Lab return plan; boot021 remains unqualified on 26B131.

Only after those gates pass can the separate framed/recorded, timed RAM1 Linux
observation receive its own cue. Do not rerun enrollment. Native Aura entry,
Linux PID 1, CPU workers, RAM checksum, liveness and performance are **NOT RUN**
for this visit. See [the handoff](../../tools/m1n1-client/26b131-ram1-v3-enrollment.md)
and [machine-readable result](26b131-ram1-v3-recovery-m1-2026-11-30-result.json).
