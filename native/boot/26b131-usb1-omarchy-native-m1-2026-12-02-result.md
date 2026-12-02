# M1 first Omarchy desktop trial — December 2, 2026

**The owner reports the Omarchy desktop. The complete USB transfer, readback and
handoff acknowledgement pass.** This is the first reported native desktop result
for the [reviewed accelerated profile](26b131-usb1-omarchy-m1-2026-12-01-ready.md),
not a measured GPU or performance result.

The owner gave a fresh USB-ready start cue and chose partial recording, with an
agent inside Omarchy to prepare a hardware report. M1 ran the unchanged sender
once under `caffeinate -i`, with a new consumed receipt and a 1800-second supervisor
cap. Its armed checks reverified the exact input files, frozen client and rendered
sender before USB discovery. No source or payload changed.

| Sender observation | Elapsed seconds |
|---|---:|
| Primary selected; sender entered once | 1.682 |
| Board and staging guards passed | 2.731 |
| Head readback verified — 20,937,568 bytes | 6.630 |
| Base readback verified — 2,819,350,337 bytes | 374.710 |
| Tail readback verified — 31,315,861 bytes | 379.558 |
| Vector call entered | 379.721 |
| Vector acknowledgement returned | 379.722 |

All ten ordered base progress steps completed. The stream totals **2,871,603,766
bytes**. The supervisor returned `CHILD_EXITED`, child exit **0**, retry allowed
**false**. No reconnect, second send, next-stage proxy query or framebuffer fallback
was performed. The acknowledgement establishes completion of the sender handoff;
the separate human reply establishes the reported desktop observation.

The reviewed overall limit is 40 minutes from one Lab selection, with up to two
minutes for useful display after transfer and five minutes of initial desktop
checks at the default CPU ceiling. Actual selection time and independent timer
confirmation were not supplied, so total selection duration is unverified. The
379.722-second measurement uses one child event clock, not clocks from separate
executions.

**Pending:** `ilinux-hw-report`, current CPU count, compositor renderer/GPU
acceleration, panel mode, keyboard/trackpad, Wi-Fi association, service errors and
stability. A desktop alone does not verify those. The prior quiet diagnostic's
18-core result is separate evidence and is not reused as a current measurement.
The owner plans an in-session agent report; none has been received yet. Save that
report before shutdown because this root is in RAM. Keep raw details and video
private; publish only sanitized findings.

The Linux session remains active. Normal shutdown and Macintosh HD desktop/default
return are **pending**. No Recovery visit, enrollment, policy, firmware, partition
or saved-default change was part of this send. Consumed receipts remain intact.

Post-send preservation passes: **358 frozen files in 15 inventories** and all
**31 review source pins** are unchanged. The actual child rendering still matches
`13efc7dd46e6c256ba534804c056e36385aa898285a4e5d1b2867507372d19e8`.
