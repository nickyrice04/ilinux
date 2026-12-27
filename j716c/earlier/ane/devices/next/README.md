# readiness.py: AVD driver name and USB webcam names · 21 December 2026

`readiness-names.patch` fixes two mistakes in how `../readiness.py` labels video nodes. It is staged only. `readiness.py`, its tests, the exact rule and the published 0.1.0 bundle are unchanged.

## What was wrong

| Case | Now | With the patch |
|---|---|---|
| AVD decoder, normal udev data | `other`, missing from `codec_nodes` | `codec` |
| AVD marked as a capture device by udev | listed as a **camera**, no warning | `codec`, with the existing `codec_marked_capture` warning |
| AVD without udev data | `unknown` | `codec` |
| USB webcam named, for example, "USB MJPEG Camera", without udev data | `codec`, missing from `cameras` | `camera` |
| Device with an unknown driver and a codec-like name, without udev data | `codec` | `unknown` |

1. `M2M_DRIVERS` listed `apple-avd`. That is the module file. The platform driver, which is what sysfs shows, is `avd`.
2. Without udev data, the product name was checked before the driver. Now only the driver counts in that case.

## What was checked

- **Driver names:** the module files saved for build 58 (the local `58-dart1` rebuild) and build 79 were read as data, not loaded. Both register `avd`, `apple-isp`, `apple-prores`, `apple-jpeg`, `apple-ave` and `apple-scaler`. The build 58 source and `evidence/devices/m2m-card-names.txt` agree.
- **Exact rule:** the driver list now equals `ENGINE_DRIVERS` in `m2m_rule.py`. The eight names in the rule file are correct and need no change; both builds contain all of them.
- **ISP:** already correct. The camera and the optional "Desk View Camera" node are both `apple-isp` and stay cameras with or without udev data.
- **Saved reports:** all eight nodes in the saved live report and baseline keep the same label. No AVD node exists on 58 or 79 today, because its firmware is not installed.

## Tradeoffs

- An unknown driver without udev data is now `unknown`, even if it really is a codec. A new Apple engine needs its driver name added to the list.
- Without udev data, a webcam's metadata node is also labelled `camera`. That was already so for ordinary names, and nothing the tool reads can separate the two. `udev_data_missing` is still reported.
- A baseline saved by the old version **while AVD was bound** will show one `kind` change as camera drift. Save a new baseline in that case. The existing saved baseline is not affected.
- The version stays 0.1.0, because the existing tests check it. Raise it when you publish, so the two versions can be told apart.

## Apply and test

```sh
git apply --check summit/ane/devices/next/readiness-names.patch
nice -n 19 prlimit --as=134217728 --cpu=12 --core=0 --fsize=1048576 -- \
  python3 -IB summit/ane/devices/next/test_next.py
```

All 14 tests pass on the current file and on a patched copy. They run both versions on the same made-up trees, so the old mistakes are shown as well as the fixes. They also run the existing readiness cases (13) and drift cases (12) on the patched version, in the same process. Nothing but `M2M_DRIVERS` and `classify` changes.

## Not tested

- A real AVD node, a real USB webcam, and a real system with missing udev data.
- The tool on a running build 79.
- A rebuilt bundle.
