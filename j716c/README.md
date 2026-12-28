# Omarchy on the 16-inch MacBook Pro M5 Max

Board `J716c`, chip `T6050`, 18 cores, 40-core GPU, 128 GB. State of December 27, 2026: Omarchy 4.6 on Arch Linux ARM, our own build of [Aurora's](https://github.com/aurora-silicon/linux) kernel, `7.3.0-1-100-eye1-ARCH`. Aurora's signed `7.3.0-1-58-ARCH` takes over by itself if a start fails.

**If you run Omarchy on this exact Mac, start here.** Each folder is one part: a `README.md` with the reason and the measurements, and usually `apply.sh`, `check.sh` and `undo.sh`. [Every part and what is left](GAPS.md). [Who made what this builds on](../CREDITS.md).

## Installed and in daily use

| Part | Folder | What it does |
|---|---|---|
| Kernel and sleep | [sleepkernel](sleepkernel/README.md) | Closing the lid really sleeps, also with the charger. How the kernel was built, how the old one takes over after a bad start |
| Clocks and heat | [clock](clock/README.md) | One controller: full speed for short work, heat as the limit |
| Builds beside the desktop | [load/yield](load/yield/README.md) | Long builds give way, so scrolling stays smooth |
| Memory | [memory](memory/README.md) | Closes the largest program before the Mac freezes |
| App launches | [launch](launch/README.md) | Reads the files of often used apps ahead |
| Idle power | [idle](idle/README.md) | Keyboard light goes off without input |
| Lid | [rest](rest/README.md) | Stops the sound, then sleeps. Pauses the apps instead where sleep is not possible |
| Camera | [camera](camera/README.md) | Driver fix: all sizes from the first call on |
| Video playback | [video](video/README.md) | Decoder on the chip, for mpv only |
| Video export | [export](export/README.md) | Apple's encoder at steady full speed |
| Trackpad | [palm](palm/README.md) | Ignores resting palms |
| Time at startup | [clocktime](clocktime/README.md) | From the Mac's own clock, also without a network |
| Drive | [disk](disk/README.md) | Every file checked once a month |
| Graphics driver | [refresh](refresh/README.md) | Mesa 27 of December 23, tested before it came with the December 24 update. Blender needs its Vulkan mode with it |
| Updates | [update](update/README.md) | Updates Omarchy without touching the kernel and startup files |

`check-all.sh` asks all of them at once and changes nothing. In a fresh clone several lines say `BAD`, because they compare with built programs and samples that are not in Git. Build a part first (`mkdir -p work && ./build.sh` for the clock controller). [installed](installed/README.md) holds the system files as they are on the Mac.

## Ready, not in use

| Part | Folder | Waits for |
|---|---|---|
| Automatic brightness | [light](light/README.md) | The sensor's calibration file, which only macOS on the same Mac can give ([how](mactrip/README.md)) |
| Neural Engine | [neural](neural/README.md) | A feature that needs it. It runs ONNX models |

## Measured and left alone

[The supervised first sleep on Aurora's kernel 100](next100/RUNBOOK.md) (December 27, 7 of 7 sleeps, 0.28 W with the lid closed; [why that kernel](next100/DECISION.md)), [wake-up times](wake/README.md), [desktop under GPU load](gpu/README.md), [headset](headset/README.md), [battery](battery/README.md), [Linux against macOS](versus/README.md). Older studies, mostly never installed: [earlier](earlier/README.md).

## Before you use any of it

- **Written for one machine.** Scripts check for this board and for kernel 58 or our own, and many stop elsewhere. Do not remove those checks.
- Some scripts expect the original folder, `~/Projects/eyelinux/summit/rollout`, or files that are not published. Read a script before running it.
- **Keep sleep off on kernel 58.** The smallest sleep test hung this Mac on December 16, 2026 ([findings](earlier/sleep/FINDINGS.md)).
- **Touch ID:** never put old copies of its state files back. The security chip counts forward.
- **Our kernel is not a download.** [sleepkernel](sleepkernel/README.md) has the patches and the build script. The start files, disk plan and signing key stay on the Mac.
- Not included: kernel images, firmware, Apple's files, models, raw logs, disk and network identifiers. Where a page mentions such a file without a link, it was left out.
