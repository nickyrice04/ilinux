# Apps pause while the lid is closed

**Since December 27 this is the second choice.** On our own kernel the Mac really sleeps when you close the lid ([sleepkernel](../sleepkernel/README.md), "Daily sleep").
Apps are paused in its place on kernel 58, or when real sleep is not possible. The switch is "Keep working when closed" (lid).

**What you will notice.** Closing the lid locks the screen, the sound stops at once, and two seconds later the apps stop running, **also with the charger**.
Open the lid and everything continues where it was; music and films stay paused.

It does not pause anything when an external screen is connected, "Keep working when closed" is on, or a program holds a sleep lock.
Services such as audio, speaker protection, Wi-Fi, the bar and the lock are never paused.

| Test | Result |
|---|---|
| Private programs, pretend lid: pause, resume, quick reopen, lost lid event, killed service, charger in and out | 20 of 20 checks |
| Resume call | 12 ms |
| A real window paused for 12 s in a private Hyprland | "not responding" dialog without the fix, none with it |
| The lid handler's own simulated cases | 7 of 7 |

**What it should save:** about 1.4 W. The idle Mac drew 6.95 W without apps and about 8.4 W with Orca and an idle agent open. With
the lid closed it drew 2.0 to 2.2 W on December 16. **Not measured yet:** a real lid close with this installed.

**What can go wrong.** Downloads, builds and agents in a terminal stop while the lid is closed. Turn on "Keep working when closed" first if they
should continue. Servers may drop connections during a long pause, as they do with sleep.
A program started from Hyprland directly instead of the app launcher is not paused.
Builds that [eyelinux-yield](../load/yield/README.md) moved to the background are paused too (since 20:27).

`eyelinux-rest status` shows what would happen now. `journalctl --user -u eyelinux-rest` shows what it did.
Install `./apply.sh`, check `./check.sh`, undo `./undo.sh`. No root.
