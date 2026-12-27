# Why browser video dropped frames in the December 21 tests

**The private display clock is the leading explanation for the GPU-composited Wayland results. The laptop panel was never tested.** The evidence weighs against decoding, pixel readback and page scripts for these small clips. A corrected virtual display removes the drops in an offline replay. Confirmation needs a real browser rerun. See the [display driver comparison](../tools/DISPLAY.md).

The [saved results](../../webapps/docs/RESULTS.md) cover 168 plays of two-second, 30 fps clips. Everything marked *replay* below is a model built from the published source of the versions that ran. Everything else was measured on December 21.

## What caused it

| Suspect | Finding | Evidence |
|---|---|---|
| Display timing | Leading explanation for the virtual output | On private Wayland with GPU compositing, frames came every 34.8 ms (median) where 33.3 was due. 50 of 90 clips lost more than two frames. Long hitches explain at most 6% of the lost time. The rest is a small, steady stretch. |
| Decoding | Ruled out here | Separate decode checks took 0.2 ms per frame (median), 0.94 at worst. VP9, AV1 and H.264 all lost 2.7 frames per clip. Headless runs used the same software decoders, and none of their 24 clips lost more than one. |
| Frame submission | Not late, but it feeds the fault | The replay fits a delay of about 3 ms from browser tick to display. A sound display clock absorbs that. This one adds part of it to every frame. |
| Event loop or readback | Ruled out | In the same browsers, clips lost 2.67 frames with pixel readback and 2.75 without. |
| Test page | Incomplete | It could not see the display clock. Its "presentation" time is when the browser picked the frame, not when a screen showed it. |

Three parts combine:

1. The virtual display in wlroots 0.20.3 has no fixed refresh. It cuts 16.67 ms to a 16 ms timer and restarts it at each commit. It correctly reports its refresh as unknown and does not claim vsync. The current development version does the same.
2. Chromium treats every such report as vsync and replaces an unknown refresh with 60 Hz. Its frame clock restarts from each frame's own delay and falls behind by about 1.5 ms per frame. This also explains why the 120 Hz test still ran near 60.
3. For video, Chromium also skips ticks that come too soon. It cannot catch up with a short frame, so it drops a whole one.

## Does the replay hold up?

I fitted the delay and its variation to the median and 95th percentile intervals only. The other values are predictions.

| Private Wayland, GPU compositing | Recorded | Replay |
|---|---|---|
| Frames dropped per clip | 2.71 | 2.78 |
| Clips losing more than two | 56% | 50% |
| Mean interval | 34.9 ms | 35.0 ms |
| Canvas animation at "120 Hz", median | 16.1–17.9 ms | 17.1 ms |
| Canvas animation at "120 Hz", 95th percentile | 20.8–21.2 ms | 20.8 ms |

- My first model lacked the tick-skipping rule. It predicted no drops and 17 ms catch-up frames. Only 1 of the 90 clips had an interval under 24 ms, so I rejected that model and found the rule in the source.
- A steady but slow 57.5 Hz display does not fit either. It gives no drops and catches up with 17 ms video frames.
- At 60 Hz the replay settles into one of two animation rhythms, depending on the first frames: 16.25 or 17.3 ms (median). All 16 canvas pages recorded 16.2–16.6. Only one page, a WebGPU one, matched the slower rhythm, at 17.2. The replay cannot say which rhythm a run will get.
- The order in which Chromium receives the reports is my reading of the source. Refitting with the other order gives 2.68 drops.
- The replay leaves out start-up, which cost the headless clips half a frame on average.

**Inconclusive:** On the CPU-composited Wayland route the replay predicts 0.1 drops and the record shows 1.0. That route uses different browser code. The six XWayland clips with GPU compositing lost 2.3 each and were not modeled.

## Candidates

All rows use the same modeled delay. The tests compile the real wlroots file, original and patched, and run it under a simulated clock.

| Change | Drops per clip at 60 / 120 Hz | Verdict |
|---|---|---|
| Original | 2.78 / 2.78 | |
| Report the refresh, round the timer up | 2.78 / 1.83 | Rejected. Knowing the rate does not fix the phase. |
| Fixed refresh grid | 0 / 0 | Superseded. It mishandled state-only commits and delayed timers. |
| Grid with pending commits | 0 / 0 | Use for a private trial. Passed the real timer and transition checks. |
| Chromium ignores reports without vsync | 0 at 60 Hz | Also works, but needs a browser build and affects every compositor. Better raised upstream. |

The page patch saves each frame's times and adds one check per clip that names a drifting clock. Every existing check and limit stays, so a clip that fails today still fails, now with its cause.

## Compared with macOS

Both systems aim to follow the display's own clock. On a Mac, Chromium takes frame times from a display link and does not adjust them from output reports. Apple tells apps to choose the next picture from [targetTimestamp](https://developer.apple.com/documentation/quartzcore/cadisplaylink/targettimestamp), the time the next frame will appear. On Linux, Chromium runs its own timer and corrects it from compositor reports. That works only if the reports come from a steady clock. The [Wayland specification](https://gitlab.freedesktop.org/wayland/wayland-protocols/-/blob/main/stable/presentation-time/presentation-time.xml) allows zero for an unpredictable refresh and forbids claiming vsync from software timing, so wlroots is within the rules. There is no Mac recording of this test to compare.

## To integrate

1. From the project root, run `patch -p1 -d summit/webapps < summit/system/webtiming/candidate/webapps/video-clock.patch`. Add `-R` to undo it. It applies cleanly to today's pages.
2. Build wlroots 0.20.3 with the revised patch in a separate lab copy. Preserve the original verified package and receipts. This is independent of the system package.
3. In a free test slot, rerun `wl-default` and `wl-vulkan` with `canvas2d,video,video-events` at 60 and 120 Hz. The clock check should pass with at most one drop per clip. Drops with a steady clock would point to a real browser problem.
4. The [browser overview](../../webapps/README.md) and [results](../../webapps/docs/RESULTS.md) now distinguish the synthetic display from the untested built-in panel. The GPU sandbox finding is unaffected.

## Still needs a physical check

- **The built-in panel.** Play the patched page in a normal window with the owner present and read the clock check first. The panel driver stamps completed frames in software and can shift them by up to 1 ms. In the replay, random errors up to 1 ms on a steady display cause no drops. I did not trace which firmware path this panel uses or what refresh Hyprland reports.
- **The corrected virtual display with a real browser.** The full library has not been built.
- **Larger video.** These clips are 256 × 144 and say nothing about 4K, power use or long playback.

## Reproduce

```sh
cd summit/system/webtiming
run() { taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- "$@"; }
run python3 -IB test/test_webtiming.py
b=$(mktemp -d) && run sh test/build.sh "$b" && run python3 -IB analyze.py "$b" --out results.json; rm -r "$b"
```

All 11 tests pass, including the patched page logic in a JavaScript shell without a browser. Two runs gave identical [results](results.json). Sources and hashes are listed.

No browser, decoder, GPU, display or service was used, and nothing outside this folder was changed. Scripts and compiles used the wrapper. Plain file reads, small edits and public downloads did not. Two attempts to start Node under the memory cap aborted at 03:17:56 and left two crash records without core files. They may have triggered a desktop notification.
