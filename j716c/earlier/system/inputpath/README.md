# Trackpad input on the J716c under kernel 58

**Kernel 58 has one gap worth fixing: it never labels a palm on this trackpad.** In the offline replay, a resting palm moves the pointer, and scrolling next to it starts 264 ms late (312 ms instead of 48 ms). Kernels 71 to 84 fix this with an identical trackpad driver, so the installed kernel 79 already has the fix.

Ordinary pointing, two-finger scrolling and three-finger swipes came out the same on kernel 58 and kernel 84. I found no avoidable delay there that is worth a change.

**Recommendation:** make no change now, while the machine stays on kernel 58. When it moves to 71 or later, load the staged libinput 1.32.0-2.6 with it. That libinput does nothing on kernel 58, because its Apple handling only switches on when the kernel can report palms.

Nothing here was tested on the physical trackpad. No device, display, session, config or package was touched.

## Results

The replay compiles the real kernel driver code and the real libinput 1.32.0, then feeds them made-up contacts in virtual time. The times are what that code does, assuming one report every 8 ms. I repeated everything at 4 and 11 ms, and all 19 checks passed at each rate.

| Synthetic case | Kernel 58, installed libinput | Kernel 58 + device tree candidate | Kernel 71–84 driver | Kernel 71–84 driver + libinput 2.6 |
| --- | --- | --- | --- | --- |
| Palm rolls 13 mm on the pad: pointer travel | 12.7 mm | 0 | 0 | 0 |
| Same, light hand (contact class 13) | 12.7 mm | 12.7 mm | 0 | 0 |
| Widest intended finger published for this pad | points normally | same | same | same |
| 30 mm scroll beside a resting palm: start delay, distance lost | 312 ms, 12.2 mm | 48 ms, 1.6 mm | 48 ms, 1.6 mm | 48 ms, 1.6 mm |
| Scroll with a thumb resting 8 mm from the bottom edge | 208 ms, 8.0 mm | same as 58 | same as 58 | 48 ms, 1.6 mm |
| Scroll with a thumb resting 25 mm up | 312 ms, 12.2 mm | same | same | same, still unsolved |
| Finger lands 100 ms after the last of four keys: wait before the pointer moves | 404 ms | 404 ms | 404 ms | 76 ms |
| Plain two-finger scroll at 10, 40 and 150 mm/s: start delay | 160, 48, 24 ms | same | same | same |
| Three-finger swipe at 60 mm/s: libinput start, then Hyprland start | 48, 64 ms | same | same | same |

The plain scroll delay is mostly distance: libinput waits for about 1.5 mm of travel before it calls the motion a scroll. Hyprland then adds its own 5-unit threshold to swipes.

## Cause

