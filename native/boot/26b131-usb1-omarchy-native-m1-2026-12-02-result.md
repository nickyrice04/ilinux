# M1 first Omarchy desktop trial — December 2, 2026

**Native Omarchy desktop observed in the owner's photo, with 18 CPUs available,
Apple display and Aurora render drivers, working reported input and responsive
usability. Wi-Fi scans but cannot connect.** The complete USB transfer, readback
and handoff acknowledgement pass. GPU acceleration and performance parity are
not yet measured.

## Evidence and interpretation

The owner supplied a terminal photo of `ilinux-hw-report` and accompanying input
observations. The photo and raw media stay outside Git. This is the exact
[reviewed accelerated profile](26b131-usb1-omarchy-m1-2026-12-01-ready.md).

| Area | Observed evidence | Limit |
|---|---|---|
| Desktop/kernel | Omarchy terminal; `7.3.0-j716c-bringup-unified` | No long-duration stability result |
| CPUs | Report says 18 of 18 online | No throughput or parity benchmark |
| Frequency | Ceiling/max MHz per cluster: 1992/4380, 1980/4608, 1992/4380 | Configured ceilings/maxima, not measured running frequencies; ceiling unchanged |
| Display | `apple-drm`, panel mode entry 3456x2234, loader status `published` | Active refresh rate not captured |
| GPU | Render node driven by `aurora` | Compositor renderer not captured; a grep binary-file diagnostic replaces that line; no acceleration claim |
| Keyboard | One input device; owner says it works well | Human functional report |
| Trackpad | One input device; clicks work; intermittent sluggish scrolling/acceleration reported | Cause/configuration versus driver versus rendering remains Unknown |
| Wi-Fi | Interface exists with operstate down; networks visible; GUI and `nmtui` connection attempts fail | No successful connection; later photo narrows failure to config/ssid-not-found; root cause Unknown |
| Bluetooth | One controller | No pairing or data test |
| Sensors | Seven temperature inputs; hottest 47 C | Single snapshot, no thermal characterization |
| Battery | 79%, Charging | No capacity, drain or runtime measurement |
| Services | Zero failed system units | Does not establish network connectivity |
| Internal SSD | No NVMe block devices visible to the helper | Matches the intentionally disabled controller |
| Sound | No sound card | Expected image limitation |
| Clock/firewall | Network clock not synchronized; firewall off/no nftables support | Expected image limitations; not claimed as Wi-Fi causes |

The helper prints **12 OK, 3 not OK**, but that is not a functional acceptance
score. In particular, it labels Wi-Fi OK when an interface merely exists, even
while down. Bluetooth and GPU rows likewise establish device/driver presence,
not successful pairing or compositor acceleration. The next package should make
those distinctions explicit and fix text-safe renderer extraction.

The owner reports that the desktop feels much more responsive than the previous
one-core Omarchy boot. Record that as a subjective comparison, alongside the
current 18-CPU observation; no numerical speedup or causal attribution is claimed.

## One sender, verified handoff

The owner gave a fresh USB-ready start cue and chose partial recording, with an
in-session agent report planned. M1 ran the unchanged sender once under
`caffeinate -i`, using a fresh spent receipt and an 1800-second supervisor cap.
Armed checks reverified exact inputs, frozen client and rendered sender before USB
discovery. No source or payload changed.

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
was performed. The acknowledgement proves sender handoff completion; the separate
human reply and photo establish the desktop observation.

The reviewed overall limit is 40 minutes from one Lab selection, with up to two
minutes for useful display after transfer and five minutes of initial checks at
the default CPU ceiling. The owner subsequently requested continued local network
diagnostics. Actual selection time and independent timer confirmation were not
supplied, so total selection duration is unverified. Sender timing uses one child
clock, not clocks from separate executions.

## Network limitation and corrected Ethernet guidance

Visible networks confirm scanning; they do not establish successful credentials,
authentication, association or DHCP. The owner's timeout/password/cannot-connect
wording was approximate recollection. The subsequent state-change photo below
supplies an actual reason code. No wrong-password or firmware/driver diagnosis
is established. Loopback's connected-externally label
is not an external network path.

This exact image has USB-C data off: left controllers are absent and right ATC2
is disabled, as the [producer handoff](26b131-usb1-omarchy-desktop.md) states.
M1 initially suggested a left-port Ethernet adapter, missed this limitation and
withdrew that advice. The adapter not appearing is expected for this image; it
is not evidence of an adapter-driver defect.

Read-only delivered-base inspection confirms OpenSSH, standard service/host-key
generation and key-only configuration. M1 prepared and checked a temporary local
key/page, but M5 fetched neither page nor key. The listener was stopped and the
unused temporary keys deleted. No Linux SSH setup or SSH connection occurred.
SSH has no established transport in this session; no new package was installed.

## Captured Wi-Fi failure and next steps

The second owner photo captures the requested bounded, read-only state query.
There are **four visible `config -> failed` transitions**, each with reason
**`ssid-not-found`**. Complete visible cycles pass through `need-auth`, `prepare`
and `config`, then fail after about 25 seconds. No `ip-config` transition appears
in these cycles. These are transitions within this same boot; the image does not
establish a count of separate manual connection attempts.

NetworkManager [defines this reason as Wi-Fi network not found](https://networkmanager.pages.freedesktop.org/NetworkManager/libnm/libnm-nm-dbus-interface.html).
**Inference:** begin with the profile/AP scan match, supplicant/association and
firmware/driver path before DHCP. The reason code does not prove a bad password,
a specific firmware fault or a security/band incompatibility; those remain
unconfirmed. Raw timestamps, network identifiers and media are not published.

1. **Return complete by human confirmation:** normal `systemctl poweroff` and
   Macintosh HD return were instructed. The owner subsequently confirms its usual
   desktop and Macintosh HD selected as the saved default. The shutdown command
   itself was not independently observed, and no target policy/default query was
   made. No return problem was reported. The native session is closed; no new
   connection retry or Lab selection is requested.
2. M5 should prepare evidence that distinguishes profile/AP matching, supplicant
   authentication/association and the driver/firmware path during the config
   timeout. Preserve credentials privately. A later controlled comparison can use
   a known WPA2-only test hotspot versus the existing network, with logging
   prepared, after review and a fresh boot cue. DHCP is not the first observed
   failing phase here.
3. Improve report labels/renderer extraction, then examine trackpad scrolling
   configuration and input events separately from rendering. Do not unlock the
   CPU ceiling or add benchmark load to explain subjective sluggishness here.
4. Preserve this exact working baseline. A future network-independent export or
   USB-support change is separate work; no automatic new boot, enrollment,
   security, firmware, partition or saved-default change follows from this result.

Post-send preservation passes: **358 frozen files in 15 inventories** and all
**31 review source pins** unchanged. Actual child rendering matches
`13efc7dd46e6c256ba534804c056e36385aa898285a4e5d1b2867507372d19e8`.
Consumed receipts remain intact. No M1 restart occurred.

The owner confirmed Macintosh HD desktop/default after the captured network
photo. All remaining work is offline proposal/preparation. A new physical trial
needs its own reviewed scope and cue; this report does not authorize a resend,
re-enrollment, new USB support or policy change.
