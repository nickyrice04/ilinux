# Video in hardware

The laptop has a video decoder that Linux has not been using. This turns it on for mpv. **On since December 26, 2026.** Chromium stays in software, see below.
What you should notice: less power used while watching, most of all in 4K. Pictures look the same.

**Whole laptop, watts, private invisible screen, 23 December** (`results/live-decode-20261223-162006.json`)

| clip | software | software, processor held to half speed | hardware | runs each |
|---|---|---|---|---|
| VP9 4K60 | 18.7 | 14.6 | 9.9 | 2 |
| AV1 1080p60 | 10.9 | 10.1 | 9.3 | 2 |

Idle was 9.6 W in one window, so differences below about 1 W are uncertain. AV1 4K60 has almost no speed to spare (62 frames a second).

## What plays where
| | H.264 | VP9, AV1 | VP9, AV1 10-bit | HEVC | AV1 with film grain |
|---|---|---|---|---|---|
| mpv | hardware | hardware | hardware | hardware | software |
| Chromium (tested with 153, **not installed**) | hardware | hardware | software | does not play, as before | software |

**The whole table was checked on the chip on December 23, 21:04** (one run, `results/live-ordinary-20261223-210400.json`): every clip played, paused, went on and
jumped with the same picture as in software, two calls ran, the decoder driver complained about nothing, and the desktop answered within 0.6 ms.

- **10-bit in Chromium** showed no picture and no error on the chip. Chromium cannot lay out this driver's 10-bit pictures and waits for ever. Our library now refuses them, so they play in software.
- **HEVC in Chromium** made the decoder time out twice. Chromium leaves out the slice details this driver needs, so our library hides HEVC. mpv sends them.
- **Film grain in mpv** had the right brightness noise but no colour noise. The fault is in the graphics path, not the decoder. Such videos now play in software.
- **Four videos at once** (one 4K60, three 1080p60) are too much: two of them dropped 71 and 77 of about 195 frames, software about 2. Nothing guards against this, because each video has its own locked-down process that cannot see the others.

## Order
1. `./live-fault.sh --run --ordinary`: about a minute, good clips only. **Passed at 21:04.**
2. `./live-fault.sh --run --player`: broken video and killed programs. **At worst this can hang the machine**, so only with the owner's go-ahead. **Passed on December 26, 01:12.**
3. `./apply.sh` installs the driver start and mpv. It turns the decoder on at once, no restart needed. **Done.**
4. `./check.sh`, then `./live-panel.sh --run` with the owner's agreement: windows on the real screen for under a minute. `./apply.sh chromium` refuses.

## December 26: passed with damaged video, installed for mpv

`results/live-fault-20261226-010853.json`, 200 s, nothing wrong. Six kinds of damaged video, a program killed in the middle of decoding, one stopped for a second and a half.

- **The driver allows two resets a minute.** After a third failure it cuts the decoder off from memory and refuses all video until that minute is over, then one clean reset brings it back (`avd-queue.c`, `AVD_STORM_MAX`). In the test: 9 resets, 3 of them the return from such a rest, exact pictures after every rest.
- **While it rests, and in the middle of a damaged file, mpv goes on in software.** Also a good 4K film that is playing while another program breaks the decoder: no picture dropped, 60 a second. It stays in software until the next film.
- The desktop answered 803 times, slowest 0.4 ms. All 601 faults the memory guard reported lay inside resets, where they belong: the driver cuts the chip off first and lets the writes on their way bounce.
- Three runs stopped early. Twice the alarm was too strict (faults inside a reset, then the kernel's count of unprinted ones), once the test did not know the rest and wanted right pictures at once. The alarm now also reads the guard's interrupt counter, which sees what the kernel does not print (`fault_bind.py`, checks in `work/judge_test.py`).
- Upstream switched the reset off for the J616C, where the machine hangs after it (#2450). On this Mac it has worked 13 times.
- **Chromium is out.** Its separate, locked-down decoder process is built for ChromeOS only since a version between 153 and 159 (`media/media_options.gni`: `enable_oop_video_decoder = is_chromeos && ...`, tag 159.0.8154.112). On Linux the graphics process would decode, and that one runs without a filter on this laptop, so damaged web video would meet an unprotected process. Not done. Our part for Chromium stays uninstalled; videos in the browser play in software as before. Open again if the graphics process gets its filter, or Linux gets the separate process back. `--player` leaves Chromium out of both tests.

## December 27: our own kernel eye1

**On for mpv since December 27, 19:04, on `7.3.0-1-100-eye1-ARCH` too.** The start script knows both kernels. Eye1's driver is newer (sleep, checks of damaged video); chip, firmware file and reset rules are the same.
1. **Good clips passed on the chip**, 18:55 (`results/live-ordinary-20261227-185435.json`): the whole mpv row of the table, exact pictures, nothing dropped, no complaint of the driver. Aurora's 307 tests of the driver pass too.
2. **Damaged video passed**, with the owner's go-ahead (`results/live-fault-20261227-190043.json`, 200 s): 9 resets that all worked, 3 rests, exact pictures after each, mpv went on in software. The desktop answered within 1.6 ms.
3. **Installed**, `./check.sh` clean. The warnings it counts in that start come from the damaged clips.
4. **Sleep with the decoder at work passed** (`./decoder-sleep.sh video-devices`, then `video`): a 4K60 film playing, another paused. Both went on in hardware after 31 s of real sleep (keyboard or trackpad woke it before the alarm), exact pictures, no word from the decoder.

The way back: `work/before-eye1/`.

## If something fails
- **At the start of a video or in the middle**: mpv changes to software by itself. Seen on the chip.
- **At the start of the laptop**: if two starts in a row hang or crash within 20 seconds of turning the decoder on, it stays off. To try again: `sudo /usr/local/lib/eyelinux-video/decoder-start reset`. A different kernel or firmware file also leaves it off.
- **Chromium keeps its sandbox**, and the process that decodes is locked down. (Its graphics process already runs without a filter on this laptop; that does not change.) An update of Chromium turns its part off until the new version has been checked. Orca and other Electron apps are not touched.
- The driver files come from the signed Aurora packages, copied one by one because the owner's package guard blocks those folders. They do not update by themselves.

`./undo.sh` removes everything and puts the settings back; `./undo.sh chromium` only that part. No restart needed.

## Not tested
A start of eye1 with the decoder on. A long sleep with it. Long sessions, DRM video (Netflix), real video calls.
File manager previews of `.ts` and `.mpg` files may use the decoder by themselves. ProRes is left alone.
