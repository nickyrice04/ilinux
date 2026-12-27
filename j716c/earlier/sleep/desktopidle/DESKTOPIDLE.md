# Desktop GPU wakes on the J716c: what Omarchy, Hyprland and the panel add at idle

2026-12-21, build 58 (`7.3.0-1-58-ARCH`), omarchy-dev 4.0.0.r7028 (33783b1),
Hyprland 0.56.2, Quickshell 0.3.2, mesa-aurora 26.3 (GLES compositor).
Task `task_9c7b59f01e8e`.

This report takes the measured desktop GPU wake rate, about 112 firmware
mailbox messages a second, and asks which of Omarchy's animations, the
compositor, the panel cadence and idle widgets cause it. It also asks which
settings could lower it. Only shipped sources and non-private config keys were
read.

## Answer first

1. **The Omarchy desktop at rest is not the source.** No setting in use draws
   on its own at a rate that matters. In detail:
   * The animations only run during transitions (none loop).
   * Variable frame rate is on (Hyprland's default; Omarchy does not change it).
   * The clock ticks once a minute (the format has no seconds).
   * Every shell timer that repeats either runs every 15 minutes to 6 hours or
     runs only while a panel is open, a tooltip shows, or an app launches.
   * The screensaver is off.
   * Cursor blink is off or self-stopping in every terminal.

   The 112/s was measured with this session idle but other desktop clients
   active. That rate is therefore most likely clients that render (agent UIs,
   browsers, terminals streaming output), not idle settings. This is an
   inference, not a per-process measurement (section 3).
2. **One non-default GPU cost is active: the glassy bar.** It turns Hyprland
   blur on for every see-through surface, and terminals are see-through:
   * `bar.background = glassy` enables the `bar-glassy` toggle.
   * That toggle loads `glass.lua`: blur on, 2 passes, `xray = false`, popups
     and special workspace too.

   Blur adds GPU work to each frame that redraws a blurred surface. It does not
   add frames. It costs only while something redraws, and whether it raises
   the mailbox rate is unmeasured. Section 5 has an opt-in, self-reverting A/B
   test.
3. **The real idle lever is already in place: lock, then blank.**
   * The lock comes at 300 s idle.
   * The lock screen blanks the display 5 s later
     (`lock/Service.qml:831–847`).
   * The blank runs `omarchy-brightness-display off`, which is a Hyprland DPMS
     disable (`lock/Service.qml:361–365`, `:802–803`; `bin/omarchy-brightness-display:88`).
   * The display then stops presenting frames, so the compositor and clients
     stop drawing to it.

   Shortening `idle.lock` brings that point earlier. It is a user choice (it
   locks sooner), not a power bug.
4. **Panel cadence only matters while something animates.** With VFR, a static
   screen presents no frames at any refresh rate. A client that animates
   continuously runs at the panel rate. If the panel runs at 120 Hz, a 60 Hz
   mode would halve that work.
   That trade is visible, and it lives in `monitors.lua`, which holds display
   identifiers and was not read. So it is reported as a user option, not a
   file.
5. **Upstream has nothing lighter to adopt.** Omarchy's public `dev` branch
   turns blur and shadow on by default and makes every window 0.97/0.9
   see-through. This build already turned both off and made glass opt-in.
   Hyprland's own default, VFR on, is already in effect. Neither offers
   anything lighter than what is installed.
6. **Built and tested:**
   * `tools/wakeobs.py`, an on-demand, unprivileged, aggregate observer. It
     splits mailbox wakes into GPU, internal display, external display and
     other. Optionally it adds per-role GPU busy time from standard DRM fdinfo.
   * `tools/glass_ab.sh`, the opt-in A/B/A candidate.

   Neither was run live (section 7).

## 1. Method and limits

| Step | Source | Notes |
|---|---|---|
| Hyprland defaults | `/usr/share/omarchy/default/hypr/{looknfeel,windows,helpers,glass,toggles}.lua`, `apps/omarchy-shell.lua` | read-only |
| User overrides | `~/.config/hypr/{looknfeel,hyprland,input,autostart}.lua` (grep for render keys), toggle state dir listing, `bar-glassy.lua` compared byte for byte | `monitors.lua` and display toggles not read (display identifiers) |
| Shell | `/usr/share/omarchy/shell` timers, `Animation.Infinite`, clock, idle, lock; `shell.json` walked by key with values shown only for layout ids, formats, intervals and idle numbers | no location, zone or network values printed |
| User shell plugin | `~/.config/omarchy/plugins/local.jade` timers only | |
| Terminals | cursor keys in ghostty, foot, alacritty, kitty configs | |
| Upstream | Omarchy public `dev` branch `default/hypr/looknfeel.lua`, `windows.lua` (unauthenticated, generic user agent) | `evidence/upstream/` |
| Wake rate | earlier `/proc/interrupts` samples (`../gpuidle/evidence/irq-gfx-samples.txt`) | no new measurement in this task |

The facts behind each row are in `evidence/config-facts.txt`.

I did not use `hyprctl`, the compositor socket, or tracing. I did not read
per-process command lines or titles. I made no reload and no visible change.
No setting was edited and nothing was deployed. The only CPU jobs were two
runs of the synthetic test suite, one after the other at nice 19 after 09:25
(section 7).

## 2. Sources, one by one

| Source | Setting in use | Idle effect | Evidence |
|---|---|---|---|
| Hyprland animations | Omarchy default: on, transition-only leaves; `fadeSwitch` and `workspaces` off; no `borderangle`/loop | none at rest; frames only during open/close/move/fade | `looknfeel.lua` (default; user file has no active keys) |
| Variable frame rate | not set → Hyprland default on | no frames while nothing is damaged | no `vfr`, `vrr`, `render_unfocused` or `no_hardware_cursors` key in the Omarchy defaults or the user files read (`monitors.lua` could set per-monitor VRR; it was not read) |
| Blur | **on globally** via `bar-glassy` → `glass.lua` (size 4, passes 2, `new_optimizations`, `xray = false`, popups, special) | more GPU work per redraw of the bar, of floating see-through windows and of popups. As I understand Hyprland's renderer (not checked in the 0.56 source), the bar layer is blurred live because `xray` is off, and tiled terminals sample the cached background blur. Adds no frames | `toggles/bar-glassy.lua`, `glass.lua`, `windows.lua:22`, `helpers.lua:314–315` |
| Shadows | off (default) | none | `looknfeel.lua` |
| Bar clock | `dddd h:mm AP` | one bar redraw a minute | `clock/BarWidget.qml:124–126` (seconds precision only for a seconds format) |
| Bar and widgets | layout: menu, workspaces, indicators, elsewhen, system-update, tray, keyboard-layout, agents, bluetooth, network, audio, local.jade, monitor, clock, power | periodic only: system update 6 h, agents 15 min (3 min near a limit), keyboard layout 10 s only while unresolved; everything else one-shot, hover- or panel-gated | `Bar.qml`, widget sources; see `config-facts.txt` |
| Shell looping animations | every `Animation.Infinite` is gated on a transient state (loading, launching, charging with the panel open, scrolling media title) | none at rest | grep of `shell/` |
| Shell reduce-motion | follows Hyprland `animations:enabled` | turning animations off also zeroes shell transition durations | `Commons/Style.qml:473–480` |
| User plugin `local.jade` | one-shot timers, file-watch refresh | none at rest | plugin source |
| Screensaver | `idle.screensaver = 0` (default would start at 150 s) | the heaviest idle renderer is off | `shell.json`, `services/idle/Service.qml:17–18` |
| Lock and blank | `idle.lock = 300`; blank 5 s after lock | DPMS off, so presentation stops after about 305 s idle | `lock/Service.qml:361–365, 802–803, 831–847`; `bin/omarchy-brightness-display:88` |
| Terminal cursor | ghostty and foot blink off; alacritty default off; kitty stops after 15 s | none at rest | terminal configs |
| Panel cadence | refresh rate not read (`monitors.lua`) | multiplies any continuous animation; zero for a static screen | VFR row |
| Clients | agent UIs, browsers, Electron apps, terminals with live output | **the measured 112/s** with this session idle | `irq-gfx-samples.txt` 08:24–09:07 |

## 3. Why the 112/s is client work

* While this session ran, the GPU mailbox rate was 161–282/s.
* From 08:24 to 09:07, with this session idle and the screen on, it was
  112.4/s.
* Over the whole boot it averaged 62.6/s, which likely includes locked and
  blanked time.

None of the Omarchy sources in section 2 can produce a steady rate near 100/s
at rest. The largest periodic one is a once-a-minute clock redraw. So the
rate follows what clients draw: other agents' windows that stream text or
show spinners, browsers and Electron apps. Their work reaches the GPU twice,
once as their own rendering and once as Hyprland's composite.

This attribution is an inference from the absence of idle sources, not a
per-process measurement. Tracing was out of scope. The `--clients` mode of
the observer can confirm or refute it by role without naming processes.

## 4. Practical decisions

| Decision | Why |
|---|---|
| Change no Omarchy animation, compositor or widget setting | No idle source found; every candidate trades visible behaviour for an unmeasured gain |
| Keep the screensaver off | It is the one Omarchy feature that would render full-screen at idle |
| Keep lock → blank; shorten `idle.lock` only if the user wants it | The blank is what stops idle presentation; the lock time is a user preference (300 s now) |
| Leave the glassy bar until the A/B says otherwise | It costs work per redraw, not wakes at rest; `glass_ab.sh` measures it on this machine and restores it |
| Do not change panel refresh in a file | Lives with display identifiers; visible; only helps while clients animate |
| Measure idle with clients quiet | A desktop idle baseline taken while agent UIs or browsers animate measures the clients |
| No Omarchy upstream port | Upstream defaults are heavier (blur, shadow, translucent windows), not lighter |

## 5. Candidate: the glassy-bar A/B (opt-in, self-reverting)

`tools/glass_ab.sh` measures three windows in turn:

1. A1: the desktop as it is.
2. B: after `omarchy bar background opaque`, which turns global blur off.
3. A2: after restoring the original background with Omarchy's own command.

It reports the GPU and display mailbox rates of each window. It calls blur a
cost only if B is below both A runs by more than the A1–A2 spread (and at
least 5 %).

* It prints the plan and does nothing without `--yes`.
* It refuses to run as root.
* It refuses if the bar is not glassy.
* It restores the original background on every exit path, including a failed
  measurement and Ctrl-C.
* It makes visible changes: the bar changes during B, and Hyprland reloads its
  config twice.

Run it only yourself, at a quiet moment:

```
python3 -I tools/wakeobs.py --help          # nothing measured
bash tools/glass_ab.sh --seconds 60          # dry run: prints the plan
bash tools/glass_ab.sh --seconds 60 --yes    # about 3 min 10 s; bar changes
```

The undo is built in. By hand it is `omarchy bar background glassy`. If the
A/B shows no cost, keep the glass. If it shows one, `omarchy bar background
opaque` keeps the bar opaque with blur off, and the same command with `glassy`
reverses it.

## 6. The observer, `tools/wakeobs.py`

```
python3 -I tools/wakeobs.py run --seconds 60 [--clients] [--out-dir results]
python3 -I tools/wakeobs.py snap --out a.json        # later: snap --out b.json
python3 -I tools/wakeobs.py diff a.json b.json [--json]
```

**What it reads**
* `/proc/interrupts`: mailbox receive counts, summed by the owner's role.
  * gpu: `apple,agx-*`, two mailboxes here.
  * dcp: the internal display coprocessor.
  * dcpext: four external display coprocessors.
  * other: all remaining mailboxes.
* The static device tree: `mboxes` phandles, honouring `#mbox-cells`. A
  read-only listing at 09:17 showed 21 mailbox consumers here: the GPU (two
  mailboxes), one dcp, four dcpext, and 15 others.
* `/proc/stat` and `/proc/uptime`.
* With `--clients` only: the standard DRM usage keys (`drm-client-id`,
  `drm-engine-*`) in the user's own `/dev/dri` fdinfo. Each client is counted
  once, owned by the lowest pid that holds it, and summed into compositor,
  shell, xwayland and other.

**What it outputs**
* Rates per second, and GPU messages per display message.
* With `--clients`, busy ms per second by role.

**What it never does**
* It never prints process names, pids, command lines, titles, mailbox
  addresses or display names.
* It opens no device.
* It waits once, with no polling loop.

**Reading it**
* GPU with little display traffic means offscreen or compute work.
* GPU tracking display traffic means composited frames.
* A large `other` client share with a small compositor share means clients,
  not Omarchy.

The fdinfo usage keys are present in the build 79 driver source
(`drivers/gpu/drm/asahi/file.rs`, `usage.rs`). I did not check build 58's
driver for them. If they are absent, the clients section is empty and says so.

## 7. Tests and CPU used

`nice -n 19 bash tests/run_all.sh` is one CPU-only job on fixtures. Each
run was single and niced, after 09:25 and before the 09:32 compile; each
took a few seconds.

* **09:25:05** (`results/run-20261221-092505.log`, exit 1): tests 15/15,
  candidate 19/19. Mutants were 14/15: `capacity-as-engine` survived because
  it was equivalent. Capacity values carry no `ns` unit, so the parser
  already drops them. I removed the redundant guard and replaced that mutant
  with `unitless-engine-values`.
* **09:25:38** (`results/run-20261221-092538.log`, exit 0): guard AC and SoC
  die 50 C; tests 15/15; mutants 15/15 caught; candidate checks 19/19.

The suite covers:

* Guard: AC power and SoC temperature.
* 15 observer tests on fixture device trees and `/proc`. They cover:
  * CPU sums and role mapping, including `#mbox-cells` argument skipping and
    unmapped lines;
  * rates, and refusing snapshots from another boot;
  * client de-duplication, the capacity key and new or ended clients;
  * a privacy test (no names, pids, addresses or device paths in any output);
  * that only fixture files are opened (fds are only `readlink`ed);
  * a single sleep, and the bounds on `--seconds`.
* 15 mutants of the observer, all caught in the passing run.
* 19 checks of `glass_ab.sh` with stub `omarchy`, `wakeobs` and `id`
  commands. They cover:
  * a dry run touches nothing;
  * the A/B/A call order, and restoring the original background;
  * both verdicts;
  * restoring after a failed B measurement;
  * refusing when the bar is not glassy, as root, or with a short window.

Neither tool was run against the live desktop. I made no idle measurement in
this task: the slots of other agents are unknown, and the coordinator's
compile starts at 09:32.

## 8. What remains

* **A screen-on desktop idle baseline with clients quiet**, then the A/B.
  These are the coordinator's or the user's call, in a free slot:
  1. `wakeobs.py run --seconds 120 --clients` with agent UIs and browsers idle
     or minimised.
  2. `glass_ab.sh --yes` only if blur matters to the user.
* **Whether build 58's GPU driver exports the fdinfo usage keys.** One
  `wakeobs.py snap --clients` answers it.
* **Panel refresh**, if the user wants to trade smoothness for less work
  during animation. It is set in `monitors.lua`, by the user.

## 9. Also corrected

`../external/EXTERNAL.md` now says the AUSS line was logged by all 34 boots
with retained kernel logs:
* 16 on build 51, from 12-03.
* 18 on build 58, from 12-11.

The old text said 15, all on build 58. The method row now names
`journalctl _TRANSPORT=kernel`, because `journalctl -k` shows only the
current boot.

## 10. Files

| Path | What |
|---|---|
| `DESKTOPIDLE.md` | this report |
| `tools/wakeobs.py` | aggregate observer |
| `tools/glass_ab.sh` | opt-in A/B/A candidate (self-reverting) |
| `tests/test_wakeobs.py`, `tests/mutate.sh` | observer tests and mutants |
| `tests/test_candidate.sh` | candidate tests with stubs |
| `tests/run_all.sh` | one niced job: guard, tests, mutants, candidate tests |
| `evidence/config-facts.txt` | every setting and source line used above |
| `evidence/upstream/` | Omarchy public `dev` looknfeel and the diff against the installed one |
| `results/run-*.log` | test logs |
