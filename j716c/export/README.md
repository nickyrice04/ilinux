# Video export on Apple's encoder · December 24, 2026

**Why it was slow.** The encoder runs on the chip's internal data clock, and Linux drops that clock to its lowest step while the processor
rests. A 1080p frame then takes 9.6 ms instead of 3.6 ms. Memory speed, frames in flight, a second stream and the "speed" setting change nothing.
The driver adds about 0.1 ms a frame, and ffmpeg about 0.5 ms for making and copying it. macOS raises the clock too, and its 2.87 s also fits both of the M5 Max's
encoders sharing the work. Linux uses one.

## What to install
`./apply.sh` does both, `./check.sh` looks, `./undo.sh` goes back. Each also takes `command` or `driver`.

1. **`eyelinux-hevc VIDEO`** (no root, works at once) makes a smaller copy on the chip. Also in Files: right click, Scripts, Small HEVC copy.
2. **The encoder driver** (sudo, **in force after the next restart**) asks for full clock while encoding, as kernel 79 will. The original stays.
   Afterwards run `./live-floor.sh` (3 minutes, results in `results/live-floor.json`). It compares off and on through the driver's own switch.

**State, December 24:** both installed by the coordinator; the driver waits for the restart. Checked on made-up clips: sideways phone video, uneven frame rate, no sound, odd file names,
HDR (refused), a target without hard links such as a USB stick (fixed). Slot 3 of the clock votes is empty and honoured on the live system, the other user holds slot 1.
Not installed: the second encoder.

## Before and after
"Full clock" was imitated by keeping one core busy, so its joules are a little too high. **The new driver itself has not run on the real chip.**
Joules are the whole Mac until 4 s after the end. Quality is SSIM for the made-up film, VMAF for camera film.

| Job (runs) | Chip now | Chip, full clock | Processor |
|---|---:|---:|---|
| The macOS job: 1,440 frames, 1080p H.264, 10 Mbit/s (3) | 11.5 s, 155 J | **6.0 s**, 141 J, .9978 | **x264 veryfast 1.6 s, 145 J, .9983** (macOS: 2.87 s, 141 J, .9956) |
| Same in HEVC (2) | 13.0 s, 170 J | **6.2 s**, 149 J, **.9982** | x265 ultrafast 4.6 s, 389 J, .9926; medium 19.8 s, 933 J, .9979 |
| 8 s of 4K camera film, H.264, 40 to 45 Mbit/s (2) | 7.9 s, 111 J | 3.7 s, 104 J, 96.7 | **x264 veryfast 2.2 s**, 218 J, 96.9 |
| Same in HEVC, 24 Mbit/s (2) | 7.6 s, 113 J | **3.7 s, 105 J**, 95.8 (97.2 at 30 Mbit/s) | x265 ultrafast 3.7 s, 396 J, 96.8; medium 18 s, 1,514 J, 97.3 |
| **A 4K file to share, today, no new driver (2)** | **`eyelinux-hevc`: 4.7 s, 159 J**, 95.0, 30 MB | | Omarchy's Transcode "4k": 28.7 s, 2,458 J, 95.5, 17 MB |

## Which one to use
- **H.264: the processor.** Faster than macOS's chip at better quality on the macOS job. At 4K the chip takes half the energy.
- **HEVC: the chip**, above all at 4K. For the same quality it needs about a quarter more bits than quick x265, three quarters more than slow.
- **Smallest file: Omarchy's Transcode**, at 6 times the wait and 15 times the energy.

## Programs
| | |
|---|---|
| Omacut, Hype, Monologue, `eyelinux-export` | Fixed to x264. Right choice, leave them. |
| Omarchy's Transcode | x265 slow for 4K. Left alone; `eyelinux-hevc` is the quick alternative. |
| Screen recorder | Finds only x264 on this Mac and cannot use this encoder. |
| ffmpeg | `-c:v hevc_v4l2m2m -num_capture_buffers 16 -pix_fmt nv12 -bf 0 -tag:v hvc1 -b:v 30M`. **Above 4096x2304 it silently cuts the picture off**, and it labels all colours as HD. `eyelinux-hevc` guards against both. |
| OBS, Kdenlive | Not installed, not tested. |

## Kernel 79 and the second encoder
79's board file has the clock request, so this driver is only for 58 and refuses any other kernel. 79 still leaves the second encoder off. Upstream
switched it on for the 14-inch M5 Max on December 23: two 4K streams at 143 frames/s instead of 71. `second-engine/` holds the same change for this
Mac's 79 board file. **Never started here, and a bad board file can stop the Mac from starting.** One export only gains if a program splits the film in two.

## After the restart, December 24, 23:20

`live-floor.sh`: no encoder errors, the clock request given back every time. Off → on, medians: 1080p H.264 159 → 273 frames/s, 4K HEVC 49 → 69 (off varied from 38 to 69, on 68.9 to 69.2).
Whole export 8.1 s (7.4 to 8.8, 3 runs) → 6.5 s (5.6 to 6.8, 4 runs), **not the 2 times I expected**: other steps limit it. Energy no clear difference. Kept, because it is steady.
Two runs stopped on messages about sound and Wi-Fi; the script now ignores those. `ONLY=export ./live-floor.sh` repeats one part.
