# Our own kernel for daily sleep: `7.3.0-1-100-eye1-ARCH`

Started December 27, 2026, after kernel 100 slept 7 of 7 times on this Mac (0.28 W with the lid closed, awake 1.15 W). **Built on December 27, 18:11, put beside 58 at 18:20, first start 18:26, the usual kernel since 20:37 of the same day (owner's decision). If a start of it fails, 58 comes up by itself.** Which one starts: `eyelinux-kernel`, see "The usual kernel".

**What it is:** Aurora's branch `release/7.3.0-neo` at `32856bdbbd5b` (kernel 100 plus what they merged afterwards), with the settings of the signed kernel 100 and these fixes:

| Fix | Why | How it fits |
|---|---|---|
| [#7555](https://github.com/aurora-silicon/linux/pull/7555) | After a crash of the power chip's program the next deep sleep reset an M5 Pro ([#7528](https://github.com/aurora-silicon/linux/issues/7528)). Now it sleeps lightly instead | unchanged |
| [#8120](https://github.com/aurora-silicon/linux/pull/8120) | The Wi-Fi link line after each of our sleeps ([#8050](https://github.com/aurora-silicon/linux/issues/8050), same model) | driver unchanged, its test placed by hand |
| [#8054](https://github.com/aurora-silicon/linux/pull/8054) | Programs with 14 or more drawing contexts lost pictures | driver unchanged but for one line that had moved, its tests placed by hand |
| [#8834](https://github.com/aurora-silicon/linux/pull/8834) | Our own: all camera sizes at once | unchanged |

**Left out:** [#7785](https://github.com/aurora-silicon/linux/pull/7785) (tested upstream: does not cure #7528), [#7467](https://github.com/aurora-silicon/linux/pull/7467) (more than 32 graphics programs; on hold upstream), and the signed 7.4: it never ran here and lacks #8834.
**Still open upstream:** #7528 itself. A sleep refused right after a wake by the radio crashes the power chip's program; with #7555 the Mac then only sleeps lightly until the next start.

**Proof that the source is Aurora's:** Git's tree checksums equal theirs (`8247eafa…` for 100, `ee09a5f3…` for the branch); `build.py` checks both each time.

## Before the first start: what was checked
| Check | Result |
|---|---|
| Build | 6 min 36 s, no errors. 2,012 drivers, the same list as kernel 100. The board file is identical to kernel 100's |
| Aurora's unit tests of the changed parts (`tests/kunit.py`) | see `tests/results/kunit.txt` |
| Drivers (`tests/modules.sh`) | every symbol and every device of this Mac resolves |
| Virtual machine (`tests/vm/boot.py`) | starts, loads 131 drivers, restarts by itself after a crash |
| Trial tool and rehearsal on a copy of the boot partition | pass. After the one start 58 comes back |
| Sleep test on a pretend Mac, daily sleep pieces, lid log | 41, 42 and all pass |

## The first start
| Minute | Do | Must be true |
|---|---|---|
| 0 | Save, restart, **password** at the lock screen. Charger out, nothing plugged in | desktop within 2 minutes |
| after 3 min 20 s | `./trial.sh in`, `./visit.sh` | `PLANNED`, no `BAD` that kernel 100 did not have (video plays on the processor) |
| before 15 | `./trial.sh keep` | `systemd now feeds the watchdog` |
| then | `sudo sleep/live-sleep.sh devices`, `platform`, `timed` | `PASS`, or `LOOK` with a message someone has read, then `accept` |
| | `daily/apply.sh allow`, then `sudo sleep/live-sleep.sh everyday` | sleeps through systemd as a closed lid does, Wi-Fi and Bluetooth come back by themselves |
| | close the lid on battery for 10 minutes | `~/.local/state/eyelinux/lid.log` and `journalctl --user -u eyelinux-rest` say `slept` |

Any `STOP`: `daily/apply.sh deny`, no more sleep in this start. The way back is in [../next100/RUNBOOK.md](../next100/RUNBOOK.md), the same as for kernel 100.

**Done on December 27, 18:26 to 18:34** (`sleep/results/f870d604/`): planned start, kept, visit without `BAD`. `devices`, `platform`, `timed` (30.0 s) and `everyday` (52.9 s, through systemd) accepted; only messages that kernel 100 also gave. The Wi-Fi link error (L1SS -5) that kernel 100 wrote after every sleep is gone (#8120). Touch ID evidence `ineye1` and `eye1slept` PASS. Sleep allowed on eye1. The first sleep by closing the lid is the owner's.

## Daily sleep (`daily/`)
Only on kernels listed in `/etc/eyelinux/sleep-kernels` (`daily/apply.sh allow`), never on 58. **Rules since the evening of December 27 (owner): closing the lid stops the sound and the Mac sleeps, also with the charger or a USB device.**

- **What still keeps it awake:** an external screen, "Keep working when closed", or a program that holds a sleep lock. A lock against idling alone no longer counts.
- **Sound** (`../rest/eyelinux-quiet`): players pause and stay paused, every other app is unplugged from the sound so that the card closes after 5 s. The speaker protection is never touched.
- **USB disks and memory cards** that are mounted would allow only a light sleep, so they are ejected first and mounted again after opening. If one is busy, there is no sleep and the apps pause instead.
- **Bluetooth and Wi-Fi** are off during the sleep, or there is no sleep (`sleep-radios`; #7528, and all tested sleeps were like that).
- **If a sleep ever fails**, no more sleep until the next start; the apps pause instead.
- Watts in the lid log come from the counter that really counts.

**With the charger, December 27, 18:51:** `charger` accepted, 57 s asleep, the battery kept charging. **Closed lid with the charger, the owner, December 27, 19:13 to 20:24:** one unbroken deep sleep of 70 min 56 s, battery 99% to 100%, woken by the lid. Bluetooth back after 5 s, Wi-Fi after 7 s, nothing failed. That is 5 real sleeps and 8 suspends in this start, 0 failures. New, once, at the wake: `drm_aurora: RTKit: Endpoint 0x21 is not running, cannot send message`; the graphics chip's restart finished 4 ms later and nothing was wrong with the picture. **Not tested:** a real USB disk; a long sleep on battery with eye1 (kernel 100 used 0.28 W).
**With the video decoder on** (`video-devices`, then `video`, started by `../video/decoder-sleep.sh`): passed on December 27, 19:06, 31 s asleep, films went on in hardware.
Upstream #8422 (sleep fails for good after the charger is pulled during a dark wake) fits our source and is a candidate for the next build.

## The usual kernel (`default/`)
`eyelinux-kernel` shows what runs and what starts next. `eyelinux-kernel old` chooses 58 from the next start on, `eyelinux-kernel new` this one again.

**How the way back works.** The loader's own default is still 58 and was not touched. eye1 starts through the loader's one-time marker, which the loader uses up before it loads eye1. When a start of eye1 has lasted 200 seconds and has a desktop, `eyelinux-kernel.service` sets the marker for the next start.

| What happens | What starts next |
|---|---|
| A normal day, any number of restarts | eye1 |
| Restart within the first minutes, desktop was up | eye1 |
| eye1 crashes, hangs or is switched off before its desktop has lasted | 58, with a message. The restart after that tries eye1 again |
| eye1 stays dark | the Mac restarts by itself after 15 minutes, into 58 |
| Two bad starts of eye1 in a row | 58 stays until `eyelinux-kernel new` |
| Files of eye1 damaged or its drivers gone | 58, with a message |
| Files of 58 damaged | eye1, with a warning that there is no way back |
| `eyelinux-update back` to a copy from before eye1 | 58 (rule added to `../update/safe`) |

A Mac that hangs **later**, after its desktop has lasted, starts eye1 again. To leave it then: `eyelinux-kernel old`.

**Why not simply change the default:** a default that cannot start would try for ever, and only macOS could repair it.
**What is written:** six bytes of the marker, in place, once per start. In the rehearsal with power cuts this was the only simple way without a harmful state (`../../kernel/research/vfat-rehearsal.md`, SI).
**Checked:** 17 cases on copies of the real boot files (`default/test_choice.py`); the update rule on a pretend drive; on the real partition read back as the loader reads it, also with the reviewed trial tool; the service on the running system. **Not seen yet:** a real restart with it.
**Look or undo:** `default/apply.sh check`, `default/apply.sh undo`. Before `./trial.sh remove` run `undo`. A next build needs its own plan, then `default/apply.sh install` with the new plan's path.

On eye1 the old clock service `eyelinux-cpu` is switched off by the start line. It was replaced before by `eyelinux-clockd`, which runs; the processor has its full range. Tools that still know only 58: `eyelinux-boost`, `eyelinux-auto`, `eyelinux-vulkan` (falls back to the system's driver) and the fan line of `eyelinux-status`.

## Closed on December 27, 2026
Kernel, sleep, lid rules, video on the chip for mpv and the usual kernel are done. Left for later, none of it urgent:
1. Upstream #8422 in the next build, and the two open contributions (omarchy-m5 #48, linux #8834).
2. **On hold (owner):** the project from the stress test: [../load/2026-12-27-compile-and-game.md](../load/2026-12-27-compile-and-game.md).
