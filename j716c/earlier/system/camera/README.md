# Joining a video call: the camera

**Until its first use after each start, this laptop's camera offers one size, 1920x1080. After that it offers five.** Most call sites should still work the first time, because Chromium shrinks the picture itself. A program that insists on 1280x720 can fail, and trying again doesn't help until something else has used the camera.

This is the same on 58, 79 and 84. I found it by reading the source and the saved device trees, and [an upstream change describes it too](https://github.com/aurora-silicon/linux/pull/1835). That change fixed the 14-inch M5 Pro and left this model alone.

**Nothing is installed, and I did not open the camera.** Both fixes below are untested source patches that have not been compiled.

## Your questions

| | 58 | 79 |
|---|---|---|
| **Phantom camera in the chooser?** | Unlikely. There is one "MacBook Pro Camera", and Chromium skips the video converters | Same. Its extra converters are skipped too |
| **Can the size request fail?** | Yes, for strict requests before the first use | Same |
| **Different choice?** | – | No. Same name, sizes, frame rates and tuning file |
| **Sensitive to the tuning file?** | Missing: the camera works, untuned. Too short or wrong version: **it won't start** | Same |

## What a page gets

Results from a model of the driver and of Chromium 153's own rules, run on the saved device trees:

| The page asks for | First call after a start | Later calls, or first call with either fix |
|---|---|---|
| 1280x720, preferred or exact | 1920x1080, shrunk to 1280x720 | 1280x720 |
| 640x480, preferred | 1920x1080, shrunk to 640x480 | 640x480 |
| 1920x1080, preferred | 1920x1080 | 1920x1080 |
| At least 1280x720 | 1920x1080 | 1280x720 |
| Exactly 1280x720 or 640x480, no scaling | **Fails** | Works |
| No size | 1920x1080 | **640x480**, with the sides cropped |
| At least 60 fps, or at least 4K | Fails | Fails. The camera doesn't offer them |

**The trade-off is the "no size" row.** Such a page already drops to 640x480 on its second call. With a fix it would do so on the first call too.

## The fixes

| | A. List the sizes | B. Work them out at start-up |
|---|---|---|
| **Change** | Four more sizes in this laptop's device tree (58, 79) | The driver runs its existing size step before the camera appears (58, 79) |
| **Sizes on the first call** | All five | All five |
| **List changes after first use** | No | No |
| **Helps** | This model only | Every Mac whose driver waits for first use (three chip families in the source) |
| **If the driver's sizes change later** | Needs editing | Follows along |
| **Needs** | A rebuilt device tree | A rebuilt camera driver for the same kernel |
| **Undo** | Start the previous boot entry | Start the previous boot entry |

**B is the better fix, and the one to send upstream. A is the easier first trial,** since it changes data only. Use one or the other. Both give exactly the sizes and crops the driver already uses after the first call.

I ruled out waking the camera at login, which would turn it on without you asking, and a virtual camera, which adds a service and a second chooser entry.

## Tuning file check

The existing health check notices a missing or changed tuning file. It would not notice one that was already damaged when its baseline was saved. This reads only the file's size and first four bytes, and prints only a verdict:

```sh
python3 -I summit/system/camera/camera_call.py tuning /usr/lib/firmware/apple/isp_2224_01XX.dat
```

I tested it on made-up files and have not run it on yours. "Accepted" means the size and version match, not that the contents are intact.

## Also worth knowing

- **79 shows no on-screen camera dot** by default. The green light is the indicator.
- **79 can link the camera to the Neural Engine** for noise reduction. The file it needs is not in our saved firmware list, so the link should stay off. If that file is added later, a first call could fail and the next one work. I found no upstream test of this link on an M5 Max.
- **Camera through PipeWire** is off in Chromium unless you turn it on. PipeWire keeps the first size list it reads, so apps may still see one size after the camera has been used, until PipeWire restarts. Either fix avoids that.
- **Pages that demand a front-facing camera** (`facingMode: {exact: "user"}`) should fail in Chromium on any Linux laptop, because it reports no direction.
- **Flicker:** Chromium picks 50 or 60 Hz from your time zone. Programs that don't set it get 50 Hz, which can flicker under US lighting.

## Compared with macOS

Nothing was measured on a Mac. Apple documents [a camera's formats](https://developer.apple.com/documentation/avfoundation/avcapturedevice/formats) as a property of the device, and I found nothing saying the list changes after first use. Linux differs there, and both fixes remove the difference. macOS also offers [Desk View](https://developer.apple.com/documentation/avfoundation/avcapturedevice/devicetype-swift.struct/deskviewcamera) as a second camera. Linux doesn't on this model, so one chooser entry is correct.

## What worked, what failed, what's left

**Worked**
- All five saved device trees (58, 79 and 84) give one size before first use and five after.
- 18 offline tests pass in under a second. They compare the model with both kernels' source and the driver's own unit-test values, and include deliberate mistakes.
- Both patches apply cleanly to 58 and 79.

**Failed or not done**
- The patches are not compiled.
- The browser model covers width, height, frame rate and scaling. It leaves out shape (`aspectRatio`) requests and other cameras.
- I found no saved record of this laptop's camera streaming. Upstream reports [150 frames at 1920x1080](https://github.com/aurora-silicon/linux/pull/1253) on the same model. The four smaller sizes have no such record here.

**Needs you, on the real camera**
1. After a fresh start, before any app uses the camera, run `v4l2-ctl -d /dev/video0 --list-formats-ext`. Expect one size. This should not turn on the green light.
2. In Chromium's console on any `https` page, run the strict request below. Expect `OverconstrainedError`.
3. Open a normal camera preview, close it, then repeat 1 and 2. Expect five sizes and no error.
4. With a fix on a trial entry, step 1 should show five sizes straight away. View each size briefly and check that it is centred and not stretched.
5. Do the same on 79, including a second call after closing the first.

```js
const s = await navigator.mediaDevices.getUserMedia({video: {width: {exact: 1280}, height: {exact: 720}, resizeMode: {exact: "none"}}});
s.getTracks().forEach(t => t.stop());
```

## Run it again

```sh
summit/system/camera/check.sh                                  # tests, and do the patches still apply
python3 -I summit/system/camera/camera_call.py calls FILE.dtb  # the table above, for any device tree
```

Sources and versions are in SOURCES.txt.
