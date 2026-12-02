# Omarchy v7 WFI: native measurements and desktop checks, December 2, 2026

**Measured: partial thermal run recovered; one GPU probe completed successfully.**
All results are native M5 Max/J716c, existing RAM-root Omarchy boot. Source
`84d86c2`, independent review `ccdb8ce`, profile `desktop-wfi`. The owner confirms return to the usual Macintosh HD desktop and Macintosh HD
selected as the default Startup Disk. This is human confirmation, not a new
independent M5 policy/default query.

## Findings

- All 18 CPUs are online. Both kernel WFI enablement messages were observed;
  physical residency and the power reduction caused by WFI are unmeasured.
- Completed single-thread FMA: **123.31 GFLOP/s**, about **97.9%** of the same-Mac
  macOS reference, 125.91 GFLOP/s. This is one run per OS, not a general CPU score.
- Thermal guard peak **105.693 C**; SMC fan maximum **3486 RPM**. Fans responded
  under load. The run was interrupted during the final sustained multicore phase;
  thermal qualification and sustained multicore parity remain **incomplete**.
- GPU renderer is **Apple M5 Max (G17C B1)**, OpenGL **4.6 Core / Mesa
  26.3.0-devel (git-10161a78e6)**. The hardware-report GL 3.2 line was insufficient
  to describe this context; software rendering is not indicated by this probe.
- Higher CPU ceilings improved draw calls and transfers. ALU throughput stayed
  near **2.06 TFLOP/s**, with firmware-reported device utilisation reaching 100%.
  GPU frequency and performance-state counters report **unsupported**; low GPU
  clocks remain a hypothesis, not an established diagnosis.

**Human reported: JBL headphones discovered, paired and connected, with audible
Bluetooth audio playback.** This does not establish internal-speaker or microphone
support, audio codec/quality, latency, reconnection or suspend/resume behaviour.

## Partial thermal measurements

[Sanitized measurements and derived comparison](../../benchmarks/results/linux-2026-12-02-omarchy-v7-thermal-partial/)
contain 868 SMC rows, 869 guard samples and five completed CPU results. The
comparison is regenerated with `benchmarks/thermal_summary.py` against the
committed same-Mac macOS reference. Durations below are sampled spans.

| Phase | Span | FMA GFLOP/s | Hotspot max C | Fan max RPM | Last-25-sample system power W |
| --- | ---: | ---: | ---: | ---: | ---: |
| Idle | 118 s | — | 38.2 | 0 | 6.82 |
| 18 threads, 3 GHz request | 51 s | 1132.91 | 62.8 | 0 | 30.27 |
| 18 threads, 3.5 GHz request | 53 s | 1285.78 | 79.2 | 0 | 38.58 |
| 18 threads, 4 GHz request | 52 s | 1522.00 | 100.6 | 1544 | 57.02 |
| 18 threads, full request | 59 s | 1458.65 | 105.7 | 3414 | 70.14 |
| One thread, 180 s request | 186 s | 123.31 | 75.4 | 0 | 15.14 |
| Final 18-thread sustained phase | 27 s, interrupted | no completed result | 104.0 | 1532 | 69.71 |

Exact throughput values are in the JSONL rows. These short multicore ramp phases
are not matched-duration macOS comparisons. A lower result in the full request
than the 4 GHz request does not by itself identify throttling or its cause.
The macOS idle reference is 8.74 W, 40.6 C last minute; Linux idle was 6.82 W,
38.2 C. Charging state, desktop activity, thermal history and one-run variation
limit comparison. Linux was on AC, charging at 98%, with Chromium processes
present; animation/focused-window state was unverified. This is not a controlled
WFI on/off experiment or an idle-power parity claim.

The one-thread phase was hotter than macOS (75.4 C vs 56.2 C maximum), despite
lower reported system power (15.14 W vs 18.33 W). Preserve that discrepancy for
sensor/thermal-history investigation; these observations do not establish a cause.

