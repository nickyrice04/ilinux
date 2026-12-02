# Omarchy v7 WFI: M1 native transfer, December 2, 2026

**Measured: one transfer, all readbacks and vector acknowledgement PASS.**
**Human reported: Omarchy desktop reached.** Source `84d86c2`, independent
review `ccdb8ce`, profile `desktop-wfi`. One fresh receipt was consumed once.

| Event | Seconds from sender start |
| --- | ---: |
| Head readback verified | 6.861 |
| Base readback verified | 374.570 |
| Tail readback verified | 379.744 |
| Vector acknowledgement | 379.907 |

Streamed 2,873,486,822 bytes; child exit 0. No resend, reconnect, automatic fallback,
Recovery visit, enrollment, policy, firmware, partition or saved-default change
was performed by M1. Original Lab-selection time remains unverified.

The owner confirms the Omarchy desktop after this handoff. The supplied hardware
report photo shows all 18 CPUs online, the kernel-reported WFI idle path enabled,
and the thermal manager OK: hotspot **41.3 C**, manager ceiling **1992 MHz**, fans
**0/0 RPM**. Actual per-cluster ceilings are **1992/1980/1992 MHz**, versus maxima
4380/4608/4380. Wi-Fi is connected and the clock is set from the network.

The report shows 15 OK / 2 not OK, with no failed systemd units. Sound support and
nftables remain absent; internal SSD invisibility is intentional. The GPU row names
aurora and prints GL 3.2 without a renderer string; that line alone does not prove
a rendering regression. The dedicated GPU probe remains unrun.

This observes the kernel's selected WFI path and safe-default manager operation.
It does not independently measure physical idle residency, reduced power, sustained
idle correctness, full-load throttling or fan response. Fans at zero at this idle
temperature do not establish a failure. The earlier loaded 101.3 C reading is not
a comparable idle-power measurement.
At the hardware-report photo, no benchmark or new SSH service had run yet. The approximately 50-minute
combined measurement suite is not inferred from the ready cue.

Next: agree the duration for a bounded thermal qualification and GPU probe.
Verify actual ceilings and use an outer runtime guard before full-range load. The [offline review](26b131-usb1-omarchy-v7-m1-2026-12-02-review.md)
records exact artifacts and limits. Macintosh HD desktop/default return is pending.

## Authorized measurement extension

The owner explicitly approves up to 35 additional minutes in this existing RAM
session: temporary key-only SSH, one thermal qualification and one GPU probe.
No baseline, new boot or fallback is included. The verified short SSH page is
prepared; no load has started. The outer guard has a 1500-second thermal tool
cap and 300-second GPU cap, shortened further to fit the remaining visit. It
checks live sensor state, actual ceilings and 112 C, then requests and reads back
the safe ceilings. Synthetic controller checks cover stale state, ceiling
mismatch and temperature-stop paths without executing a host benchmark.

The first SSH page expired while awaiting bootstrap. No callback, M1 SSH admission
or load test occurred; local keys were automatically deleted and the listener
closed. At the owner's request, the short page was restarted with a fresh key and
command, then both HTTP responses were byte-verified. Existing approved thermal
and GPU scope is unchanged; no target setup or test is inferred from page readiness.

Temporary key-only SSH is now admitted for the approved extension. Live checks
confirm both kernel WFI enablement messages, all 18 CPUs, exact installed tool
and benchmark hashes, a fresh manager state, hotspot 38.321 C, and actual safe
cluster ceilings 1992/1980/1992 MHz. Linux uptime at admission was 4231.54 s; this
is not a claim of continuous monitoring during the owner's absence. The single
thermal qualification is running under its 1500-second outer guard and a separate
1520-second service limit with root safe-ceiling cleanup. GPU probe has not run.

## Monitoring interrupted; thermal run stopped

M1's source address and route changed during the qualification. SSH then rejected
the same key with public-key authentication failure: its temporary configuration
was restricted to the original M1 address, which is no longer assigned. The new
route interface subsequently disappeared. This is a controller-network change,
not evidence that Linux or WFI crashed. M5 remained responsive enough for the
owner to stop the thermal unit and confirm safe ceilings manually.

The last successful poll at 312.36 s showed the 4 GHz step, hotspot 99.178 C,
fans 1372/1472 RPM and ceilings 3876/3984/3876 MHz. Later peaks, throughput, stop
status and logs remain in RAM and are not yet collected. The thermal test will
not be repeated. A verified one-use source-address repair page retains the same
key and service expiry and starts no load. GPU remains unrun.
