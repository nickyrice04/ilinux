# Idle power

**Installed December 23, 21:07: the keyboard light goes off after 60 s without input (30 s until December 26, 2026) and returns at the first key or touch.** It cost 0.62 W at its usual level (105 of 255) and 1.5 W at full, against about 7 W for the whole idle Mac (`kbdwatts.py`, quietest 4 of 9 rounds each). Undo: `./undo.sh kbdlight`.

Leave the background services alone. The other large saving is the screen, and that is your choice. The rest of this page is from the morning and unmeasured.

| # | Change | What you notice | Watts | Next step |
|---|---|---|---|---|
| 1 | Stay Awake off: `omarchy toggle idle` | Screen dims, locks and goes dark when you walk away | About 3.3 W once dark: 4.43 W locked, 7.76 W lit (earlier runs) | You decide. On since Dec 21; notes say you left it on deliberately |
| 2 | Lower screen brightness | A dimmer screen | About 13 mW per level; backlight reads 2.8 W at 210 of 600 | You decide |
| 3 | `wifi-ps`: Wi-Fi power save on battery | Pings of 57 to 72 ms when traffic is sparse | 0.14 to 0.26 W reported upstream, not measured here | You test it. Root |
| 4 | `kbdlight`: keyboard light off after 60 s without input | Keys go dark, then light at the first touch | **0.62 W** | **Installed** |
| 5 | `cpuidle`: idle governor `ladder` | Nothing | Not measured; I expect under 0.05 W | A/B test first, drop if it shows nothing. Root |

At 8 W a full battery (93.6 Wh) lasts about 11.7 hours. Each 0.1 W is worth about 9 minutes.

**Where the CPU time goes** (110 s with coding agents running, median 8.72 W): 181 ms per second in total. Orca and the agents used 135, the two Python services being replaced used 13.5, and superwhisper about 2.5.

**Leave alone**
- Wallpaper, bar, avahi, crash watcher, Bluetooth, sensors: each close to zero. Audio devices close when silent.
- `idle=nop`: the kernel ignores it on this chip, and CPU clusters already power down.
- Runtime power settings for Wi-Fi, Bluetooth and the SD reader: the drivers never let the device sleep, so `auto` does nothing. PCIe link sleep is disabled on purpose because it can crash the machine.

**Test one change** with Stay Awake on, no typing and no agents working. About 15 minutes each, plus waiting for the lab lock:

    python3 -IB ab.py null --wait-quiet            # should find no difference
    python3 -IB ab.py run panel8 --wait-quiet      # should find about 0.1 W
    python3 -IB ab.py run kbdlight --wait-quiet    # then ladder, teo

It alternates the setting in 25 s blocks, restores it even if killed, and says "too noisy" if it could not have seen 0.1 W. Replayed on two saved quiet traces, it found a 0.1 W step every time. The one live run, with nothing changed and agents working, was inconclusive: only two of four comparisons were usable (+0.058 and -0.004 W).

**Install, check, undo:** `./apply.sh NAME`, `./check.sh NAME`, `./undo.sh NAME`. No logout or reboot. These passed on a fake root, except installing and removing `wifi-ps`, which is untested.

**What can go wrong**
- `wifi-ps`: slow replies to incoming connections, or a dropped network. Be at the machine.
- `kbdlight`: if it crashes, the keys can stay dark for about 5 s until it restarts.
- `cpuidle`: slightly slower wakeups are possible; not tested.

**Against macOS on this laptop:** Linux drew less in every saved light-desktop comparison: 7.8 W on an empty workspace and about 8.2 to 8.7 W today, against 8.9 W plugged in and 16.6 W on battery with a busier desktop. The Linux backlight was drawing more (3.2 W against 1.7 W in the battery run). Apps, brightness and power source were never matched, so there is no fair percentage. A settled Linux reading on battery is still missing.
