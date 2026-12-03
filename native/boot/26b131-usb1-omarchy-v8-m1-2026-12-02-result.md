# Omarchy v8 native test, December 2, 2026

One owner-cued `desktop-v8` transfer sent 2,908,029,104 bytes. The sender
verified the head, base and tail by readback. The M5 acknowledged the boot
handoff at 384.061 seconds and the sender exited successfully.

The owner confirmed the Omarchy desktop after handoff. The hardware report
photo shows kernel 7.3.0-1-51-ARCH, 18 CPUs online, WFI reported, safe CPU
ceilings, a 45.0 °C thermal-manager hotspot and fans at 0 RPM. The report
also shows an Aurora render node, the Apple DRM panel, active firewall, zero
failed units and the internal SSD hidden. The GL version line leaves the
renderer's identity and hardware acceleration to a separate probe.

The display brightness keys work. The keyboard illumination keys had no
effect, and the report found no keyboard backlight device. A USB-C Ethernet
adapter attached before boot worked by owner report. Wi-Fi was disconnected
when the hardware photo was taken. The later rate reported from the network
UI is not a measured Wi-Fi throughput result.

Two sound cards registered. The owner heard silence on the internal speakers
during YouTube playback. The v8 handoff describes a deliberate silent floor
until a speaker-protection daemon holds the lease. The F5 mic control showed
mute/unmute feedback. The later local meter detected microphone signal.
The owner later reported silence using older wired earbuds in the headphone
jack. The photo lists the Apple ISP among six video nodes, which also
include media codec devices. The owner saw the camera briefly before a
password prompt. The later browser test established a moving preview.
The original prompt was not identified.

## Macintosh HD handoff for the M5 agent

The owner reported being back on M5 in macOS after the v8 run. Verification of
the saved Startup Disk remains open for this return.

| Area | v8 observation | Check on the M5 |
| --- | --- | --- |
| Fullscreen notch | The housing covered part of YouTube's search field in browser fullscreen. | Read the built-in AppKit safe area and repeat browser-window and in-page video fullscreen separately at the same display scale. |
| Camera and mic | Browser preview moved with heavy colored speckle and a warm cast. A mic meter responded to speech. The earlier screen-recording password prompt was unidentified. | Compare a local camera preview in the same light and a short local spoken recording. Capture the name of the requesting app if the prompt recurs. |
| Internal speakers | Playback was silent. V8 intentionally holds the speaker path at a silent floor because the speaker-protection daemon is absent. | Confirm normal playback in macOS. For Linux, investigate speaker-protection support as the prerequisite for enabling output. |
| Wired headphones | The active port changed to headphones in one snapshot, but the earbuds were silent. Application routing and plug state during playback were unspecified. | Try the same earbuds and a known-good pair on macOS with confirmed output routing. Use that result to narrow the Linux jack and codec investigation. |
| HDMI | External screen stayed blank. The Linux snapshot showed only internal eDP connected, with six DP connectors disconnected and no named HDMI connector. | Identify the exact port, cable and display input. Check the same setup first through the built-in HDMI port and separately through USB-C display output if available. |
| Keyboard illumination | Panel brightness keys worked. Keyboard illumination did not respond, and the Linux report found no keyboard backlight device. | Verify keyboard illumination in macOS at comparable ambient light and use that as the reference for Linux backlight support. |
| Wi-Fi | Disconnected during hardware and SSH checks. Ethernet worked with the USB-C adapter attached before boot. The later UI rate left Wi-Fi throughput unverified. | Establish a Wi-Fi-only reference with Ethernet disconnected and verify the active interface for each comparison. |
| CPU thermals | Linux matched single-thread FMA throughput but peaked 24.5 °C hotter. The 18-thread stage reached 88.6% of macOS throughput, with peak fan readings of 3,454 vs 5,657 RPM. | Use the existing same-M5 reference to review fan response and frequency limits. Match starting temperature, power state and background load in any follow-up. |

V8 reached the desktop with all 18 cores online. Display brightness, Ethernet,
camera frame capture and microphone signal were confirmed in this run. JBL
Bluetooth audio worked in v7. V8 Bluetooth pairing and audio remain untested.

## SSH diagnostics and short GPU comparison

The v8 firewall needed a temporary rule for M1's address on port 2222.
The package-free diagnostics confirmed Ethernet connected, Wi-Fi disconnected,
three unchanged CPU ceilings near 2 GHz and the internal SSD hidden. The
kernel exposed the Apple ISP at video0 with NV12 as a capture format.
PipeWire reported an unmuted default input and output. Discovery gives
separate evidence for hardware registration and audio/video capture.

The brief offscreen OpenGL test used the same source as v7 and kept the safe
CPU ceilings throughout. It identified Apple M5 Max (G17C B1) with Mesa
26.3.0-devel at d1c183b2c3. The collector initially stopped on a mismatch
between the test selector and the benchmark output label. Correcting the
mapping allowed all five measurements to complete.

| Test | v7 safe | v8 safe | v8/v7 | macOS reference |
| --- | ---: | ---: | ---: | ---: |
| Shader ALU (GFLOPS) | 2061 | 14960 | 7.26× | 12650 |
| Fill and blend (Gpix/s) | 45.11 | 214 | 4.74× | 206.1 |
| Draw calls (Mdraws/s) | 0.08735 | 1.047 | 11.99× | 2.546 |
| Texture upload (GB/s) | 8.473 | 22.98 | 2.71× | 49.81 |
| Texture readback (GB/s) | 21.12 | 18.21 | 0.86× | 11.51 |

