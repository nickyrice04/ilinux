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

Macintosh HD return remains pending.

See the [offline review](26b131-usb1-omarchy-v8-m1-2026-12-02-review.md) for the
kit checks and test scope.
