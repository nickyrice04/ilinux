# One supervised start of kernel 100, ending with the first real sleep

**58 stays installed and stays the default.** Kernel 100 starts once. Every restart after it, wanted or not, is 58 again. **Done on December 27, 2026: it slept 7 of 7 times, 0.28 W with the lid closed.** What came of it: [our own kernel for daily sleep](../sleepkernel/README.md). Lines marked **✎** write to the boot partition: each needs the owner's yes on the day, and the script asks again. Why 100: [DECISION.md](DECISION.md). What is lost during the visit: [PARTS.md](PARTS.md).

**Before the day.** A copy of important files on another disk. Battery at 80% or more. No system update between `stage` and `remove`. For the visit nothing is plugged in: no charger, dock, screen, USB device or memory card.

## Prepare on 58, about 10 minutes (coordinator, in `summit/rollout/next100`)

| Command | Must be true |
|---|---|
| `./trial.sh check` | last line `ready`, no `BAD` |
| `sudo ilinux-touchid evidence before100` | not `STOP`. The Touch ID files themselves are never copied |
| ✎ `./trial.sh clean79` | `clean`: the files of December 21 are gone |
| `./trial.sh look` | no `BLOCK`. Read every `WARN` |
| ✎ `./trial.sh stage` | `staged`, no `BLOCK`. The next start is still 58 |
| ✎ `./trial.sh arm` | `next start: trial via aurora/stage2-eye100.bin`. Changed our mind: `./trial.sh disarm` |

## The visit, about 70 minutes

| Minute | Owner | Coordinator | Must be true, otherwise restart |
|---|---|---|---|
| 0 | Save everything, close all apps, restart. The desktop starts locked: use the **password** | | desktop within 2 minutes |
| 4 | Look: picture, trackpad, keys, **brightness keys** | `./trial.sh in`, `./visit.sh`. Not before 3 min 20 s after the start: until then the first reset timer may still run, and `in` says `CHECK` | `PLANNED`, no `BAD`, last line `end` |
| 6 | | `./trial.sh keep`, which asks for `PLANNED` again by itself, **before minute 15**, or the Mac goes back to 58 by itself. After 3 more minutes `./trial.sh in` again | `systemd now feeds the watchdog`, then `PLANNED` |
| 10 | Song, microphone, finger on the lock screen, camera twice, one web page. Few apps open | | all work. If only the finger fails: note it, go on |
| 15 | Hands off, screen on | after 5 quiet minutes `python3 -IB power/idle.py sample power/100-a.json` (10 minutes) | `flags` is empty |
| 32 | Save everything again | `sudo sleep/live-sleep.sh check` | `ready for: devices` |
| 35 | Watch | the five sleep steps, one at a time | `PASS` after each |
| 65 | Restart: **58 starts**. Log in | `./trial.sh back`, `./visit.sh`, `sudo ilinux-touchid evidence after100` | `back` ends with exit 0, no `BAD`, Touch ID as before |
| later | | ✎ `./trial.sh remove` | `clean` |

## The sleep steps: `sudo sleep/live-sleep.sh …`

| Step | What happens | Owner |
|---|---|---|
| `devices` | Parts sleep for 5 seconds, the Mac stays on | watch |
| `platform` | The same, one level deeper | watch |
| `timed` | **Real sleep.** The clock wakes it after 30 seconds. Wi-Fi and Bluetooth are off during this and the next two steps | then try keys, trackpad, sound, finger |
| `owner` | Real sleep, 2 minutes at most | after 20 seconds press a key. No reaction in 5 seconds: press power **briefly** |
| `lid` | Close the lid within 90 seconds, open it after 10 minutes. **Do not touch the charger while it is closed** | read the power figure. Good is well below today's 1.97 W with the lid closed |
| `long` | The same with a 2-hour alarm, added on the day: the battery counter jumps around a wake, so 10 minutes say nothing about power. `gauge.py` records it before and after | close the lid within 90 seconds, leave it 1 to 2 hours |
| `power` | The same with a 30-minute alarm, reading `charge_counter`. The steps before it read `energy_now`, an estimate that moves with the load: their watt figures are worthless | close the lid within 90 seconds, leave it 15 minutes |

**Stop rule.** `STOP` means no more sleep in this start: after a refused sleep the next one can reset the Mac ([#7528](https://github.com/aurora-silicon/linux/issues/7528)). `LOOK` means an unknown message or an early wake: the coordinator reads it, and only then `accept STEP`. The script never repeats a step and refuses any other order.

## The way back, at every point

| What you see | What to do |
|---|---|
| Dark or stuck while starting | Wait up to 20 minutes, it returns by itself. Or hold power for 10 seconds, then press it: 58 starts |
| Anything odd on the desktop | Restart normally: 58 starts |
| Dark after a sleep step | Press a key, open the lid, press power briefly. **Then wait 3 minutes** for the Mac's own timer. Still dark: hold power for 10 seconds, then press it: 58 starts. Unsaved work is lost |
| `back` does not end with exit 0 | Do not restart, `arm` or `remove` anything. Read what it says. The end of `raw-esp` without an error proves nothing by itself |
| Finger does not work on 58 | Password works. Compare the two evidence records, then set the finger up again. **Never put old Touch ID files back**, also not with a snapshot of `/` or `eyelinux-update back` ([TOUCHID.md](TOUCHID.md)) |

A good visit does not turn on daily sleep. That is a separate decision.
