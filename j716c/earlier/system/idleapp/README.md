# Eyelinux window: stop asking about corners every 15 seconds

**The [patch](corner-refresh.patch) makes the Eyelinux window silent when nothing changes, in the background or in front of you.** Corners also update sooner after a theme or corner change. The [integration checks](../checks/README.md) compiled the candidate against Qt 6.12 and ran its offscreen tests on synthetic inputs. The installed version is unchanged.

The saving is small. I estimate the installed version uses 0.5–0.7 s of CPU per hour for this, about 0.02% of one core. I have no watt figure.

| | Installed | Simple alternative | Patch |
|---|---:|---:|---:|
| **Times `hyprctl` starts in an hour** | | poll only while focused | |
| Window in the background | 240 | 0 | 0 |
| Window focused, nobody touching it | 240 | 240 | 0 |
| Background, with 60 text copies in other apps | 300 | 60 | 0 |
| Twelve short visits to the window | 244 | 12 | 12 |
| **Time until the corners are right, median** | | | |
| Theme switch, Hyprland reloads 0.3 s later | 7.6 s | 7.3 s, or missed if unfocused | 0.8 s |
| Sharp or rounded chosen, window unfocused | 7.5 s | missed until focus | under 0.1 s |
| Back to the window after editing your own Hyprland config | 6.1 s | under 0.1 s | 0.2 s |
| First answer lost at startup | 12.8 s | 13.0 s | 2.3 s |

These counts and times come from running the real `theme.cpp` on a simulated clock, with a pretend Hyprland. The full table has every case.

## What was wrong

The app has one repeating timer, in [theme.cpp](https://github.com/nickyrice04/eyelinux/blob/main/apps/eyelinux/src/theme.cpp). Every 15 seconds it starts `hyprctl` to read the corner rounding, whether or not the window can be seen. Each start costs 2.1–2.7 ms of CPU (measured with the installed `hyprctl` and a pretend Hyprland).

There is a second, less obvious cause. The app watches `~/.local/state/omarchy` for theme changes, and the clipboard history is saved in the same folder. **Each text copy in any app therefore makes Eyelinux reload its theme and start `hyprctl` once** (trace with the installed clipboard helper and made-up text).

I found no other repeating work in the app's source. There are no looping animations. Device, power and memory readings run only at startup or on request.

## What the patch does

1. It asks at startup, after a theme change, after a corner or gap choice in Omarchy, and when the window gets focus.
2. After a file change it looks again at 1, 4 and 15 seconds, because Hyprland can reload late. Then it stops.
3. It ignores the clipboard and other files next to the theme. The app still wakes about three times per copy to see that nothing it needs has changed.
4. If `hyprctl` stops working, it tries three more times and then waits for the next focus or file change. The installed version keeps trying every 15 seconds.

**Focus.** The question waits 150 ms so it stays clear of the first frames. Starting `hyprctl` held up the caller for 29–49 µs, median of each run, in a small test program. A 120 Hz frame lasts 8,333 µs. If the corners have not changed, nothing is redrawn. Focus asks at most once every 15 seconds, so moving the pointer in and out cannot exceed today's rate. The simple alternative asked 200 times in ten minutes in that test, against 40 for the other two.

**Sleep and lock.** Nothing repeats while locked or asleep. At most, the few looks after a file change finish. After unlock the window asks once when it gets focus. The 15-second limit uses a clock that stops during sleep, when nothing could change the corners anyway.

**Hotplug.** The patch leaves device checks alone. Docking with the lid closed adds a file to the folder it now watches, which costs four questions and no redraw.

## One thing gets slower

If you change rounding in your own Hyprland config, an Eyelinux window that never gets focus keeps the old corners. Today it catches up within 15 seconds. If you leave the window and come back within a few seconds, the update can still take up to 15 seconds, as now.

## Other options

- **Ask Hyprland's socket directly.** An answer took 18–22 µs. With so few questions left, that would save about 30 ms of CPU an hour at twelve visits. It would add a Qt module and tie the app to Hyprland's protocol. Not worth it now.
- **Listen for Hyprland's reload event.** The Omarchy shell does this. A listener also receives every window event, [four for each title change](../idlescan/README.md), so a hidden window would keep waking. I did not build it.

## Compared with macOS

- **Agree:** Apple tells apps to [notice when they are no longer in use and suspend work](https://developer.apple.com/library/archive/documentation/Performance/Conceptual/power_efficiency_guidelines_osx/AppNap.html), and to [respond to events instead of polling](https://developer.apple.com/library/archive/documentation/Performance/Conceptual/power_efficiency_guidelines_osx/Timers.html).
- **Differ:** macOS can also slow the timers of a background app by itself, which it calls App Nap. Hyprland tells a window when its workspace is hidden, and [Qt then treats the window as not visible](https://github.com/qt/qtbase/blob/v6.12.0/src/plugins/platforms/wayland/plugins/shellintegration/xdg-shell/qwaylandxdgshell.cpp). I found nothing in the code I read that slows its timers, so the app has to do that itself.

This compares public documentation and source. There is no matching Mac measurement.

## Tests

```sh
cd ~/Projects/eyelinux/summit/system/idleapp
tests/run report     # all three versions, and the patch against its rules
tests/run faults     # twelve deliberate faults
tests/run patches    # applies with the memory notice, in both orders
tests/run cost forward   # or reverse
tests/run copies
```

- The patch met every rule, and all twelve deliberate faults were caught.
- It applies with the [memory notice](../../resilience/headroom/ui/README.md) and its sampler in either order, with identical results, and comes off cleanly. The notice's 17 checks still pass.

Each command runs on CPU 3 inside a sandbox with no network, session, `/run` or `/sys`. File changes are real. Timers, focus and Hyprland are small stand-ins. CPU clocks were not controlled.

**What failed along the way**

- My first version looked again only after 1 and 15 seconds. A reload 3 seconds late took 12 seconds to show, worse than today's median.
- It also took 13 to 15 seconds to recover from a lost answer.
- One deliberate fault got past the tests until I made the start-up race test stricter.
- The test folder filled up and made results vary. Tests now clean up and stop if a write fails.
- An early test crashed at 02:20:52 and left one entry for `/tmp/gated` in the crash log, with no core file. You may have seen a crash notification. The tests now prevent this.

## Before installing

1. **Check the release build before deployment.** The original patch failed to compile because Qt 6.12 had multiple applicable overloads for `qBound`. Both time bounds in the current patch have the same explicit integer type as the elapsed time. The new offscreen `corners` test passed with the real Qt libraries. The combined [desktop patch](../checks/desktop.patch) already includes this fix. Choose only one patch. The following commands describe a future corner-only build in a staging copy.

   ```sh
   cd ~/Projects/eyelinux
   git apply summit/system/idleapp/corner-refresh.patch
   summit/eyelinux/bin/build && summit/eyelinux/bin/test
   ```

2. **Check by hand** with the window open: switch theme, including one with an intro video. Choose sharp and rounded corners. Lock, sleep, unlock. Plug in and unplug a display.
3. **Confirm the silence.** With the window in the background for a minute, it should start no `hyprctl`, including when you copy text.
4. **Undo:** `git apply -R` with the same patch. After deployment, use the launcher's [restore](https://github.com/nickyrice04/eyelinux/blob/main/apps/eyelinux/README.md#owner-local-installation).

## Worth a look next

The Theme code comes from Omarchy's app template, where the same poll runs **every second**. Other apps made from that template may ask 15 times as often. I did not check which ones do.

Reading source, small edits and public downloads ran outside the CPU 3 wrapper. All tests and measurements ran inside it. The Hyprland source is this project's copy.
