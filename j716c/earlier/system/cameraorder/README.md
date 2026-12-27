# Camera sizes on the first call: is there a better version C?

**No. A driver change can't keep 1080p for web pages that name no size and also offer the smaller sizes from the first call.** Chromium ignores the driver's order and opens the listed size closest to 640x480. If any of this camera's smaller sizes is listed, 1080p loses.

**Fix B from the [camera report](../camera/README.md) is still the best one, so I haven't written a patch C.** With B, 1080p stays the driver's own default. Only Chromium pages that name no size, or only a shape, move to 640x480 on the first call. They already do that on later calls.

Nothing is installed or compiled, and I didn't open the camera. All of this comes from public source and a model tested on made-up cameras.

## The ideas I tried

| | No-size page opens 1080p | Strict 1280x720 page works | Driver default stays 1080p | PipeWire app can get 720p | List never changes |
|---|---|---|---|---|---|
| **Today**, first call after a start | Yes | **No** | Yes | **No** | **No** |
| **Fix A or B:** list all five sizes first | **No** | Yes | Yes | Yes | Yes |
| **C1.** Put the smallest size first | **No** | Yes | **No** | Yes | Yes |
| **C2.** Leave out 640x480 | **No**, 1280x720 | Yes | Yes | Yes | Yes |
| **C3.** Accept small sizes without listing them | Yes | **No** | Yes | Yes | Yes |
| **C4.** List small sizes as ranges, which Chromium skips | Yes | **No** | Yes | Yes | Yes |

"Strict" means exactly 1280x720 with scaling turned off. C2 also loses a size. C3 and C4 would make the driver misreport what it supports.

**Why no other list can work:** a strict 1280x720 page works only if 1280x720 is listed. Once it is, a no-size page opens it or something closer to 640x480. I also checked all 16 lists that include 1080p, and all 120 orders of the five sizes.

The 640x480 default is compiled into Chromium. Only the page or a changed browser can alter it. A page that prefers 1920x1080 gets it, with or without a fix.

## What each kind of app does

| App | If it names no size | Effect of A or B | How sure |
|---|---|---|---|
| **Chromium 153** | Closest listed size to 640x480 | First call matches later calls | Source, and my model matches 34 expected results from Chromium's own tests |
| **OBS 32** (V4L2 source) | "Leave Unchanged" keeps the camera's current size | 1080p after a start. If a browser used 640x480 last, OBS gets 640x480 | Source only. OBS isn't installed here |
| **PipeWire 1.6.11** | First size the driver lists | Still 1080p | Source only. Chromium's PipeWire camera is off by default |
| **libcamera 0.7** | – | None. The two handlers I read don't match this camera | Source only. Not installed here |

To always record 1080p in OBS, pick 1920x1080 there instead of "Leave Unchanged".

**Firmware:** listing the sizes needs none, because they come from the device tree. Streaming still needs the camera firmware to start and to have sensor setting 5, which all five sizes use. The tuning file rules in the camera report still apply.

## Corrections to the camera report

Its main results hold: one size before first use, five after, and both fixes give the same five. Its 18 tests pass on a copy, and both fixes still apply cleanly to 58 and 79 in a dry run. The 79 patches also apply to [upstream's code as of 22 December](https://github.com/aurora-silicon/linux/tree/51b03d7365c8), which has the same gap. These points need changing:

1. **"Works" assumes no other tab has the camera.** While one does, Chromium offers other pages only the size already open. A strict 1280x720 page can then fail even with a fix.
2. **The no-size trade-off reaches further than one page.** If a no-size page holds the camera at 640x480, a second tab needing at least 1280x720 fails. Today that works if the no-size page made the first call after a start. OBS can inherit 640x480 too.
3. **In PipeWire, preferring a size can fail, not just insisting on one.** PipeWire tries the preferred size first and doesn't check it against the driver's list. The driver then returns 1080p and the link fails. A or B fixes this for the five sizes. Others, such as 800x600, still fail.
4. **PipeWire's stale list is only half the story.** Apps that read the list see one size until PipeWire restarts, as the report says. An app that asks for 1280x720 directly works once the camera has been used.
5. **Shape requests were left out.** A page that only prefers 16:9 gets 1080p on the first call today. With a fix it gets 640x360, as on later calls.
6. **A small error in `camera_call.py`:** it rejects a maximum frame rate below 1, which Chromium accepts. No result in the report depends on it.

## Compared with macOS

Nothing was measured on a Mac. Chromium's size chooser is shared code, so a Mac should also open 640x480 for a no-size page if its camera lists that size. I found no saved list for this model.

The two do differ on caching. Chromium keeps the camera list on macOS and reads it again for every request on Linux. That is why Linux pages notice the new sizes after first use.

Upstream already has this trade-off on the 14-inch M5 Pro. It [lists 1080p first, then 640x480 and others, before first use](https://github.com/aurora-silicon/linux/pull/1835), and reports 90 frames at every size. That used a different sensor setting, so it supports the approach but doesn't prove the sizes on this laptop.

## What worked, what failed, what's left

**Worked**
- 19 offline tests pass in about 3 seconds. They include wrong orders, missing sizes, a camera already in use and deliberate mistakes in the model.
- My separate model agrees with the earlier one on sizes, crops and 1,000 random requests across 16 lists. Scaled sizes can differ by one pixel from rounding.

**Failed or not done**
- No version C met both goals.
- The PipeWire link failure is from reading the code. I haven't seen it happen.
- I didn't test Firefox or OBS's PipeWire camera source.

**Needs you, on the real camera, with fix A or B on a trial entry**
1. After a fresh start, before any app uses the camera, run `v4l2-ctl -d /dev/video0 --get-fmt-video`. Expect 1920x1080. This shouldn't turn on the green light.
2. **Make a small size the very first use after a start.** Run the strict request from the [camera report](../camera/README.md). Today the first stream is always 1080p, so this order is new. Check for a centred picture and a clean second call.
3. Open a page that names no size, then one needing at least 1280x720 in a second tab. Expect the second to fail while the first is open, and to work once it is closed.

**Your decision:** is 640x480 on the first call acceptable for pages that name no size? If so, B is ready for a compile and a supervised trial. If not, keep today's driver and accept that strict pages fail until the camera has been used.

## Run it again

```sh
cd summit/system/cameraorder
cap="taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$cap python3 -IB test_order.py   # the checks
$cap python3 -IB order.py        # the ideas table
$cap python3 -IB order.py calls  # what a page gets on its first call, today and with a fix
```

The tests also read `../camera`. Versions and hashes are in [SOURCES.txt](SOURCES.txt).
