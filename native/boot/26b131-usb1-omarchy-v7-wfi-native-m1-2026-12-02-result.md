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

The owner confirms the Omarchy desktop after this handoff. Actual WFI use, thermal
manager operation, temperature and cluster ceilings still await the requested
`ilinux-hw-report` rows. An appended boot argument and desktop entry alone do not
establish idle correctness, sustained stability or full-range thermal behavior.
No benchmark or new SSH service has run in this visit. The approximately 50-minute
combined measurement suite is not inferred from the ready cue.

Next: read the CPU idle and Thermal manager rows before any full-range load.
Verify actual ceilings and use a bounded outer runtime guard if later stress is
approved. The [offline review](26b131-usb1-omarchy-v7-m1-2026-12-02-review.md)
records exact artifacts and limits. Macintosh HD desktop/default return is pending.