### Interruption and safe restoration

M1's source address/route changed, causing the address-restricted temporary SSH
service to reject its key. This is a controller-network failure, not evidence of
a Linux crash. The owner stopped the thermal unit; its outer guard recorded
`INTERRUPTED`, child exit -15, elapsed 871.91 s. The stop also interrupted the
guard's own safe request (-15), so its recorded `safe_ceiling_verified=false`
is preserved. It is **not** changed to success.

Subsequent backup/manual cleanup and an independent repaired-SSH admission
verified the thermal unit inactive, hotspot 42.696 C and actual safe ceilings
**1992/1980/1992 MHz**. No thermal rerun occurred. Peak was below the manager's
106 C step-down threshold; no down/hard event was recorded, so threshold-response
correctness was not exercised. Neither fan control nor thresholds were changed.

## GPU probe

[GPU measurements](../../benchmarks/results/linux-2026-12-02-omarchy-v7-gpu/)
include all ten completed glbench results, 41 firmware-statistics samples,
outer-guard telemetry and safe readbacks. One invocation completed in **74.14 s**
(tool exit 0), under the shortened 244 s outer cap. Peak **66.324 C**; final safe
request exit 0 and actual safe readback PASS. These are brief synthetic tests.

| Test | Safe CPU ceiling | Full CPU ceiling | Full / safe |
| --- | ---: | ---: | ---: |
| ALU | 2061 GFLOP/s | 2063 GFLOP/s | 1.00x |
| Fill | 45.11 Gpix/s | 46.38 Gpix/s | 1.03x |
| Draw calls | 0.08735 Mdraws/s | 0.2005 Mdraws/s | 2.30x |
| Upload | 8.473 GB/s | 12.86 GB/s | 1.52x |
| Readback | 21.12 GB/s | 42.35 GB/s | 2.01x |

Safe CPU ceilings were 1992/1980/1992 MHz; full maxima were
4380/4608/4380 MHz. This supports CPU/host-path sensitivity of draw and transfer
work. ALU utilisation reached 100%, fill 90%/93% safe/full. Zero sampled
utilisation for transfer/draw tests does not prove the GPU was inactive: sampling
was only twice per second and the counter covers particular firmware activity.
Frequency, pstate, GPU power and GPU temperature are unsupported by `agx_stats`.
No GPU clock claim or matched macOS GPU parity percentage follows.

## Manual desktop checks after measurements

**Human reported**, without remote instrumentation:

| Check | Result |
| --- | --- |
| Brightness adjustment | Did not work; binding/backlight cause unresolved |
| Trackpad | Functional; subjectively slightly more sensitive than macOS |
| Wi-Fi disconnect/reconnect and web check | Passed |
| Volume/mute and microphone keys | On-screen overlays appear; microphone capture untested |
| F4 search key | Focuses browser search bar |
| Notch and status bar | Camera area hides center of top bar; owner moved bar to bottom successfully |
| JBL Bluetooth pairing and connection | Passed after CLI-assisted Classic discovery and Blueman pairing |
| JBL Bluetooth headphone audio | Owner reports audible playback working |

The prior hardware-report photo found no internal sound card. Working Bluetooth
headphone playback does not change that finding or establish microphone capture.
No codec, profile selection, channel quality, latency/dropout rate, reconnect,
headset-microphone or suspend/resume measurements were collected. This is a
functional owner-observed playback result, not general audio qualification.

### Bluetooth setup and discovery findings

A photo confirms `bluetooth.service` active, kernel controller hci0 present,
rfkill soft/hard blocks both no, and incoming advertisement/RSSI/manufacturer-data
updates. The earlier no-adapter interface message was not reproduced at those
levels and does not establish missing hardware. No addresses, device aliases,
manufacturer payloads, pair keys or photo bytes were copied into public records.

