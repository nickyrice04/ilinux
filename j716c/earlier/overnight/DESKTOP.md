# What to use on Linux

## Leaving work running

**A locked and blanked session continued running the jobs.** On this Mac, Stay Awake skips the normal idle lock and the dimmer. The setting was on for most of the testing. A spare workspace leaves the session unlocked. Use it only when you actively want the display and session to stay up. [The timed option](https://github.com/nickyrice04/eyelinux/blob/main/desktop/away/README.md) listens for idle and resume notifications. It never captures keystrokes.

The [battery dimmer](https://github.com/nickyrice04/eyelinux/blob/main/desktop/dim/README.md) was already enabled but had started before the session supplied its Wayland environment. The corrected order passed systemd verification. The service was active with zero restarts, and AC brightness stayed at 240/600. A new login and a battery discharge are separate observations. The old unit is in the backup.

**Leaving the working assistant visible was expensive.** The [two desktop trials](results/desktop.json) each alternated eight 25-second measurements, with eight seconds for each transition to settle. The display stayed at 120 Hz and the same brightness throughout. With a transfer running the medians were 24.70 W visible and 9.09 W on an empty workspace. After the transfer, the corresponding medians were **23.21 W and 7.82 W**, a 66% reduction. The second trial saved 14.68–16.23 W across its four pairs. The assistant's CPU time fell from 38.9% of one core to 1.3% and the compositor's from 3.7% to 0.1%.

The active application and compositor respond to visibility. The trials do not separate their contributions or show how much a finished conversation uses. They also do not measure the power of every empty workspace on Linux. The normal idle lock is the simplest option for unattended work. For an intentionally unlocked session, the installed command `eyelinux-away --minutes 120` waits for the assistant to be alone on its workspace and the session to go idle. A live one-minute trial restored the original workspace, window, focus and geometry. If the user changes workspace manually, the helper respects that choice.

## Interaction and startup

The [live check](results/trackpad-live.json) matched the original settings. Pointer sensitivity is −0.25, two-finger scrolling is scaled to 0.26 and disable-while-typing remains enabled. Tap-to-click, tap-and-drag and pointer-driven focus changes are off. The newer experimental response curve requires a different compositor version. No unattended change can establish whether a palm or a finger feels right. The current release, Hyprland 0.56.2, reported no configuration errors.

The owner saw an A, then a shortened boot film on the earlier attempt. Login and first input worked. On this boot, [Focus recorded](results/focus-markers.txt) a start at 17 ms, image index 30 at resume and interruption at 750 ms. Its process exited successfully without a recorded reveal. These are service timestamps. They do not identify the source of the A or the cause of the interruption. The film was left alone. An [offscreen diagnostic](focus/focus-reason.patch) can distinguish interruption categories in a future developer test. It is uninstalled.

The [very faint AC-associated sound](../buzz-findings.md) remains unresolved at the owner's request. The passive check saw stable AC and no playback grant. There was no new microphone recording or change to speaker protection. That evidence cannot identify the acoustic source.

## Rendering measurements

The [Wayland test](cadence/README.md) received presentation feedback on all 4,800 loaded callback-driven updates. The timer variant presented 4,799 of 4,800. The marker is a dedicated surface. These timings describe delivery to the compositor and cannot measure physical input-to-photon latency.

- Updating a tiny marker continuously raised median system draw from 8.33 W to 11.85 W on the spare desktop with the background transfer running. A client that has nothing to redraw should stop requesting frames.
- When the four 4 MiB inputs were immutable, keeping them resident lowered the 99th-percentile work time from 5.31 to 1.86 ms. Over 12 s, process CPU fell from 2.43 to 0.19 s. All 2,400 updates reached the compositor. The sustained test intentionally kept the copies so that its work continued to match the Mac.
- [Combining submissions](queue/README.md) helped the short GPU-only job. It made latency worse on mixed work. This remains a targeted benchmark change. There was no global compositor or Vulkan override.

## H.264 encoding

On the generated 1080p30 clip, the two useful paths had different strengths. The existing Apple encoder needed NV12. The correct input format was enough. These options are local to one FFmpeg invocation.

| Path | Median duration | Whole system with 4 s tail | Mean SSIM | Actual bit rate |
| --- | ---: | ---: | ---: | ---: |
| Linux libx264 medium | 7.008 s | 214.01 J | 0.99859 | 10.045 Mb/s |
| Linux Apple AVE | 14.598 s | 156.55 J | 0.99779 | 9.326 Mb/s |
| Mac software reference | 19.630 s | 530.30 J | 0.99859 | 10.046 Mb/s |
| Mac VideoToolbox | 2.869 s | 140.89 J | 0.99556 | 9.989 Mb/s |

For this Linux workload the CPU finished 2.08× as fast. The Apple encoder used 26.8% less energy per clip. For software use `-c:v libx264 -threads 16 -preset medium`. For lower energy use `-c:v h264_v4l2m2m -pix_fmt nv12` on this device. Both tests used `-g 30 -bf 0 -b:v 10M` with a raw H.264 output stream. Durability, audio, muxing and other input types were outside this test. This is encoding only. The [earlier AVD experiment](../avd/README.md) concerns decoding and was left unchanged.

All eight Linux jobs passed the frame count and keyframe checks. The 11,520 comparisons were aligned by frame. A separate 120-frame control matched the Mac's source frames, encoded slices, parameter sets and decoded frames. Supplemental metadata and complete stream bytes differed. The Mac reference and Linux differed in process priority, background activity and panel conditions. The Linux run overlapped a download. The numbers describe these sessions. Global playback, encoder and thread defaults were left alone.

## Battery comparison

On the same machine the 90-minute Mac battery sequence went from 99% to 68% and integrated 28.73 Wh on PSTR, or 19.15 W. The slower pack estimate was 31.97 Wh. It is a separate channel. The Mac's awake desktop at the start averaged 16.60 W. Scrolling, playback, local inference and builds each had a different duty cycle.

This entire Linux visit was on external power. A full gauge or an occasional transient battery status does not create a discharge test. I kept the existing charger connection, lock and brightness settings. The power results here cannot establish hours of runtime. Once there is an opportunity to use the computer unplugged, the matched short protocol has quiet and build periods in a counterbalanced order. It fits the usual dimmer and lock intervals and requires no trip to macOS. The Qwen launcher itself intentionally requires AC.
