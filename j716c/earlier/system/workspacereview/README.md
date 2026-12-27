# Fullscreen below the camera: window switching review

**Follow-up, 05:20 EST.** See the combined Lua comparison and four offscreen Qt bar tests for the newer floating and multi-monitor candidates.

**Alt+Tab out of a full-screen window currently loses full screen.** The next window is only maximized, with gaps, a border and the bar showing. Switching back does not restore the first one. Stock Hyprland keeps full screen both ways. The same happens when a new tiled window opens and when you change group tabs.

The candidate fixes this and six smaller faults. It is tested in an offline simulator only. It is not installed, and nothing here has run on the desktop.

| Situation | Installed today | Candidate |
|---|---|---|
| Alt+Tab, a new tiled window, or the next group tab in full screen | next window only maximized | full screen, as in stock |
| Alt+Tab back | first window only maximized | full screen |
| F11 or a video from the browser toolbar view (Super+Ctrl+Shift+F) | drops to a tile | full screen, then back to the toolbar view |
| Toolbar view moved to a workspace where the window was full screen before | toolbar disappears | stays |
| Maximized, then toolbar view on an external display, then back to the laptop | only maximized | toolbar view |
| Bar hidden with Super+Shift+Space | black strip covers the app's top 32 px | app stays below the strip |
| Hyprland config reload in full screen | app resized twice | not resized |
| Pointer on the bar of an external display | also uncovers the laptop's strip (read in source) | only the focused display counts (not run) |

## Evidence

These numbers come from Hyprland's own full-screen controller, compiled unmodified from the source of the installed commit and driven by the real Lua modules. They are not desktop measurements.

| | Stock | Installed | Remember only | Candidate | Inset inside Hyprland |
|---|---:|---:|---:|---:|---:|
| Named checks passed, of 67 | | 49 | 52 | **67** | |
| Random sequences that differ from stock, of 2,000 | | 1,205 | 1,180 | **12** | |
| Messages to the app for F11 | 1 | 2 | 2 | 2 | 1 |
| Messages to both apps for Alt+Tab | 2 | 4 | 4 | 4 | 2 |
| Timer wakeups for either | 0 | 2 | 2 | 2 | 0 |
| Wakeups in an hour of full screen | | 0 | 0 | 0 | |

- Each random sequence has 40 steps after opening two windows: F11, Alt+Tab, opening, closing, moving, group tabs, docking, reloads. I compare what each app was told and where each visible window sits. The camera inset itself does not count as a difference.
- Four deliberate differences are counted separately, in compare.txt. For example, leaving full screen returns a window to maximized if it came from there.
- The baseline also repairs one stock fault that the module already repairs: after the toolbar shortcut, stock ignores later F11 presses.
- No version showed Lua errors, a misplaced strip or wakeups while idle. "Remember only" leaked table entries.
- All ten deliberate faults in the candidate were caught.

**The 12 that remain.** In six, stock itself tells the app the wrong state. In three, the toolbar view is forgotten after F11 and a visit to an external display. In two, a window ends maximized instead of tiled. In one, Super+Alt+F on a window underneath a full-screen one makes it full screen.

## Why it happens

The module turns Hyprland's full-screen mode 2 into mode 1 (maximized) and tells the app it is full screen. When focus moves, Hyprland passes on the mode it knows, which is 1 (FocusState.cpp, with Omarchy's `on_focus_under_fullscreen = 1`). The candidate notices that one of its own windows lost mode 1 to a neighbour and adopts the neighbour. It leaves windows alone that were already maximized.

Hyprland also stores modes per workspace, so a window can pick up an old mode when it returns. The candidate carries its own value across.

## Alternatives

- **Remember only** restores a window on the way back. It leaves the next window maximized, so it is not enough.
- **An inset inside Hyprland** is the better design: one resize, no timer, stock behavior everywhere. It needs a patched compositor. Mode 2 also hides the bar's layer, so hovering for the bar would need more changes. I measured only its geometry and message counts.

## Compared with macOS

- **Agree:** macOS [places full-screen content within the safe area](https://developer.apple.com/documentation/appkit/nsscreen/safeareainsets), below the camera. So do we.
- **Differ:** there the system does it as part of entering full screen. Here a Lua hook corrects the size about 1 ms later, so the app is laid out twice.
- **Differ:** macOS lets you [keep the menu bar visible in full screen](https://support.apple.com/guide/mac-help/use-apps-in-full-screen-mchl9c21d2be/mac). Our bar appears on hover only.

This compares documentation. There is no matching Mac measurement.

## Checked, no fault found

- F11, Super+F, fast repeated presses, floating windows on normal workspaces, moving to an external display and back, lid close and open, closing windows, and undo.
- Scales 1 to 2.4 fit the space the bar reserves. In source, the bar takes that height from the camera size at any scale. A rotated panel is left to Hyprland.
- In source, idle inhibition for full-screen windows still works in mode 1.

## Not fixed

- **Floating workspaces:** opening a window there drops full screen, because Omarchy's `unmaximize_others` sees mode 1 as maximized. It needs one extra condition in Omarchy's `workspace-modes.lua`. I found no saved floating workspace for this user.
- Mode 1 never qualifies for direct scanout or full-screen variable refresh. I did not measure the energy effect.
- A popout opened on another display's bar still uncovers the strip.

**For the [idle watcher](../idlescan):** while docked it compares Hyprland's full monitor list. That includes the active workspace, focus and reserved space, so ordinary workspace switches can start a full display check. Comparing only name, disabled, scale and size should avoid that. Two scripts it calls were not read: `omarchy-hyprland-monitor-internal` and `-internal-mirror`.

## Needs a physical check

1. Alt+Tab, Super+arrow, a new window and group tabs from full screen. Look for a visible jump.
2. F11 and a full-screen video from Chromium's toolbar view.
3. Hide the bar in full screen. The strip should stay and the app should sit below it. Then switch workspaces with the bar hidden: the space returns with the strip, so the app may resize briefly.
4. Hover the bar on an external display while the laptop shows a full-screen app.
5. Close and open the lid in full screen, in both views.

Checks 3 and 4 matter most. The QML half passed `qmllint` with only the warnings the current file also has, but it has never run. The simulator models its effect. The pointer, bar hover and strip pixels were not tested here.

## Try or undo

Use the later revision trial with the owner. Keep the project originals in `summit/cutout` unchanged because the switcher needs them to return. Restore the previous revision before normal removal. [The recovery rehearsal](../dayone/README.md) covers the logged-out case.

## Reproduce

```sh
tests/run    # builds into build/, then rewrites evidence/; a few minutes
```

It runs on CPU 4 at nice 19 with the memory and CPU limits from the task. It opens no display, socket or session. It needs the Hyprland source in `summit/cutout/lab`, `g++`, `hyprutils` and Lua 5.5. Delete `build/` afterwards.

The layout, window opening, moving, closing, group and bar parts of the simulator are my own short versions of the source. Before testing changes, I checked that the installed module gives the sizes the cutout lab recorded: `0,32 1728x1085` in full screen and `12,44 1704x1061` as a tile.

## What failed along the way

- My first candidate mistook Alt+Tab after F11 for another F11 and took full screen back. It also turned an unrelated maximized window full screen. The random test found both.
- I first treated inactive group tabs as hidden windows. In this Hyprland version they are not. I corrected the simulator and the candidate.
- One deliberate fault was missed at first, so I added a check for it.
- I started one helper agent to read Apple's pages, against the task's rules. I stopped it before it returned anything and fetched the pages with `curl`.
- Builds and simulator runs used the CPU 4 wrapper. Small file edits, a few listing commands and the page downloads did not.
