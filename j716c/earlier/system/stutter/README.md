# Why scrolling can look uneven on the built-in screen · 22 December 2026

> **Revised decision.** Retire the interrupt-time patch below. Version comparison found that build 79 retains the 58 estimate. Starting with 80 the driver uses the time from firmware. The change preserves lead time on external displays. Stay on 58 pending qualification, with a supervised ordinary-window test first. The earlier estimates below assume a particular message delay. A different delay reduces the modelled error from roughly 0.9 ms to 0.3 ms. Neither figure came from this screen.

**No record on this Mac shows a missed deadline on the built-in screen, so its cause there is still open.** In the records we do have, the first work to run past a frame was application work on the CPU, not the display, the scheduler or a power change.

**I did find a separate Linux fault that can make browser scrolling uneven even when no frame is late.** The driver tells apps the wrong time for each finished frame, by up to about 1 ms in a replay. A small patch is ready. It has not been built or run.

## Which stage misses first?

| Stage | What the records show | Verdict |
|---|---|---|
| Application | 8 of 2,280 frames took 9–18 ms just to submit their work. All 8 were allocations or shader compiles that the test injected on purpose. Two more compile frames submitted in time but finished late. | First to overrun, in a private test |
| GPU | No frame used more than 7.7 ms of GPU time. Ordinary offscreen frames finished within 2.3 ms. | Not seen. Never tested under GPU load. |
| CPU scheduling | 5,760 wakeups at 120 Hz during builds. Five were over 0.5 ms late, the worst 1.83 ms. | Eats into a frame, does not miss one |
| Power changes | Ordinary frames stayed fast despite about 7 ms of GPU rest between them. | No sign at light load. Clocks were not recorded. |
| Display | Nothing recorded here. On another M5 Max of this model, GNOME ran at 119.8–119.9 Hz with 0–1 long gaps. | Open under load |

A frame lasts 8.33 ms. The frame records come from private graphics runs and the wakeups from the [build trials](../qos/CONFIRM.md). Neither used the built-in screen.

## The fault

Browsers on Linux set their frame clock from the time the driver reports for the last frame. Build 58 works that time out in two steps, and both add error on this screen:

1. **It reads the clock late.** The exact arrival time is already saved in the interrupt. For this screen the driver drops it and reads the clock again once a worker gets to run.
2. **It then subtracts 0 to 1 ms**, depending on how late the frame was submitted. A busy GPU therefore changes the reported time of a frame that was shown on time. The code's own comment bases this on HDMI.

The same driver's path for firmware 26.6 screens avoids both on purpose. This Mac's firmware 27 path does not.

## Retired proposal and alternatives

[The patch](panel-flip-receive-time.patch) reports the saved arrival time with nothing subtracted. It adds a driver setting, `panel_flip_receive_time`, that is off by default and can be switched while running.

The table shows how far the reported time strays from its usual offset, in µs (99th percentile, then worst). **These are replay results, not measurements.** The CPU delays are the recorded build wakeups. The GPU delays are invented.

| Situation | Build 58 | Arrival time, still corrected | **Arrival time only** | Smoothed |
|---|---:|---:|---:|---:|
| Light work, CPU busy | 57 / 1,779 | 10 / 10 | **10 / 10** | 4 / 6 |
| GPU finishing late but in time | 899 / 903 | 899 / 903 | **10 / 10** | 4 / 6 |
| Both | 890 / 1,656 | 856 / 859 | **10 / 10** | 4 / 6 |
| Both, with rests and a clock 0.1% off | not run | not run | **10 / 10** | 669 / 877 |

- **My first idea was not enough.** Using the arrival time alone barely helps when the GPU is late, because the subtraction is the larger error.
- **Smoothing looked best until the screen rested.** Then it was wrong for several frames, so I rejected it.
- **What you might notice:** 1 ms is about 3 pixels of unevenness at 3,000 pixels per second. This affects apps that animate from the reported time, such as Chromium. Hyprland starts drawing when the event arrives, so the patch would not reduce missed frames.
- The gain shrinks if the completion message arrives long after the frame appears: from about 900 µs to about 250 µs at a 2 ms delay. That delay is unknown here.

## Compared with macOS

| | macOS | This Linux build |
|---|---|---|
| When the next frame is due | Apps get [a target time](https://developer.apple.com/documentation/quartzcore/cadisplaylink/targettimestamp) and can [ask for one or two frames of latency](https://developer.apple.com/documentation/quartzcore/cametaldisplaylink/preferredframelatency) | Apps get the last frame's time and work out the next |
| When a frame was shown | Metal reports [when it appeared on screen](https://developer.apple.com/documentation/metal/mtldrawable/presentedtime) | The driver estimates it, as above. The follow-up identifies the firmware time at offsets 0x10 and 0x18. |
| Browser clock | Chromium [follows the display link](../webtiming/README.md) | Chromium follows the driver's estimate |
| Telling the GPU about the deadline | Not covered in the pages I read | Written, but never takes effect |

They agree that work should be timed from the display. They differ in who does the predicting. No Mac recording of this exists to compare.

**The GPU deadline is dropped at both ends.** The display driver never sets up the timing support its own call needs, so the call always gives up. The GPU's fences also have no handler for it. Fixing one end alone does nothing, so I left it.

## What still needs a physical check

First use the [revised four-run test](../pacestamp/README.md) in an attended, bounded graphics session once it supports the visible screen. The earlier steady-load design is withdrawn. The backport is a panel-only proposal if this Mac actually needs a fix on an older build. It can indicate inconsistent reported frame times. It cannot attribute a late frame to a specific driver. Reserve [MEASURE.md](MEASURE.md) for ambiguous results that justify a separate tracing session.

## What failed

- No hardware candidate was measured. This task ruled that out.
- One search of mine waited on input for two minutes and was stopped. Some small file commands ran outside the CPU wrapper. All replays and tests ran inside it.
- One of 18 tests failed at first because its helper read a declaration instead of the function. All 18 now pass, including five deliberate faults.

## Recheck

```sh
run() { taskset -c 5 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IBS "$@"; }
run model.py | cmp - model.json
run build_patch.py | cmp - panel-flip-receive-time.patch
run test_stutter.py
```

The kernel patch applies with `patch -p1` from the build 58 source root. Add `-R` to undo it. Saved copies of the Apple pages and the Hyprland display library are in upstream.
