# Screen-on power: what to try · 22 December 2026

**Leave the screen at 120 Hz and install nothing for this.** The saved records show no screen-on gap against the Mac that I can stand behind. The large screen-on cost on Linux is pictures that keep moving, mostly a working assistant window. Two fixes for that are already on this Mac, and both were measured. The crash was a [memory failure](../../resilience/README.md), not a display setting.

**What you should actually do**

1. Keep reduced motion on. When you walk away with Stay Awake on, use [eyelinux-away](https://github.com/nickyrice04/eyelinux/blob/main/desktop/away/README.md) or an empty workspace.
2. Spend about 15 minutes unplugged on [the test contract](CONTRACT.md). There is no proper Linux battery reading with the screen on.
3. Do not try a 60 Hz setting yet. Reasons below.

This was an offline review. I built nothing to install, and nothing ran on the display.

## What the records show

System power on this Mac, in watts. All Linux rows are on AC at brightness 240 of 600 and 120 Hz.

| Linux state | System | Backlight part |
|---|---:|---:|
| Locked, panel off | 4.45 | 0.03 |
| Empty workspace, nothing moving | 7.77 | 3.20 |
| Assistant working and visible | 23.19 | 3.64 |

- **How I split out the backlight:** it is the sensor called PDBR. Apple does not document it, but it fell to 0.03 W with the panel off.
- **A still screen costs its backlight and little else.** Without the backlight, lit and dark differ by 0.16 W. These were separate sessions, and the dark one was charging, so read it as "small". A looser check against another J716c allows up to about 1.2 W.
- **Tiny motion is expensive.** A 12 × 12 dot updating at 120 Hz added 5.2–5.5 W in all four runs.
- **Hiding the working assistant saved 14.7–16.2 W** in all eight pairs. **Reduced motion saved 7.0–8.2 W** in all four pairs, with the assistant and a terminal still visible.

## Is Linux worse than the Mac?

Not shown either way. No pair matches in apps, brightness, power source and power mode.

| | Linux | Mac |
|---|---:|---:|
| Light desktop, AC | 7.77 W, empty workspace | 8.89 W, apps open |
| Busy desktop, AC | 23.19 W, assistant working | 18.27 W, unspecified apps |
| Busy desktop, battery | none | 16.60 W |

The backlight part also differs: 3.20–3.64 W here against 1.68 W in the Mac battery run and 2.59 W in the busy AC run. The Linux screen may simply have been brighter.

**What the records cannot show**

- **Battery:** only three lit Linux readings exist (11.45, 8.04 and 8.00 W), taken around a lid test. None is a settled desktop.
- **Refresh:** every record here is at 120 Hz. No Linux power reading exists at 60 Hz or with variable refresh.
- **Wakes:** the 112 GPU messages per second [counted earlier](../../sleep/desktopidle/DESKTOPIDLE.md) were never tied to a program.
- **Waking the screen:** the lid turned the panel on in 0.22 s. Its energy was not measured.

## Why not 60 Hz?

- **A still picture has nothing to save.** Hyprland 0.56.2 draws only when something changes, and the build 58 driver notes say this panel already refreshes only as fast as new pictures arrive.
- **It is a risk after a crash.** The driver source says a true switch from 120 to 60 Hz crashes this display processor. Build 58 works around that by keeping 120 Hz and delaying pictures. I found no record of that path being used on this Mac.
- **It would feel slower.** In my model, a touch while something is moving takes 25.0 ms to show instead of 12.5 ms. The first picture after a rest is not delayed. This assumes Hyprland draws right after each refresh.
- **Hyprland's variable refresh setting would not help on 58.** The driver does not pass a lower limit to this panel. Build 80 and later can, with no published power figure.

## Would a policy that reacts to touch be better?

**Better than a blanket limit, but worse than stopping the motion.** It would run at 120 Hz for 2 s after a touch and 60 Hz otherwise.

These are **model results, not savings**, in watts against staying at 120 Hz, using the dot's 5.4 W. The range covers two unknowns: 60 Hz removes between none and half of that cost, and each pair of rate changes costs 0 to 5 J.

| Half hour of… | No change | Always 60 Hz | Reacts to touch | Motion stops when untouched |
|---|---:|---:|---:|---:|
| Reading, a short scroll every 20 s | 0 | 0 to 0.27 | **−0.25 to 0** | 0 |
| Watching a reply, a touch a minute | 0 | 0 to 2.7 | −0.08 to 2.6 | 5.2 |
| Hands busy, always moving | 0 | 0 to 2.7 | 0 | 0 |
| Still picture | 0 | 0 | 0 | 0 |

- **Do the changes pay for themselves?** Yes, if something keeps moving untouched for 0.4 to 9.3 s, unless 60 Hz removes less than a tenth of the cost. While reading, they only cost.
- **Half is an assumption.** It holds if part of the cost is fixed. The 0–5 J range is borrowed from starting and stopping the dot, which came to 0.8–3.6 J and could not be told apart from zero.
- **The best refresh design is per window**, slowing only windows you are not using. It has the same upside with no rate changes and a full-speed pointer. Hyprland 0.56.2 has no such option, so it needs a compositor patch. I would not start one before the battery test.

## Compared with macOS

- **Agree:** Apple's [guide for iPhone and iPad](https://developer.apple.com/documentation/quartzcore/optimizing-iphone-and-ipad-apps-to-support-promotion-displays) warns that high refresh rates can cost significant power. The dot test shows the same here.
- **Differ:** that guide says the system picks the rate from what the animations on screen ask for. Hyprland uses one rate for the whole screen.
- **Differ:** WebKit's current source [prefers about 60 updates a second by default](https://github.com/WebKit/WebKit/blob/main/Source/WTF/Scripts/Preferences/UnifiedWebPreferences.yaml). The saved Mac scrolling test ran at 60.0 with the panel set to 120 Hz. That is the per-window idea, done inside the browser.

## Other real options

| Option | Evidence | Status |
|---|---|---|
| Dim from 240 to 120 when idle | about 1.6 W, **estimated** from the backlight reading. A second J716c gives nearly the same slope. | The [dimmer](https://github.com/nickyrice04/eyelinux/blob/main/desktop/dim/README.md) is installed. It has never been seen working on battery. |
| Let the Wi-Fi and SD links sleep | 0.82–0.89 W, measured on battery by the [upstream author](https://github.com/aurora-silicon/linux/pull/6512) on another J716c | [Built for 79](../../clk79/README.md), never booted here. It is the best still-screen lead and needs its own supervised visit. |

Neither changes colors or pointer feel. Dimming does change brightness.

## What failed

- **No matched comparison was possible**, so there is no percentage against macOS.
- **No candidate was tried on hardware.** The request asked for that, but the limits for this task ruled it out.
- My first model charged the policy for its starting state. A test caught it.
- The first tests missed two of seven [deliberate faults](faults.py). Two added checks catch them.
- Some small text, file and download commands ran outside the CPU 3 wrapper or without its memory limit. All model, replay and test runs were inside it.

## Still needs a physical check

- Screen-on battery power, and whether the dimmer works. Both are in [the contract](CONTRACT.md).
- Whether a finished conversation still draws.
- Everything about 60 Hz: power, feel, and whether the workaround is safe here.

## Recheck

[replay.py](replay.py) rebuilds [measured.json](measured.json) from the saved receipts and lists their hashes. [policy.py](policy.py) rebuilds [model.json](model.json). The 16 [tests](test_panel.py) also confirm the driver lines quoted above and that the Hyprland files match 0.56.2.

```sh
run() { taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IBS "$@"; }
run replay.py | cmp - measured.json
run test_panel.py
run faults.py
```

Driver source, build 58: 60 Hz crash note, delayed pictures, panel pacing.