BlueTUI was absent. Read-only inspection of 217,427 entries in the exact base
cpio also found no standalone BlueTUI or Blueman manager/applet, while the
Bluetooth power helper is included. Archive content was not executed. The owner
explicitly approved installing Blueman and its required dependencies only in this
existing Linux RAM root and opening it for the JBL pairing check.

Blueman 2.4.6-2 downloaded (1.30 MiB), but the first install refused the absent/
uninitialized signing keyring; no packages were upgraded in that transaction.
The base includes `pacman-key`, GnuPG and the official Arch Linux ARM public-key
bundle, with required package signatures enabled and no initialized pubring.gpg.
The owner was guided through `sudo pacman-key --init` and
`sudo pacman-key --populate archlinuxarm`, followed by the same package install,
using [the official setup](https://archlinuxarm.org/about/package-signing).
The owner then reported Blueman opens. Individual command exits and the final
installed version were not independently queried. No signature bypass, arbitrary
key import, signing-key export or blanket provisioning enablement was proposed
or reported. The image's first-boot provisioning/deferred queue had been left off;
M5 should support this runtime prerequisite without enabling unrelated provisioning.

Blueman Search initially found no JBL, although the owner confirmed its pairing
announcement. Exact model is unknown and was not pursued. A 20-second
`bluetoothctl --timeout 20 scan bredr` check found JBL by human report; the owner
had no opportunity to connect before that short window ended. No pairing failure
is inferred from that stage. With Blueman already open, the owner was guided to
use one two-minute `bluetoothctl --timeout 120 scan bredr` window and Pair/Connect
while discovery remained active. The final owner report is **paired and connected
and audio is working out of them**. This supports target Classic discovery,
pairing, connection and audible headphone output. It does not establish why GUI
Search alone missed the target: transport/filter/timing were not independently
controlled. No driver or application defect is assigned from that difference.

M5 should provide a discoverable graphical pairing entry, supported RAM-session
keyring setup, sensitivity preferences and a notch-safe bar layout. Brightness
needs a separate key-binding/backlight investigation. No persistent image edit,
service restart/module reload, new SSH access, benchmark or boot was performed
for these manual checks. The owner subsequently confirms Macintosh HD desktop/default return.
The approved package/keyring changes are confined to this RAM session and
disappear at poweroff.

## Transfer, access cleanup and next steps

One sender streamed 2,873,486,822 bytes, verified head/base/tail and received vector
ACK at 379.907 s, child exit 0. Owner confirmed Omarchy desktop. No resend,
fallback, new Recovery/enrollment, policy, partition or saved-default change by M1.
The original Lab-selection timestamp is unverified. Initial setup expired before
admission; the renewed approved window hosted the two invocations above.

Temporary SSH repair changed only its permitted M1 source, retained its key and
expiry, and started no load. The client then bound that source explicitly. At
completion, M1 verified safe ceilings and a 41.306 C hotspot, requested service
stop, observed its own connection close (255) and a refused reconnect. Local
private/public keys and known-host file were deleted; the repair page server
stopped. The Linux session remains available for the owner's normal poweroff.

M5 next: review the partial sustained-test boundary and one-thread temperature
comparison; make result checkpointing survive cancellation; retain source-bound
SSH control; investigate GPU telemetry before attributing low ALU performance to
clocks. Include a usable Bluetooth GUI and supported RAM-session keyring setup,
and investigate brightness plus notch/sensitivity defaults. The owner confirms
the usual Macintosh HD desktop and Macintosh HD selected as default after the
requested normal return. No return problem was reported. Temporary package,
keyring and pairing state was confined to the RAM session; no persistent image
edit or macOS package install was performed by M1. No additional native load or
boot is authorized by this report.

At closure, the retained review (6 files), consumed sender (4 files) and sealed
measurement evidence (35 files) all verify unchanged. Local ephemeral SSH key
material is absent and the temporary page listener is closed. No receipt was
reset or rearmed. Raw media, journals, addresses and credentials are excluded.
