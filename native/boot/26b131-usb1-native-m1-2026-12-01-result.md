# USB1 M1 physical sender result — December 1, 2026

**Observed: native Linux PID1 and completed RAM diagnostic, with one online CPU.**
The private video confirms the J716C-26B131-USB1 PID1 banner and COLLECTION
COMPLETE panel. The 64 MiB RAM checksum, available worker's timer and 60
heartbeats pass. Only one Performance core is online/exercised; the overall
18-worker CPU check fails. The one actual M1 sender invocation also passes full
readback/vector acknowledgement and exits 0 after 4.687 seconds. The owner
confirms Macintosh HD desktop/default return. Omarchy/GPU/performance are untested.

The owner previously reported that M5's exact installed readback passed
phase_verified=true, exact_usb1=true, Original Full, Lab Permissive, Lab kernel
CTRR Enabled and Macintosh HD saved as default. Raw readback was not supplied to
M1. Source/payload/dependency qualification and six original supervisor/16
synthetic identity methods are recorded in the [readiness report](26b131-usb1-sender-m1-2026-12-01-ready.md).

The first consumed sender receipt stopped during cached host discovery after
70.765 seconds, child exit 2. Its only events were WAITING_FOR_PRIMARY and
SENDER_EXCEPTION_STOP. No primary selection, upstream sender entry, port open,
payload transfer or vector occurred. The privacy filter did not retain this
exception's class or message; the cause remains **Unknown**. This is not evidence
of a Linux or firmware failure. The original 90-second supervisor deadline did
not fire.

M1 instructed return, but the owner reported **USB controller ready**, declined
that return and explicitly requested **try again**. This authorizes the fresh sender attempt;
it is not an automatic retry or a reset of the consumed receipt. One bounded
cached-registry check, with no port open or target request, then found two serial
children and exactly one matching primary with a character-device node. It
completed in 0.019 seconds. This does not explain the earlier exception.

M1 instructed a fresh independent 120-second timer and continued whole-panel
recording, leaving M5 in place; no second Lab selection was instructed. The
unchanged qualified supervisor used a new receipt and one 90-second outer
process-group deadline. Recorded stages, in M1 monotonic seconds from the child
event stream's start:

| Event | Seconds |
|---|---:|
| Waiting for primary | 0.077 |
| Primary metadata selected | 0.098 |
| Sender entered once | 0.098 |
| Proxy setup reached | 0.300 |
| Board and staging guards passed | 1.045 |
| Full submitted-image readback verified | 4.609 |
| Vector call entered | 4.687 |
| Vector acknowledgement returned | 4.687 |

The retained source payload is 18,377,034 bytes with SHA-256
313cffae2b60a913c6468b722063c1880a233dcd344b78bc75568c733e528f72.
The submitted image has the live run-base patch and four appended zero bytes.
The qualified full-readback function compared **all 18,377,038 submitted bytes**
in 64 KiB chunks before the vector path. Submitted/source hashes are consequently
different by design; the submitted hash and live addresses were not retained.
The vector acknowledgement is supported by qualified sender exit 0 after the
readback and vector-call events. No next-stage query or raw console capture was
requested. These timestamps include bootstrap and preparation; they are not a
standalone USB throughput or Linux performance measurement.

The recorded board guard is source-defined to require Mac17,6/J716c/T6050, EL2,
revision-3 BootArgs, parked secondary cores and admitted inherited memory spans.
Upstream bootstrap includes heap setup and a PMU panic-counter reset. The actual
sender was run once; the failed discovery receipt never entered it. No new
enrollment, security/default change, M1 restart, reconnect or resend was performed
by M1. Source/member pins, the rendered sender and 23 earlier closed enrollment
files remained unchanged after the first stop. Media/raw identifiers/proprietary
data remain local and are not published.

At the observation limit, M1 instructed power-off and return to Macintosh HD,
without another Lab boot. The owner confirms both desktop and saved-default
selection. M1 did not independently query the saved default. Both private
native-session receipts are now closed and hash-inventoried; neither consumed
receipt was reset. All 244 upstream source members, the rendered sender, retained
payload and 23 earlier closed enrollment files still verify unchanged.

The newly found recording was ingested separately after the physical-session
receipts were closed. Their earlier unreviewed/not-received video fields are
superseded by this review, without changing frozen receipts. The 224.268-second,
1920x1080 recording was inspected at 45 distinct requested times, including
one-second samples through the CPU-start/PID1 transition and diagnostic end.
The two audio tracks were not analyzed. Media, frames, their hashes and local
paths stay private; no video or image is pushed.

| Observed result | Evidence in video |
|---|---|
| Stage2 secondary start fails | At 136–137 s, CPUs 1–17 report Failed |
| Device tree reduced afterward | At 138 s, CPU-map pruning and one-core summary |
| Linux PID1 starts | At 139–140 s, exact USB1 marker and LINUX PID 1 STARTED |
| Linux kernel | 7.3.0-j716c-bringup-unified |
| Loaded OS-loader | mBoot-20457.41.3, collector MATCH |
| Storage census | block_class=0, block_numbers=0; onboard ANS DT DISABLED |
| Online/exercised CPUs | 1 online, 1 worker passed; logical CPU 0 |
| Performance cores | 1 online / 1 worker passed, of 12 expected |
| Super cores | 0 online / 0 workers passed, of 6 expected |
| Overall worker check | FAIL, 1 of 18 expected workers |
| Available worker timers | PASS; reported worker overlap 250 ms |
| 64 MiB RAM checksum | PASS |
| Liveness | Advancing heartbeat records, then 60/60 and COLLECTION COMPLETE |
| Core-ID ambiguity/offline workers | Both reported counts 0, for observed workers |
| Final panel | Clearly readable at 210 and 224 s |

The video contains advancing heartbeat/progress records between the PID1 and
completion panels, not just a static final image. The collector's finite 64 MiB
check is not a full-memory test or bandwidth benchmark. Timer PASS applies to the
one worker actually run. Zero DT-ID ambiguity does not mean 18 CPUs were present.
The storage census is the diagnostic's two Linux interfaces and DT classification,
not a measurement of physical storage bus activity. The full clip includes the
earlier first-stage wait; its total duration is not a single timed Linux run.

**Next owner: M5, offline analysis.** The first missing boundary is now visible:
the shipped Stage2 reports secondary-start failures and prunes the CPU map before
Linux enters with one core. Audit that exact Stage2 CPU-start path and inherited
state against its pinned sources, including why failed cores are removed from
the handed-off tree. The underlying reason for those start failures remains
Unknown; this does not establish a firmware prohibition. Keep the working USB1
pair and these receipts intact. No further send, Lab selection or new experiment
is authorized by this report itself.
