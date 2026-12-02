# Omarchy v6 networking trial: M1 transfer result, December 2, 2026

**Measured: transfer, readback and vector acknowledgement PASS.** The owner
reports USB controller ready and authorizes this networking-only run without
video. One desktop sender consumed one fresh receipt; no resend, reconnect or
framebuffer fallback.

| Check | Result |
| --- | --- |
| Source reviewed | `8c9474cb079e3dcba14461afe6eec35f2f2aa86c` |
| Board/staging guards | PASS |
| Head readback | PASS at 6.632 s |
| Base readback | PASS at 374.514 s |
| Tail readback | PASS at 379.572 s |
| Vector acknowledgement | PASS at 379.735 s |
| Streamed bytes | 2,873,450,058 |
| Supervisor | CHILD_EXITED, child exit 0 |
| Sender deadline | 1,800 s |

Elapsed values are relative to this child sender. The Lab-selection timestamp and
independent timer were not supplied; compliance with the overall 40-minute limit
from selection cannot be established. An acknowledgement alone does not prove
desktop entry or Wi-Fi operation.

**Human reported: Wi-Fi connected on v6.** This follows the request to join once
with `nmtui`, wait up to a minute and run `ilinux-hw-report`. No raw output or
photo was supplied; the IP configuration details are not separately captured.
The prior v4 trial failed repeatedly with `ssid-not-found`; this v6 connection is
a positive result for the combined driver fixes, without isolating which change
resolved the earlier failure. No diagnostic retry was needed or instructed.

**Human reported: browser internet access PASS.** The owner confirms that the
requested HTTPS example page loads in Omarchy. This establishes a usable browser
network path in this session. That initial check did not separately capture DHCP
details, address families, throughput or long-term reliability. The later
owner-requested throughput measurements are linked below.

**Human confirmed: usual Macintosh HD desktop and Macintosh HD default restored.**
The session is closed. Temporary M1 test endpoints are closed and generated local
session keys are deleted. No further native action or SSH rearm was performed.
No independent post-return policy query is claimed.

After the networking result, the owner explicitly requested temporary SSH and
benchmarks before return, superseding the earlier networking-only scope. SSH and
capped CPU/memory/GPU/LAN measurements completed. The one full-frequency phase
stopped on a reported sensor threshold; the safe CPU cap was restored and verified.
The [measurement report](26b131-usb1-omarchy-v6-baseline-m1-2026-12-02.md) records
results and limitations. No Recovery visit, enrollment, policy, firmware, volume
or saved-default change was performed by M1. The owner also requested a short
[TCP/latency follow-up](26b131-usb1-omarchy-v6-network-m1-2026-12-02.md), which
completed before return. Its queueing inference and path limitations remain
qualified; internal N1 utilization is unmeasured.
USB-C Ethernet remains unavailable in this image. No additional native selection
or automatic fallback follows from this receipt.

The [offline review](26b131-usb1-omarchy-v6-m1-2026-12-02-review.md) records both
exact kits, 38 source-listed add-on entries, fixed-module identity, both preflights,
21 passing sender tests and image-tool limitations. All 374 prior evidence files
across 18 frozen inventories and 30 current source pins were checked unchanged
during this transfer. Full fixed-label events are in the adjacent public JSON;
raw device output is neither retained nor published.
