# Desktop idle work: the display watcher

**The best target is `omarchy-hyprland-monitor-watch`, which Omarchy starts at every login.** It wakes for every window event although it needs five event names. With an external display active it also runs a full display check every two seconds. The [candidate](omarchy-hyprland-monitor-watch) removes most of that work and keeps the two-second reaction. It is tested offline and not installed.

| Offline measurement | Installed | Simple alternative | Candidate |
|---|---:|---:|---:|
| **Focused window changes its title** | | relay plus `grep` | |
| CPU time per change | 313–716 µs | 68–152 µs | 12–49 µs |
| Process wakes per change | 4.3–5.0 | 2.7–3.1 | 1.1–2.2 |
| Read calls per change | 228–231 | 2.7–3.0 | 1.1–2.2 |
| Reload event to handler, median of 20 in each run | 5.6, 7.6 ms | 5.1, 5.2 ms | 4.9, 4.7 ms |
| **External display active, nothing happening** | | full check every 30 s | |
| Processes started per second | 29.9 | 1.6 | 3.5 |
| CPU time per second | 38–39 ms | 1.8 ms | 3.7 ms |
| Longest wait to notice a missed lid close, by design | 2 s | 30 s | 2 s |

Ranges cover two runs in opposite order, at 1, 10 and 30 title changes a second. The docked candidate figures come from a two-minute run that includes its once-a-minute full check.

**With one screen and no window events, both versions already sleep completely.** Neither woke in five quiet seconds. The saving depends on how often titles change, or on an external display being in use. I measured neither on the live desktop, and I have no watt figure.

## What was wrong

- **Every event reaches Bash.** Hyprland sends four events when the focused window's title changes (Window.cpp:1452). `socat` relays them through a pipe, and Bash reads a pipe one byte per call.
- **The docked check starts about 60 processes** every two seconds to conclude that nothing changed.

## What the candidate does

1. `socat` connects, then becomes `grep`, which reads the socket directly. Bash wakes only for display and reload events. This also removes one process of about 5 MB.
2. The docked loop still looks every two seconds. It asks for the display list and lid state, reads the related files, and runs the full check only if something differs.
3. Each change gets a second full check in case Hyprland refused the first. A full check also runs once a minute, after a skipped or failed check, and whenever Hyprland gives no answer.

The [patch](monitor-watch.patch) touches one file and adds no service. It uses tools Omarchy already relies on.

## Compared with macOS

- **Agree:** Apple's [timer guidance](https://developer.apple.com/library/archive/documentation/Performance/Conceptual/power_efficiency_guidelines_osx/Timers.html) tells apps to respond to events rather than poll with timers.
- **Differ:** macOS notifies interested programs when the lid state changes (`kIOPMMessageClamshellStateChange` in [XNU's IOPM.h](https://github.com/apple-oss-distributions/xnu/blob/main/iokit/IOKit/pwr_mgt/IOPM.h)). Omarchy polls for it.
- **Possible next step:** systemd 262, installed here, also [announces lid changes](https://github.com/systemd/systemd/blob/v262/src/login/logind-dbus.c). Using that could remove most of the remaining docked polling, at the cost of another long-running process. I did not build it.

This compares public documentation and source. There is no matching Mac measurement.

## Tests

All nine checks passed, and all nine deliberate faults were caught.

- The same display, lid, scale and config changes produced the same actions in the same order in both versions.
- 20,000 generated events, including invalid text and titles containing `monitoradded>>`, reached the same handlers.
- `grep` exits when Hyprland closes the socket or the watcher is killed.
- **One intended difference:** if Hyprland keeps refusing a display setting, the installed watcher asks again every two seconds. The candidate asks twice, then once a minute.

**What failed along the way.** My first version tried a refused setting only once, and a test caught it. Two test faults were also fixed: one check was too weak and one started too early.

```sh
tests/run-tests            # behavior, about 2.5 minutes
tests/run-tests mutants    # deliberate faults, about 5 minutes
tests/run-events forward   # or reverse
BOX_SECONDS=500 tests/run-docked forward   # or reverse, or long
```

Each command runs on CPU 3 inside a sandbox with no network, session, `/run` or `/sys`. Bash, `jq`, `grep`, `socat` and the Omarchy scripts are the installed ones. Hyprland, logind and systemd replies are small stand-ins, so the docked figures leave out work inside those programs. CPU clocks were not controlled. Compare the columns, not the exact microseconds.

## Before installing

- **Check that it matters here.** This counts event names for one minute and prints no titles. I tried it only against a fake socket.

  ```sh
  timeout 60 socat -u UNIX-CONNECT:"$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket2.sock" - | cut -d'>' -f1 | sort | uniq -c
  ```

- **Check by hand:** plug in and unplug a display, close and open the lid while docked, reload Hyprland, and turn on a display that was off at login.
- **Package updates.** The installed file belongs to `omarchy-dev`, so an update would overwrite a direct edit. Sending the patch to Omarchy is the durable route. The patch expects the installed file to have SHA-256 `5b7415c8…`.
- **Extra checks while docked and busy.** Switching workspaces changes Hyprland's reply and triggers a full check. If every look differs, the cost is about the same as now (38–41 ms per second).
- **Where it must go.** Omarchy puts its own command folder first, so a copy in `~/.local/bin` would be ignored. A local trial has to change the installed file or the login entry.
- **Not covered offline.** The candidate also watches for the service that keeps a docked Mac awake with its lid closed. The sandbox has no such service folder, so only the once-a-minute repair was tested for that case.
- **Undo:** restore the original file and log in again.

I confirmed the watcher from the installed files and login configuration. I did not inspect running processes. The Hyprland source cited here is this project's copy. Small file edits, hashes and public web downloads ran outside the CPU 3 wrapper. All tests and measurements ran inside it.

## Other idle work

| Installed item | Idle behavior | Decision |
|---|---|---|
| [Camera strip](https://github.com/nickyrice04/eyelinux/blob/main/desktop/cutout/README.md) and `local.jade` | No repeating timers | Leave alone |
| CPU requester and thermal manager | 7.5 and 7.8 ms of CPU per second in [earlier runs](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/idle/README.md) | Larger steady cost, but tied to safety and response. A smaller requester patch is already staged. |
| [Battery dimmer](https://github.com/nickyrice04/eyelinux/blob/main/desktop/dim/dim.c) | None until it dims on battery, then one check a second until input, power or brightness changes, including after the lock | Good next target. The kernel reports both charger and brightness changes as events. |
| [Eyelinux app](https://github.com/nickyrice04/eyelinux/blob/main/apps/eyelinux/src/theme.cpp) | Runs `hyprctl` every 15 s while its window is open | Refresh on focus and config changes instead. Listening to Hyprland's events would wake it for every title. |
| Omarchy battery warning | One check inside the shell every 30 s | Small. The [earlier survey](../../sleep/desktopidle/DESKTOPIDLE.md) missed this timer and the watcher. |

The 112 graphics messages per second in that survey remain unexplained. Nothing here attributes them to the watcher.

[Craft check result](mcp.txt) · Raw measurements
