# Camera and microphone in calls

## 1. First call after a start (installed December 23, in force after the next restart)
The camera offered only 1920x1080 until something had used it once, so a page insisting on 720p failed the first time.
The fixed driver fills in its five sizes at start-up. It sits in `updates/` beside the untouched original. In a virtual
machine with this kernel it offered all five. **Not yet run on the real camera.**

- After the restart: `./check.sh`, then `./live-after-fix.sh --go` before anything else uses the camera (on for 15 s).
- `./undo.sh` goes back. Never reload the driver by hand: after use it may refuse the camera until a restart.

## 2. What sending video costs
Real WebRTC calls between two headless Chromiums with a recorded clip of people at a table. 30 fps held everywhere.
Added to about 8 W with sending paused, AC, Balanced. Cores: 3 runs. Watts: 2 runs. VMAF: two clips, 1 run each.

| Sending | Core | Per frame | Laptop power | VMAF |
|---|---:|---:|---:|---:|
| H.264 720p, 1.5 Mbit/s | 0.05 | 1.5 ms | +0.8 W | 90, 94 |
| VP9 720p | 0.16 | 1.7 ms | +1.6 W | 93, 95 |
| H.264 1080p, 3 Mbit/s | 0.12 | 3.6 ms | +1.6 W | 91, 94 |
| VP9 1080p | 0.24 | 2.5 ms | +2.1 W | 94, 95 |
| AV1 1080p | 0.69 | 4.9 ms | **+6.8 W** | 94, 95 |

**The watts come from the clock, not the work.** Apps carry a hint that starts short work at full speed, and an encoder is
short work 30 times a second. Since 20:00 that day the controller halves the hint after five busy seconds: AV1 now +4.7 W.
**Leave Apple's encoder alone:** it cannot do AV1 or VP9, and Chromium cannot use it.

## 3. Microphone: calls in the browser need no change
Three microphones pass through the Mac's own tuning for macOS's general mode: a fixed three-microphone beam, a filter for the
microphones' own noise, fixed gain. It adds 30 ms, takes under 0.01 core and runs only while something records. It removes no
echo or room noise and does not even out loudness. Browsers do that themselves; other apps get none of it.

Made-up room, public voice recordings, the real filter, a private sound system. Levels relative to the talker, 2 or 3 runs:

| | Microphone as apps get it | Chromium call | Optional source |
|---|---:|---:|---:|
| Far voice from the speakers | 0 dB | -64 dB | -37 to -65 dB |
| Same, played by another app (1 run) | 0 dB | **0 dB** | as above |
| Steady fan | -13 dB | -31 dB | -32 dB |
| Key clicks, peak | -5 dB | -12 dB | -11 dB |
| Another person in the room | -13 dB | **-5 dB** | -13 dB |
| Talker 15 dB quieter | -15 dB | -1 dB | -15 dB |

- Chrome on macOS uses the same software by default, so it should sound the same. FaceTime and similar apps also offer Voice
  Isolation against background sounds; nothing here does.
- When both sides talk at once the talker drops about 5 dB, or 12 dB with loud speakers (1 run).
- [optional/voice-mic.conf](mic/optional/voice-mic.conf) adds a second, never default microphone without echo or fan noise,
  for call apps that are not browsers or calls with music playing. About 50 ms and 0.02 core more. Not installed.
- **Not known:** the real echo. Actual speakers distort, the test's did not. `./live-mic.sh` (24 s, numbers only) would tell;
  it needs the owner's yes.

## 4. Leave alone
Flicker setting (no visible difference). Exposure and gain (not implemented for this chip). Keeping the camera's
processor warm (upstream has not enabled it). Neural noise reduction (needs a macOS file and a device tree link
missing here; the camera already reduces noise itself).
