# Color on the built-in screen · 22 December 2026

**Keep Hyprland's default color setting on build 58, and do not add a display profile.** With the default, ordinary sRGB content is labeled consistently from Hyprland to the driver. Display P3 photos lose their most saturated colors. Every other SDR color setting makes things worse on this build.

Whether the colors are *accurate* is unknown. Nobody has measured this screen under Linux, and one label in the driver is ambiguous. Three color patches and a colorimeter would settle that.

This was an offline review of saved source and records. Nothing was built, installed or shown on the display. I did not read your Hyprland settings.

## The mismatch

The driver tells Linux two different things about this panel.

| What it says | Where | Value |
|---|---|---|
| To Hyprland: "draw for this screen" | the EDID the driver builds | Display P3 |
| To the display processor: "this frame is" | the label on every SDR frame | BT.709, the sRGB primaries |

Both apply to this Mac. Its saved device tree records a P3 panel and display firmware 27.2.0.

On 22 November the driver authors [made the two agree](https://github.com/aurora-silicon/linux/commit/128023ecf2f7). On 30 November they [changed only the label](https://github.com/aurora-silicon/linux/commit/d0a4d32111aa), for firmware 27. That fixed sRGB with the default setting, which had been too vivid. It also means a compositor that trusts the EDID gets its colors converted twice. The label rule was unchanged upstream when I checked today.

## What each setting does on 58

These are **calculated** differences (CIEDE2000) for an ideal P3 panel that obeys the label. As a rule of thumb, above about 2 is visible side by side. They are not measurements of this screen.

| Hyprland `cm` setting | sRGB content, worst | P3 content, worst | Result |
|---|---:|---:|---|
| `srgb` (default) | 0 | 9.8 | sRGB is right. Saturated P3 is clipped; a skin tone was unaffected. |
| `edid` or `dp3` | 4.3 | 6.9 | Everything slightly dull |
| `wide` | 10.2 | 11.4 | Everything clearly dull |

- **A correct P3 display profile has the same fault as `dp3`.** Hyprland would convert to P3 and the display processor would convert again.
- **White and gray look right in every row.** Checking a white page cannot reveal this.
- **HDR (`hdr`) is labeled consistently in the source.** I did not evaluate its brightness, power or tone.
- **Video:** BT.709 video shares sRGB's primaries, so the same row applies. I did not check video gamma.
- **Apps matter too.** An app that ignores an image's profile shows P3 photos dull, whatever Hyprland does. I did not survey apps.

## The ambiguous label

The driver sends the number 2 and names it BT.709. Its own header says 1 is BT.709 in Apple's numbering. [Apple documents 2 as "unknown"](https://developer.apple.com/documentation/corevideo/cvcolorprimariesgetintegercodepointforstring(_:)) in its public Core Video numbering, and the driver's other values match that numbering.

The commit says the display processor converts the frame, but gives no measurement. If the firmware instead leaves "unknown" frames unconverted, all sRGB content on this Mac is too vivid today, by up to 6.9.

## Smallest check that settles it

Someone needs to be present, with a colorimeter. Change no settings. Show full-screen sRGB white, red and green, then read the chromaticity (x, y).

| Patch | Label works | Label ignored | `edid` or `dp3` is set |
|---|---|---|---|
| Red | 0.640, 0.330 | 0.680, 0.320 | 0.600, 0.339 |
| Green | 0.300, 0.600 | 0.265, 0.690 | 0.319, 0.542 |
| White | 0.313, 0.329 | the same | the same |

- Record `colorManagementPreset` and `currentFormat` from `hyprctl monitors` first. I found no saved record of either.
- Repeating the patches in macOS, at the same brightness with the same meter, would give a real parity result.
- This separates the three cases. It is not a calibration.

## Two small fixes compared

| | A: EDID says sRGB | B: label wide frames as wide |
|---|---|---|
| Change | one argument in the driver | three small driver edits |
| Default setting | unchanged | unchanged |
| `edid` | fixed | becomes worse (7.9) without the Hyprland fix, as on 58 with it |
| `wide` | still wrong | sRGB exact, P3 within 0.6 |
| P3 photos | still clipped | shown |
| Cost | none at run time. Hides the panel's real gamut from apps. | every sRGB window goes through Hyprland's color shader, and it needs 10-bit output |

**B is the better design, and I would not build it yet.** Hyprland already sends the signal B needs, but the driver ignores it on this panel in SDR. It should wait for the patch test, because it relies on the same firmware behavior. It should also be a choice for photo work, not the default, since the default skips the color shader entirely.

**Faults I replayed against B**

- **`edid` in Hyprland 0.56.2** draws in P3 but signals BT.2020, because it checks only a name. Hyprland has [since fixed that line](https://github.com/hyprwm/Hyprland/blob/f8f9425637746880df0a23662c4d892e9ed86c6e/src/output/Monitor.cpp#L2349).
- **A stale signal** after returning to `srgb` would make sRGB too vivid, by up to 11.1.
- **A panel that does not advertise BT.2020** gets no signal, so `wide` stays wrong. This Mac's advertised value is not in the saved records.
- **8-bit output** adds rounding of up to 0.9 and merges 11 of 256 steps in a blue ramp. At 10 bits it is 0.25 and merges none.

## Compared with macOS

- **Agree:** the driver authors report that macOS also labels its SDR desktop BT.709 and lets the display processor convert it. I have no trace from this Mac to confirm that.
- **Differ:** macOS apps [can state a color space per layer](https://developer.apple.com/documentation/quartzcore/cametallayer/colorspace) and the system converts when compositing. Apple's [general-use XDR mode is based on P3](https://support.apple.com/en-us/108321). On 58, Hyprland's SDR desktop is one frame with one sRGB label, so P3 cannot get through.
- **Differ:** Apple offers reference modes for photo, video and web work. I found no Linux equivalent here.

## What worked and what failed

- **Worked:** all 14 source facts and the device record were found. All 15 tests pass, including published CIEDE2000 pairs. The three diffs apply cleanly to copies of the saved source.
- **Failed:** one test assumed BT.2020 contains all of P3. P3 red lies just outside it, which is where B's 0.6 comes from. I corrected the test.
- **Not done:** the diffs have not been compiled or run. No accuracy, brightness, power or speed was measured.

## Reproduce

From the project root. `sources.py` prints the file and line for every claim about the saved source.

```sh
cap() { taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IBS "$@"; }
cap summit/system/colour/sources.py
cap summit/system/colour/test_colour.py
cap summit/system/colour/compare.py | cmp - summit/system/colour/results.json
```

Upstream versions read today: Linux driver `1d86aa679fb2`, Hyprland `f8f942563774`, Aquamarine `2148de7e5231`. I read current Aquamarine, not the installed version.