- The J716c trackpad node in kernel 58 has neither `apple,touch-states` nor a palm rule. Several other laptops have one or both. I confirmed this in the installed device tree files: 58 lacks them, 79 has `apple,touch-states`.
- Without a palm rule, the kernel 58 driver reports every contact as a finger and does not advertise the palm tool type. The Aurora libinput patches check for that tool type before doing anything.
- From kernel 71 the driver recognises palms on its own. The driver source is identical in the five versions I compared: 71, 76, 79, 82 and 84. [Upstream tested it on a physical J716c](https://github.com/aurora-silicon/linux/pull/6060), including three-finger swipes.

## Candidates tried under the same controls

1. **Device tree change for kernel 58**, in candidates/0001. It adds two properties the kernel 58 driver already understands, and removing them reverts it. The limit of 1200 sits between the published J716c figures: intended touches of a hand class reached 1144 and palms started at 1378. That is only a 5% margin above the widest intended touch. Both properties are needed: with the palm rule alone, a finger that reuses a lifted palm's ID stops working. check-dt.sh compiles it. The unpatched build is byte-identical to the installed kernel 58 file, and the patch adds only those two lines.
2. **The kernel 71–84 driver. This is the better option.** It also catches light hands and needs no hand-made boot file.
3. **A libinput change, rejected.** libinput discards two reports whenever a finger lands. Discarding one starts motion 8 ms sooner. If the position is still settling after touchdown, unwanted pointer movement grows from 2.7 to 5.1 mm. Upstream recorded that kind of drift on the related J700.

The touch-state property has a cost. If a landing finger looks broad straight away, motion starts 16 ms later (32 ms instead of 16 ms). In exchange, unwanted movement drops from 5.9 to 2.1 mm at 8 ms reports. At 4 ms reports there was no such gain (1.9 mm before, 2.1 mm after). The kernel 71–84 driver makes the same trade.

## Checked and left alone

- **Extra kernel worker hop.** Trackpad reports pass from the interrupt thread to an ordinary-priority worker, through kernel 84 as well. I did not time this hop. As a stand-in, archived wake-ups under an 18-thread load were about 0.05 ms at the median, under 1 ms at p99 and 2.5–3 ms at p99.9. That is too small to justify an untested driver change.
- **Hyprland real-time priority.** Hyprland asks for it. The installed files grant no permission for it, so it probably runs at ordinary priority. I inferred this from the package and limits files, not from the running process. The same archived timings suggest little to gain, and real-time tasks can push the CPU to its top frequency.
- **Slot swaps.** When one finger lifts as another lands in the same report, kernel 58 hands the slot over. libinput caught the resulting jump in every case tried.

## Compared with macOS

| Topic | Evidence | Verdict |
| --- | --- | --- |
| Tracking a contact by the controller's ID and touch state | The kernel driver notes say this was decoded against macOS on a J815 | Kernel 58 differs on the J716c; 71 and later agree |
| Switching desktops by swipe | [Apple documents](https://support.apple.com/en-us/102482) a four-finger swipe, three in some versions | Differs: Hyprland's gesture line is commented out, so three-finger swipes do nothing |
| Scroll momentum | [Apple documents](https://developer.apple.com/library/archive/documentation/Cocoa/Conceptual/EventOverview/HandlingTouchEvents/HandlingTouchEvents.html) momentum phases in system scroll events (archived guide) | Different design: libinput reports the stop, about 20 ms after lift here, and leaves momentum to each app |
| Input latency, scroll threshold, delay after typing | No macOS measurement in `summit/mac-reference` or in the Apple pages I searched | Unknown; no claim either way |

Workspace swipes are the owner's choice. The ready-made line is in `~/.config/hypr/input.lua`, line 54.

## Still needs a physical check

1. The real report rate, and how contact size and position behave as a finger lands on this pad.
2. On kernel 71 or later with libinput 2.6: type with a palm resting on each side, then point, click and scroll straight away.
3. Scroll with the other thumb resting low, then about 25 mm up. The second case may still feel slow.
4. Three-finger swipes, if the gesture is enabled.
5. Hyprland's actual scheduling policy.

## Limits

- Contact shapes are invented from ranges in the driver notes and PR 6060. They show how the code reacts, not how often it happens in daily use.
- The pad size (156 × 96 mm at 100 units per mm) comes from PR 6060 and is approximate. The class-13 and typing-brush tool sizes (1300) are my assumption.
- Clicks, haptics, hibernation, the Hyprland process and app rendering are not covered. The Hyprland swipe figure applies its published threshold to libinput's output.

## Reproduce

```bash
./run.sh            # rebuild from pinned sources, check at 8, 4 and 11 ms (about 20 s)
./run.sh 8          # one report rate; a few seconds once built
candidates/check-dt.sh
```

Every source file must match a pinned hash before it is compiled. The checks include controls that must show the fault on kernel 58. A deliberately wrong candidate and an altered source file were both rejected.

- harness/: driver and libinput replay, scenarios and checks
- results/: full output for every combination
- upstream/: pinned kernel 84 files and PR records, about 0.6 MB downloaded

`build/` is scratch and was deleted after the last run. Compiles, replays and checks ran under the required resource wrapper on CPU 4. Small file reads, `git`, `curl`, short edit scripts and one brief replay ran outside it.
