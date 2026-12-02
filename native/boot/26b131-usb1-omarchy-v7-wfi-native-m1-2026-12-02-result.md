# Omarchy v7 WFI: native thermal and GPU measurements, December 2, 2026

**Measured: partial thermal run recovered; one GPU probe completed successfully.**
All results are native M5 Max/J716c, existing RAM-root Omarchy boot. Source
`84d86c2`, independent review `ccdb8ce`, profile `desktop-wfi`. Macintosh HD
return/default confirmation remains pending.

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

Human reported: the later 20-second Classic Bluetooth scan found the JBL
headphones. Pairing, profiles and audio remain pending; see desktop checks below.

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

**Human reported**, without remote instrumentation: brightness adjustment did
not work; trackpad works and feels slightly more sensitive than macOS; the
Wi-Fi reconnect/web check passed. Volume up/down, mute and microphone keys show
on-screen overlays. No sound was observed, and microphone capture was not tested:
these overlays demonstrate key/UI handling, not working audio hardware. F4
focuses the browser search bar.

The camera notch hides the center of the top status bar. The owner moved the bar
to the bottom and reports that workaround usable. This is a desktop safe-area
layout issue observed by the owner; no display-driver cause is established.
M5 should consider a bottom-bar default or reserving the center notch area, and
expose pointer/scroll sensitivity preferences. Brightness needs separate
key-binding/backlight investigation rather than assuming a driver diagnosis.

Bluetooth pairing with JBL headphones has not completed. A subsequent owner
photo confirms `bluetooth.service` **active**, kernel controller **hci0** present,
and rfkill **soft blocked: no / hard blocked: no**. The same terminal shows
changing NEW/CHG/DEL advertisement events, RSSI and manufacturer-data updates.
This establishes advertisement reception; it does not establish JBL discovery,
Classic Bluetooth pairing, profiles or audio playback. Most shown aliases are
address-like fallbacks. No device addresses, aliases, payloads or photo bytes
were copied into these public records.

The photo confirms `bluetui` returns command not found. A read-only stream of the
exact base cpio inspected 217,427 entries: neither BlueTUI nor Blueman's manager
or applet is included; the Bluetooth power helper is present. This inventory
covers the named standalone programs, not every integrated desktop interface.
No archive content was executed. The prior no-adapter UI report is preserved as
a reported interface symptom; it is not a demonstrated missing kernel adapter.
Root cause of that interface message and JBL discovery remain unresolved. M5
should provide a usable graphical pairing entry and distinguish adapter presence,
receive activity, pairing, profile connection and audio in its hardware summary.
No service restart, module reload, new SSH, package install or load was performed.
Macintosh HD return/default remain pending.

The owner explicitly approves **RAM-only Blueman installation**. Manual commands
`sudo pacman -S --needed blueman` then `blueman-manager` were given for the M5
Omarchy terminal. The approved scope includes the package and required
dependencies in this existing RAM root and opening the GUI for the same JBL
pairing check. The owner photo shows the 1.30 MiB Blueman 2.4.6-2 download completed,
but the transaction refused an absent/uninitialized signing keyring: public
keyring not found, keyring not writable and required key missing. Pacman reports
no packages upgraded; the subsequent manager command is absent. This is a
package-manager setup failure, not a demonstrated Bluetooth hardware failure.

Read-only base inspection confirms `pacman-key`, `gpg`, `gpg-agent` and the bundled
Arch Linux ARM public/trusted/revoked keyring files are present, with no initialized
`pubring.gpg`. Required package signature checking remains enabled. First-boot
provisioning was disabled in this image's smoke procedure; its deferred queue
was preserved. The ordinary session-keyring initialization/population commands
were given as necessary setup for the already approved installation, following
[Arch Linux ARM's instructions](https://archlinuxarm.org/about/package-signing):
`sudo pacman-key --init`, then `sudo pacman-key --populate archlinuxarm`.
Only if both succeed does the owner retry the same Blueman installation and GUI.
The owner subsequently reports **Blueman window opens** after the prescribed
repair/install sequence. The GUI setup blocker is therefore cleared by human
report; individual command exits, final package version and GUI adapter state
were not independently queried. Blueman Search did not find the JBL headphones, even though the owner confirms
they announce pairing mode. Exact model is unknown and is not being pursued.
JBL pairing, profiles and audio remain untested. To distinguish the demonstrated
advertisement reception from Classic inquiry, the owner was instructed to stop
GUI discovery and run one bounded `bluetoothctl --timeout 20 scan bredr` check.
The owner reports **JBL appears** in that Classic-only check. This establishes
human-reported Classic discovery of the target accessory as well as the earlier
advertisement receive observation. Pairing, authentication, profiles and audio
remain untested. The owner clarifies that JBL appeared, possibly only while the CLI scan was
active, and there was **no opportunity to attempt connection**. No pairing
failure is therefore inferred. The owner was guided to keep Blueman open and
use one two-minute `bluetoothctl --timeout 120 scan bredr` window, then select
JBL, Pair and Connect while that discovery remains active. That result is
pending. The difference from the previous GUI scan is not a controlled
filter/timing comparison and does not establish a driver or application defect. No signature bypass,
arbitrary key import,
signing-key export or blanket provisioning enablement was proposed or reported.
M5 should include a usable Bluetooth interface and supported runtime keyring setup
in its next prepared image; no persistent image edit was made in this session.

This approval does not authorize a macOS install, new SSH service, benchmark,
boot or persistent image change; the session installation disappears at poweroff.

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
clocks. No additional load or boot is authorized by this report. Return through
normal poweroff and Macintosh HD selection, then confirm its saved default.
