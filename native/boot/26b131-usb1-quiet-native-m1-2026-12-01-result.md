# USB1 quiet Stage2 native comparison — December 1, 2026

**Result: transfer/vector PASS; owner reports one CPU online and the same failed
secondary-start messages.** The quiet-console change did not improve the observed
online CPU count. The owner ended the recording early and confirms Macintosh HD
desktop/default return. Fresh collection completion, worker breakdown, RAM, timers
and heartbeat completion are unconfirmed; the full baseline recording remains
separate evidence.

M1 pulled M5 handoff 295fee0. Exact private intake and offline preflight passed;
nine supervisor methods and 16 synthetic identity methods passed with zero USB
discovery/port opens during preparation. The [M1 readiness report](26b131-usb1-quiet-m1-2026-12-01-ready.md)
records the review. Existing working USB1 enrollment was reused. The owner
requested this new trial and confirmed recording, direct USB cable, independent
120-second timer and unplugged external storage/SD cards before the one Lab
selection cue. No new enrollment or security change was performed.

The tested complete file is **18,377,034 bytes**, SHA-256
**81aa06e0dfa6bb9225e213f6cb1509aa961caad555deca491fa069ad504d6979**.
The 4,063,232-byte quiet Stage2 matches
9c29c777dcd400e3f40b52e08059a74ea243d59c7698b1dfb319b29ff8f84c1d.
The remaining 14,313,802 bytes, covering the supplied Linux payload, are
byte-identical to the consumed baseline. Exact [upstream patch](https://github.com/aurora-silicon/aura/commit/cca5c6c216c4eb4a0e80841a6a61aaf03fc36d88)
digest and artifact header/markers were checked as data. Producer baseline
rebuild and nine simulation cases remain attributed to the M5 handoff, not
repeated or claimed as native multicore success by M1.

After the owner reported **USB controller ready**, M1 ran the qualified quiet
sender once, bound to that exact new hash. A fresh consumed receipt used the
90-second process-group deadline, checked against the remaining observation
budget with a five-second margin. No previous receipt was reset. Monotonic event
times from the child event stream:

| Event | Seconds |
|---|---:|
| Waiting for primary | 0.074 |
| Primary metadata selected | 0.095 |
| Sender entered once | 0.096 |
| Proxy setup reached | 0.279 |
| Board/staging guards passed | 1.030 |
| Full submitted-image readback verified | 4.624 |
| Vector call entered | 4.702 |
| Vector acknowledgement returned | 4.703 |

Child exit **0**. All **18,377,038 submitted bytes** were compared before vector;
this includes the live run-base patch and the sender's appended zero word.
There was no next-stage query, raw serial capture, reconnect or resend. Device
paths/registry identifiers stayed in memory. Existing bootstrap includes heap
setup and PMU panic-counter reset, as qualified for the baseline.

The owner reported the Linux panel's **CPUs online = 1** and then stated that
the same failed-start messages appeared. No new clip was received/reviewed by
closure. The exact failed range, primary check-in lines and fresh worker counts
by type are therefore **human observation / independently unverified**, rather
than copied from the old video. Recording ended early; collection completion and
fresh RAM/timer/60-heartbeat results remain **Unknown**. The earlier baseline's
one Performance worker, timer, 64 MiB checksum and 60 heartbeats PASS remain valid
for that consumed run only. No Omarchy/GPU/performance result is claimed.

The owner confirms the usual Macintosh HD desktop and Macintosh HD selected in
Startup Disk. M1 did not perform an independent saved-default or policy query.
No additional Lab selection or sender invocation is queued. All earlier frozen
evidence and the original payload remain intact; raw media/binaries stay private.

**M5 next: offline first-stage/inherited-state comparison.** Per the
[decision table](26b131-usb1-quiet-core-comparison.md#m1-handoff), stop console-only
and timeout-only variants. Compare the successful same-board report's installed
first stage and inherited CPU state with this enrolled USB1 chain, separating
known source identity from unknown installed bytes/state. Qualify an observation
that distinguishes early secondary entry from failure to publish its shared
acknowledgement before proposing another boot. The underlying reason remains
Unknown; this run does not prove that secondary cores never execute or that
firmware prohibits their startup. A new experiment is not authorized by the
report itself.
