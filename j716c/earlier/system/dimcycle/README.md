# Battery dimmer: the problem is in Hyprland's idle timer

**Follow-up, 05:20 EST.** The compiled protocol replay confirmed the ordinary deadlines. Start with the narrower inactive-only guard to preserve rechecks during a manual idle request under inhibition. The installed compositor is unchanged.

**Leave the dimmer alone. Fix one function in Hyprland instead.** Hyprland restarts its idle timers whenever a window opens, closes, takes focus or changes fullscreen, even with nobody at the Mac. That brightens a dimmed panel and postpones the lock and screen-off by up to five minutes each time.

The [candidate patch](hyprland-idle-guard.patch) adds a two-line check. It passed every offline test. It has not been compiled or installed, and I don't know how often this happens on your desktop.

| Half an hour on battery, untouched | Installed | Dimmer-only fix | Hyprland patch |
|---|---:|---:|---:|
| **Nothing happens:** panel off for | 1,495 s | 1,495 s | 1,495 s |
| **One window event at 150 s:** panel off for | 1,345 s | 1,345 s | 1,495 s |
| Brightens with nobody there | once | never | never |
| **A window event every 4 minutes:** panel off for | 0 s | 0 s | 1,495 s |
| Brightens with nobody there | 7 times | never | never |
| **A window event every minute:** panel off for | 0 s | 0 s | 1,495 s |
| First dim | never | never | 90 s |

These come from a [replay](replay.py) of the real source, not from the running Mac. It uses the saved settings: dim at 90 s, lock at 300 s, panel off 5 s later.

**Estimated saving:** about 1.0–1.4 Wh per half hour in the four-minute case, and about 0.1 Wh for a single event. The range depends on how much power halving the brightness saves, which has not been measured. This uses two [earlier readings on this Mac](../../overnight/RESULTS.md), 7.76 W on a quiet desktop and 4.43 W locked with the panel off. Both were taken on AC in separate runs. With Stay Awake on, the dimmer and lock don't act, so there is nothing to save.

## Cause

- Hyprland rechecks "is any app asking to stay awake?" after focus, window and fullscreen changes.
- `setInhibit()` then restarts every timer, even when the answer is still "no". The patch returns early when the answer hasn't changed.
- [wlroots](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/master/types/wlr_idle_notify_v1.c) and [Smithay](https://github.com/Smithay/smithay/blob/master/src/wayland/idle_notify/mod.rs) already have this check. Hyprland [0.56.2](https://github.com/hyprwm/Hyprland/blob/v0.56.2/src/protocols/IdleNotify.cpp) and its main branch on December 22 do not.
- Others have hit it. Omarchy's [older idle config](https://github.com/omacom/omarchy/blob/dev/config/hypr/hypridle.conf) says "screensaver resets idle timer", and a [Hyprland user](https://forum.hypr.land/t/screensaver-works-only-when-other-windows-exist/1327) suspected the same.

## The questions you asked

| Concern | Finding | Decision |
|---|---|---|
| False dim | Someone reading without touching anything is dimmed at 90 s, as designed. A reader who nudges the Mac each time is dimmed 19 times in half an hour. Apple's back-off rule (below) would make it 10. | Your choice, since it changes when dimming happens. Modeled only. |
| Stuck dim after a display change | Not found. The dimmer compares the requested level, which the build 58 driver keeps while the panel is off. Failed restores retry every second. | Leave alone |
| Video plus charger change | Correct. Video start restores brightness at once, and dimming waits 90 s after it ends. | Leave alone |
| Charger pulled while already idle | The panel stays bright until it turns off. That costs at most about 0.1 Wh each time. | Not worth more code |
| One-second check while dimmed | It continues after the panel turns off. It should cost under 0.1% of one core, because it does less than one tick of the [CPU requester](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/idle/README.md), which averages 0.75 ms. | Leave alone. Kernel events could replace it, but would add more code than they save. |
| Abrupt brightness steps | The build 58 driver has a 250 ms fade for new levels. | Nothing to do |

## Compared with macOS

This uses Apple's [published IODisplayWrangler source](https://github.com/apple-oss-distributions/IOGraphics/blob/main/IOGraphicsFamily/IODisplayWrangler.cpp). I can't confirm that macOS on this Mac still uses it, and there is no matching Mac measurement.

- **Agree:** both dim first, then turn the panel off.
- **Differ, fixed by the patch:** Apple's comments describe activity as keyboard, mouse or button use. Windows are not mentioned.
- **Differ, not built:** if you touch the Mac within 20 s of a dim, Apple doubles the next wait, up to 10 minutes.

## What I tried

1. **Dimmer-only fix.** The dimmer can tell real input from window events by watching two more idle signals. It stops the brightening but can't help the lock or screen-off, so I rejected it.
2. **Hyprland patch.** It fixes all three.

## Tests

All [11 tests](tests.txt) passed in about a second.

- In 250 random half-hour runs with input, video, charger and Stay Awake changes, adding window events changed nothing with the patch. The installed code gave a different result in 210 of them.
- The panel was never dim while an app was asking to stay awake.
- Five deliberately wrong versions of the patch were all caught.
- The patch applies exactly to the published 0.56.2 file and to main.

```sh
taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IBS summit/system/dimcycle/test_replay.py
```

The replay translates the dimmer's rules and Hyprland's timer functions from source on each run. The dimmer's main loop, the lock timer and the clock are hand-written. [All results](results.json).

## Before installing

1. **Confirm it on this desktop.** This opens a small window after 8 seconds and changes no brightness. Run it, then don't touch anything:

   ```sh
   (sleep 8; foot -e sleep 2) & timeout 20 dim/eyelinux-dim --dry-run --timeout 2
   ```

   `Resumed` when the window appears confirms the problem. With the patch there should be no `Resumed`.
2. **See how often it happens.** [The event count in idlescan](../idlescan/README.md#before-installing) shows `openwindow`, `closewindow` and `activewindow` events. Leave the Mac untouched while it runs.
3. **Build and log in again.** The patch needs a Hyprland rebuild and a new session. Sending it upstream is the durable route.
4. **Check by hand on battery:** dim, lock, screen-off, video, and opening the lid or plugging in a display while dimmed.

**Behavior that would change**

- A display change that moves window focus can brighten the panel today. With the patch it stays dim until you touch something.
- Omarchy setups that still use the older idle config lock at 152 s to allow for the reset. With the patch they would lock about 150 s early. The [Omarchy 4.5 shell](https://github.com/omacom/omarchy/blob/backport/v4-5-0-quattro-fixes/shell/plugins/services/idle/Service.qml) keeps its own lock timer, so it is not affected. I did not read the installed shell.
- After Hyprland's `forceidle` command during a video, the next window event no longer cancels the forced idle. A touch does.

**Possible false dims I couldn't check:** the dimmer only sees stay-awake requests made through Wayland. An app that asks only over D-Bus would be dimmed. Play a video in each browser and in Steam for two minutes on battery to check.

**Undo:** reinstall the previous Hyprland package and log in again. No dimmer file, setting or threshold was changed.

The tests, replay and downloads ran inside the CPU 3 wrapper. A few small file, date and hash commands did not, and one scenario output sat briefly in `/tmp` before I removed it.
