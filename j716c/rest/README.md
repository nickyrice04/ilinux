# Apps pause while the lid is closed on battery

**Since December 24 the switch is "Keep working when closed", not Stay Awake: see [lid](https://github.com/nickyrice04/eyelinux/blob/main/desktop/lid/README.md). Where this page says Stay Awake, read that.**

**What you will notice.** With Stay Awake off, closing the lid on battery locks the screen as before, and a minute later the
apps stop running. Open the lid and everything continues where it was. The Mac itself stays awake, because real sleep is not
safe on this kernel yet. **While Stay Awake is on, nothing changes.**

It does not pause anything when: the charger or an external screen is connected, sound is playing or recording, or a program
asked the system to stay awake. Services such as audio, speaker protection, Wi-Fi, the bar and the lock are never paused.

| Test | Result |
|---|---|
| Private programs, pretend lid: pause, resume, quick reopen, lost lid event, killed service, charger in and out | 20 of 20 checks |
| Resume call | 12 ms |
| A real window paused for 12 s in a private Hyprland | "not responding" dialog without the fix, none with it |
| The lid handler's own simulated cases | 7 of 7 |

**What it should save:** about 1.4 W. The idle Mac drew 6.95 W without apps and about 8.4 W with Orca and an idle agent open. With
the lid closed it drew 2.0 to 2.2 W on December 16. **Not measured yet:** a real lid close with this installed.

**What can go wrong.** Downloads, builds and agents in a terminal stop while the lid is closed. Turn on Stay Awake first if they
should continue (`omarchy toggle idle`). Servers may drop connections during a long pause, as they do with sleep.
A program started from Hyprland directly instead of the app launcher is not paused.
Builds that [eyelinux-yield](../load/yield/README.md) moved to the background are paused too (since 20:27).

`eyelinux-rest status` shows what would happen now. `journalctl --user -u eyelinux-rest` shows what it did.
Install `./apply.sh`, check `./check.sh`, undo `./undo.sh`. No root.