The driver reported performance state 13 during the ALU and fill tests. This
is a performance-state index. Clock frequency was unmeasured. The sampled SoC
hotspot peaked at 63.734 °C, and the final CPU ceilings were unchanged. These
are short microbenchmarks with uncontrolled desktop activity. The macOS
numbers provide a reference for these tests.

The owner confirmed a moving camera image with visible static and a microphone
level meter that reacted to speech. Three frames across the five-second
owner-supplied clip show the camera scene updating. Dense colored speckle and a
strong warm cast are concentrated inside the camera preview, while neighboring
browser controls stay comparatively clean. Low-light gain and ISP processing
are plausible causes. The recording of the display cannot establish either.
A bright, evenly lit scene and a macOS preview in the same light would help
separate lighting from the Linux capture pipeline. The browser test itself
retains no media. Microphone recording quality remains unmeasured.

The preview listener closed and the temporary firewall rule was removed.
A fresh SSH connection failed as expected. The M1 setup page closed and the
ephemeral client keys were deleted. The M5 SSH service has a 15-minute runtime
limit. Immediate service exit was not independently verified.

## Headphone and HDMI observations

The owner reported silent playback with the wired earbuds. A photo of two
successive `pactl` outputs shows the headphone port active with availability
unknown, then the speaker port active with headphones unavailable. The plug
state at each snapshot and the application's playback route during the silent
test are unspecified. The headphone port could be selected. Audible playback
remains unverified.

The HDMI display stayed blank. The DRM status photo shows the internal
`eDP-1` panel connected and six external `DP` connectors disconnected. The
listing contains no connector named HDMI. The exact physical connection is
unspecified. The earlier Hyprland command filtered for lowercase `monitor`,
so the empty filtered output is inconclusive. The DRM snapshot establishes
the kernel's observed connector state.

## Fullscreen camera housing

**Observed.** On the M5 in Omarchy, the fullscreen browser placed the center of
the YouTube search field beneath the camera housing. The v8 desktop defaults
move the top bar's center widgets to the sides on the stock layout. That code
changes the bar layout and pointer sensitivity, and provides no fullscreen
window geometry.

**Documented.** macOS places standard AppKit fullscreen window content inside
the display safe area automatically. Custom fullscreen layouts can read
`NSScreen.safeAreaInsets` and the two visible regions beside the housing.
macOS also offers per-app compatibility mode below the camera.
[AppKit fullscreen safe area](https://developer.apple.com/documentation/appkit/nsscreen/safeareainsets),
[Apple compatibility setting](https://support.apple.com/en-us/102125).

**Measured.** On the 16-inch M1 MacBook Pro, AppKit reported a 1728 × 1117
logical-point built-in display at 2× scale, with a top inset of 32 points
(64 backing pixels). Applying the inset gave an unobscured 1728 × 1085
logical-point rectangle. This is a reference from the M1. The M5 inset and
browser fullscreen behavior in macOS remain to be checked on the same machine.

**Candidate.** Give the internal output a measured top inset in Hyprland and
test whether its separate internal and client fullscreen states can keep the
browser in fullscreen while fitting it below the housing. Test browser-window
fullscreen and in-page video fullscreen separately. Check the top bar on the
desktop, the screen edges when fullscreen exits, and external displays.
[Hyprland fullscreen states](https://github.com/hyprwm/hyprland-wiki/blob/main/content/configuring/core/dispatchers.md#fullscreen_state).

## Sustained thermal qualification

The M5 ran all six FMA stages and the final cooldown in Omarchy on
`7.3.0-1-51-ARCH`. The recorded span was 24 minutes 47 seconds. M1 collected
1,485 sensor samples and 870 benchmark rows and independently reproduced the
on-target phase summary. The benchmark process had exited at collection.

| Sustained load | Linux GFLOP/s | macOS GFLOP/s | Linux share | Peak hotspot, Linux / macOS | Peak fan, Linux / macOS |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 thread | 126.255 | 125.914 | 100.3% | 80.7 / 56.2 °C | 1,472 / 0 RPM |
| 18 threads | 1,510.878 | 1,704.579 | 88.6% | 110.0 / 108.1 °C | 3,454 / 5,657 RPM |

The 18-thread stage used a nominal 300-second work target. The measured sensor
spans were 456 seconds on Linux and 401 seconds on macOS. On Linux, the first
10 seconds averaged 1,679.3 GFLOP/s and the final minute with all workers active
averaged 1,527.7 GFLOP/s. The final-minute hotspot averaged 101.8 °C on Linux
and 102.0 °C on macOS. The single-thread run showed similar throughput with a
24.5 °C higher peak on Linux. These figures cover one run per OS on the same
M5, with charging and background activity uncontrolled.

The short ramp near 4 GHz delivered 1,514.513 GFLOP/s at a 103.7 °C peak. The
following full-speed ramp averaged 1,370.889 GFLOP/s and reached the run's peak
of 111.2 °C. The ramps started at different temperatures and ran for different
durations. The manager recorded four hard-limit events during the full run.
After cooldown, the hotspot was 48.7 °C, both fans had stopped, and actual
cluster ceilings read 1,992 / 1,980 / 1,992 MHz.

The temporary SSH stop was queued and a fresh TCP probe timed out. M1 closed the
setup page and deleted its temporary keys. The service stop hook handles the
source-scoped firewall rule. Rule removal was not independently verified after
the connection closed. The companion JSON contains the aggregate phase data.

See the [offline review](26b131-usb1-omarchy-v8-m1-2026-12-02-review.md) for the
kit checks and test scope.
