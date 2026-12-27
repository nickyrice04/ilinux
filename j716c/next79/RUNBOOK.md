# One supervised start of kernel 79, ending with the first real sleep

**58 stays installed and stays the default.** Kernel 79 starts once. Every restart after it, wanted or not, is 58 again. Nothing below has been run yet. Each block marked *writes to the boot partition* needs your yes on the day.

**What is missing during the 79 start.** Built-in microphone (so no calls). The camera offers one size until it was opened once. Boost and the faster graphics library go back to normal speed. In long Performance runs the kernel's own 100 °C limit can cost 4 to 7% (model, not measured). Everything else should work, and `visit.sh` shows it in a minute. No packages change.

**Before the day.** Charge to 80% or more. Nothing plugged in for the visit: no charger, dock, screen, USB device or SD card.

## Prepare on 58, about 10 minutes (what I run)

| Step | Command (from `summit/rollout/next79`) | Must be true |
|---|---|---|
| What works now | `./visit.sh` | no `BAD` |
| Save the Touch ID files, as evidence only | `sudo systemctl stop fprintd`, then `for n in 1 2; do sudo mkdir -p -m700 /root/before79/$n; sudo sh -c "cp -a /var/lib/aurora-sep-*.bin /var/lib/apple-sep-catacomb-*.bin /root/before79/$n/"; done; sudo diff -r /root/before79/1 /root/before79/2` and `sudo ilinux-touchid evidence before79` | both copies equal, verdict not STOP |
| Take back the files of December 21, *writes to the boot partition* | `B=/var/lib/eyelinux-trial79-recovery; sudo python3 -I -B $B/ktrial.py rollback $B/plan.json --live --confirm adcef525220a` | `clean` |
| Update the trial tool (project folder only) | `ktrial/apply.sh apply`, then its tests | tests pass, two plan numbers printed |
| Stage and arm 79, *writes to the boot partition* | root copy of the tool, `raw-esp`, `status --gates install`, `install`, `status --gates arm`, `arm` with the `guarded-sep` plan of `eye79` ([steps](../earlier/ktrial/README.md)) | every row OK, `next start: trial via aurora/stage2-eye79.bin` |

*Why a new plan:* kernel 79 refuses every deep sleep unless the Touch ID driver runs. The old plan blocks that driver, so with it the sleep test cannot work. The new plan differs only in that point.

*What that risks (reviewed December 24, from source):* the Touch ID driver is much larger in 79 than in 58. The chip's record store is shared with macOS. Both kernels protect the 11 records there that Linux did not make, with the same rule, and the code that writes the store is identical. New in 79: at shutdown it asks the chip to write out what is pending, as macOS does. Worst expected case: the fingerprint has to be set up again, in Linux or in macOS. Passwords are not affected. Not proven on this Mac.

## The visit, about 70 minutes

| Minute | You | What I run | Must be true, otherwise restart |
|---|---|---|---|
| 0 | Save everything, close apps, restart, log in with your **password** | | desktop within 2 minutes |
| 3 | Look: picture, trackpad, keys, brightness keys | `ktrial verify-boot PLAN --save`, `./visit.sh` | `PLANNED`, no `BAD` |
| 6 | | `ktrial keep`. Without it the Mac may go back to 58 by itself at about minute 15 | `systemd now feeds the watchdog` |
| 7 | Play a song quietly, try a finger on the lock screen, open the camera twice, open a web page | | all work |
| 12 | Hands off, screen on, same brightness as at the start | **Power at rest first**: after 5 minutes `python3 -IB ../../clk79/idle.py sample A1.json` (10 minutes, on battery) | conditions `ready` |
| 28 | Save everything again | `sudo sleep/live-sleep.sh check` | `ready for: devices` |
| 30 | Watch | the sleep steps below, one at a time | `PASS` after each |
| 60 | Restart. **58 starts** | `ktrial status` (`consumed`), `./visit.sh`, `./visit.sh compare`, `sudo ilinux-touchid evidence after79` | as before |

## The sleep steps: deep sleep, not light sleep

Deep sleep is the better first goal: on the same chip upstream measured **0.21 W over 8.6 hours**, against about 3.8 W for light sleep, which is more than today's closed lid (1.97 W). It wakes by lid, keyboard, power button and clock. And only deep sleep has a safety net: the kernel's own timer resets the Mac if falling asleep or waking hangs for **120 seconds**. The one-time start alone does not cover that, because its timer stops while asleep.

| Step | `sudo sleep/live-sleep.sh …` | What happens | You |
|---|---|---|---|
| 1 | `devices` | parts are put to sleep for 5 s, the Mac stays on | watch |
| 2 | `platform` | the same, one level deeper | watch |
| 3 | `timed` | **real sleep**, the clock wakes it after 30 s. Wi-Fi and Bluetooth are off for steps 3 to 5 | watch, then try keys, trackpad, sound, finger |
| 4 | `owner` | real sleep, clock wakes it after 2 minutes at the latest | after 20 s press a key. If nothing happens in 5 s, press the power button **briefly** |
| 5 | `lid` | close the lid within 90 s, open it after 10 minutes | then look at the power figure |

**Stop rule.** The script says `PASS`, `LOOK` or `STOP`. After `STOP`, no more sleep in this start: a refused sleep can make the next one reset the Mac ([linux #7528](https://github.com/aurora-silicon/linux/issues/7528), still open). `LOOK` means an unknown warning or an early wake: I read it and only then `accept STEP`. The script never repeats a step and refuses any other order. The radio can wake 79 within seconds. That is a known gap, fixed later upstream, and the reason the radios are off.

## Getting back, at every point

| What you see | What to do |
|---|---|
| Dark screen or a hang while starting | Wait up to 20 minutes, it returns by itself. Or hold the power button for 10 s and press it again: 58 starts |
| Anything odd on the 79 desktop | Restart normally: 58 starts |
| Dark after a sleep step | Press a key, open the lid, press power briefly. Then **wait 3 minutes** for the timer. Still dark: hold power for 10 s, press again: 58 starts. Only unsaved work is lost |
| Touch ID does not work on 58 afterwards | Password works. I compare the evidence, then you set the finger up again. **The saved files are never put back:** the security chip counts forward, so old files can be refused (`HOST-STATE.md`, "Recovery", in the kernel's `tools/aurora-sep`) |
| We want all traces of 79 gone | `ktrial rollback` with the new plan, then `ktrial/apply.sh undo` |

## Then 79-clk1, on its own, about 30 minutes

Same preparation with the plan of `eye79c` (after `rollback` of 79), same minutes 0 to 28, `sample B.json`, restart. Compare: `idle.py compare` wants stock 79 measured again after it (A2). **No sleep on clk1**: nobody upstream tried a deep sleep on this state, and a later build with the same change failed to restore the radio link's power saving after one ([#8050](https://github.com/aurora-silicon/linux/issues/8050)). Watch Wi-Fi and Bluetooth. If they vanish, restart. The drive is on its own controller and not affected.

## After a good visit: sleep in daily use

Prepared in `sleep/daily`, not installed. A closed lid on battery sleeps after the same minute and the same checks as today's pause. "Keep working when closed", the charger, an external screen, sound or a program that asks always win. If sleep goes wrong once, the lid pauses apps as today until the next login. It works only on kernels listed after a passed test, never on 58. **I would not use 79 for that**: it lacks the fix that keeps it asleep when the radio stirs. A later signed 7.3 build has many of the missing fixes, but needs the new graphics driver, which is on hold here.
