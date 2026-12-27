# Updating Omarchy, keeping what the owner likes

**Switched December 25, 2026, 01:16, with the owner's yes** (`switch.sh go`, 2 s), after a one-time start on the real Mac without findings ([notes](trial/results/2026-12-25-first-start.md)). The owner restarted several times since; the log says "the updated system is fine". The old one is complete in `@before-20261225-011644`; `eyelinux-update back` returns to it. Later updates: [safe/README.md](safe/README.md).

Owner's rules (December 24): not everything; the bar and the full-screen protection stay; Chromium, not Chrome.

## Result of the rehearsal

Omarchy 4.0 to 4.6, 432 packages, updated in 60 s. The copy starts as a complete system in a container, with the owner's settings, and the bar is on screen after 1.6 s.

| Kept as today | How |
|---|---|
| Bar | same place and look, own widgets work (load, lid, camera strip) |
| Full screen below the camera strip | same numbers in nine situations and in the long key test. One gain: hidden tabs of a group stay below the camera too |
| Chromium | default browser, 159 |
| No dock | the new version shows one on every workspace; off by one setting (`dock.visibility`) |
| 14 shortcuts that would change meaning, 3 that would do two things | `keep/eyelinux_same.lua`, `keep/apply.py` |
| Files app, picture, video and PDF apps | 110 sample files open in the same apps |
| Colours | new default converts twice on kernel 58 and dulls everything, old setting pinned |
| 280 of Omarchy's 296 upgrade steps | held back; 16 needed ones taken (`keep/take.txt`) |

| Broke, repaired in the copy | Repair |
|---|---|
| Crash protection did not load (desktop service has a new name) | drop-ins follow the new name |
| **Dimming on battery and the keyboard light never started** (they waited for a step of the old sign-in) | one more line in both services, no effect today |
| Sign-in (the update removes files SDDM needs) | new sign-in greetd, automatic as today |
| Blender crashed at start | uses Vulkan, faster than before |
| Video export tool missed a library | library kept beside the new one |

Come along: three-finger swipe between workspaces, shorter animations, a hidden Chromium so windows open at once (315 MiB, no measurable processor time at rest), 19 small packages, no new background service except speaker and microphone protection.

Known and small: a picker replaced by another picker leaves a helper that uses 1.7% of a core until sign-out (iLinux had fixed this in the old menu; the clean fix belongs in Omarchy).

Not testable in a container: the real screen, trackpad, sound and speaker protection, Wi-Fi, Bluetooth, camera. The one-time start covered screen, sound protection, Wi-Fi and Bluetooth.

## The one-time start (`trial/`), done

Used once on December 25, 00:30 to 00:35, and removed from both systems by `switch.sh`. How it worked is in `trial/`.

## After the first real start (done December 26)

Everything as before, `../check-all.sh` all green, no refused drawings. Two things the comparison had missed, both reported by the owner:

| Wrong | Cause | Repair |
|---|---|---|
| DSH Local refused to start ("Vulkan driver version") | Its check pinned the exact files of the old system, and the private driver missed `libdisplay-info.so.3` | `driver/repair.py apply`: checks the private driver, this Mac, the kernel and that every library loads. `undo` returns the old files |
| The background video button did nothing | The new Omarchy locks and moves the background link itself | New `eyelinux-jade` ([jade/README.md](https://github.com/nickyrice04/eyelinux/blob/main/apps/jade/README.md)) |

Also repaired: `neural/copy-text` (one word changed in Omarchy's script; its shortcut now replaces Omarchy's new Activity shortcut on purpose), `opencode` (its launcher called itself forever because the new `mise` looks in another folder; same version installed again), the launcher hash in `summit/desktop/test/blender_private.sh`.

Open, for Codex: `eyelinux-qwen4-fast` and `eyelinux-qwen4-read` refuse ("runtime changed"); they were built against exact old system files (`summit/gguf/build.py`).

## Later, each with its own yes

1. **Newer kernel**, for real sleep, through `summit/kernel/ktrial.py`. Never upstream's `update-aura`.
2. **Old copies** (`@before-...`, `@home-before-...`, `@home-next`) after some weeks. Touch ID's files moved out of the old system on December 26; what is left there in `var/lib/aurora-sep-retired` is outdated and must never be put back.

Do not run `omarchy refresh pacman` or change the channel: that drops the `[aurora]` source.

## Files

`rehearse.sh` builds the copy, `keep/` is the keep-list, `boot-test.sh` starts it in a container (`VIA=1` with the switch), `switch.sh` made it permanent, `safe/` guards later updates, `look.sh`, `keys.sh` compare picture and shortcuts, `work/` holds packages and logs.
