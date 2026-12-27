# One runaway program no longer takes the desktop down

**What you will notice.** Nothing on a normal day. When a program runs away, that program disappears, and the desktop, its terminal and everything else carry on without a freeze. The December 21 crash cannot happen the same way again.

| Kind of runaway (two runs each, today / applied / applied / today) | Today | Applied |
|---|---|---|
| December 21 replayed: `/dev/shm` filled, then read into memory | session lost, 2 of 2 | survives, 2 of 2. The culprit gets "No space left" |
| Inside Hyprland's own service (bar, clipboard helper, X11) | session lost, 2 of 2 | survives, 2 of 2 |
| Grows fast, busy programs around it | frozen for 1.2 and 1.8 s | longest hitch 17 and 11 ms |
| Leaks slowly | frozen for 0.4 and 1.8 s | longest hitch 19 and 35 ms |
| Memory billed to no program, like a graphics leak | session lost, 2 of 2 | desktop survives with a 0.5 s freeze, but every other open program was closed, 2 of 2 |

These ran in a 4 GiB emulated machine with this Mac's kernel and systemd, because filling the real memory is not allowed. The desktop in it was a stand-in program that runs under Hyprland's service name and makes the same keyboard-map calls, not Hyprland itself. The real Hyprland was tested only headless, in the runs below. No real login has used the guard yet. Expect the same survivors on the real machine, but not the same times. On the real Mac: with `/dev/shm` full, the installed Hyprland died 6 of 6 times without the guard and lived 8 of 8 with it. The watcher costs 3 ms of CPU a minute and 1.8 MB.

**Installed on December 23, 2026.** The guard and the smaller `/dev/shm` start with the next restart. Under `sudo`, the first install stopped at the guard's own check because `sudo` sets the crash-dump limit to 0; `apply.sh` is fixed. Undo was then run twice on this Mac and restored every file and package.

**Apply** with `sudo ./apply.sh`. It does three things in this order, and `./check.sh` shows what is in force:
1. `stop` (at once): installs `earlyoom` (official package, 69 KB). Below 5% free memory (5.5 GiB) it stops the one largest program. A stopped program no longer takes its terminal or the session with it.
2. `guard` (after the next login): Hyprland keeps keyboard maps in private memory instead of `/dev/shm`.
3. `sizes` (`/tmp` at once, `/dev/shm` at the next boot): limits of 30 GiB and 15 GiB instead of 61 GiB each. Normal use is under 0.1 GiB, and this project's scripts need 4 GiB at most.

**What can go wrong**
- Unsaved work in the stopped program is lost, and nothing appears on screen. `journalctl -u earlyoom` names it.
- A job that needs the last 5.5 GiB is stopped a little earlier than today.
- Filling memory faster than about 6 GB/s can outrun the watcher. The kernel then stops the program with a freeze as long as today's, but the session survived that too (3 of 3).
- If memory runs out through many small programs, an Orca or browser window may go first. A single runaway above about 13 GiB always ranks higher.
- If a Hyprland update makes the guard useless, `check.sh` says so.

**Undo** with `sudo ./undo.sh`. In the test machine, after a reboot, no file or setting differed from before.

**Tried and left out**
- *Swap, zswap, zram:* this Mac used 3 GiB of private memory after two busy days. With the watcher, swap was never touched. Without it, swap stretched a freeze from 0.6 to 9.6 s (one run each, and emulation exaggerates this one). So swappiness and watermarks stay as they are.
- *A memory cap per group of programs:* smooth, but the kernel then often kills an innocent neighbour too: in 17 of 30 runs on this Mac with busy neighbours. In the test machine it was 32 of 32 with a cap and 0 of 32 without.
- *Reserved memory for the desktop, wider systemd-oomd coverage:* no gain measured; without swap, systemd-oomd never acted.
