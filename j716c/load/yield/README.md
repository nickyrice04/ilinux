# Builds give way to the desktop

**Installed December 23, 2026, 20:27.** `./check.sh` checks it, `./undo.sh` removes it, `./apply.sh` installs it again. No root, logout or restart.

A small service sleeps until the kernel reports that programs are waiting for a processor. If a build is running then
(`programs.txt` lists make, ninja, cargo, compilers and so on), it moves the build to the user's background group and gives
it longer turns, so that a waking desktop program can interrupt it at once. The build keeps all 18 cores.
About five seconds after the last compiler stops, whatever is left goes back to where it was.

## What you will notice

Smooth scrolling and quicker pages during a big build. The build takes as long as before. Typing in the slowest cases stays
as it is now, and nothing changes when no build is running.

18-job compile, AC, Balanced, order alternated, December 23, 2026. Raw rows: `../runs/yield*.jsonl`, `../runs/alone.jsonl`.

| | Today | With the service | Idle machine (earlier) |
|---|---:|---:|---:|
| Late frames while scrolling, each run | 3.0, 2.9, 3.1% | 0, 0.1, 0.3% | 0% |
| Key to screen, median and slowest twentieth | 9.0, 15.2 ms | 6.6, 14.9 ms | 3.9, 10.5 ms |
| Start a small program, median and slowest twentieth | 36, 53 ms | 33, 39 ms | 17 ms median |
| Start a shell, median | 74 ms | 75 ms | 24 ms |
| Page load, median of each run | 160, 153 ms | 131, 113 ms | 82 ms |
| Page update, median of each run | 36, 37 ms | 24, 24 ms | 14 ms |
| Files built per second, desktop in use | 15.3, 14.2, 14.4 | 14.7, 14.7, 14.2 | |
| Files built per second, nobody at the desk | 15.0, 14.7 | 15.0, 15.1 | |

**Repeated after the [relaxed clock hint](../../clock/README.md) was installed**, two runs each and one page run each (`../runs/yieldhint*.jsonl`): late frames 3.2% without and 0%
with the service, key to screen 8.1 and 6.1 ms, page load 154 and 126 ms, page update 33 and 25 ms. Build speed over all eight pairs: 15.0 and 14.9 files a second.
All page numbers here come from a browser running at about 60 instead of 120 Hz (the private screen reported no refresh rate), on both sides.
The page run may have shared two cores with a low-priority simulation of another worker, in both halves.

- **Reaction:** 0.1 to 1.4 s after a real build starts (8 builds), up to 4.3 s in the tests with make-believe builds. The move takes about 25 ms.
- **Own cost:** in a quiet minute it woke 3 times and used 14 ms of processor time, including its own start. In 25 minutes of mixed work on this machine, 0.26 s of processor time in all. During a build about 0.2% of one core. 0.3 MB of memory.

## What it leaves alone

Builds with their own memory or processor limit, priority or choice of cores, anything run by systemd as a service, builds with
fewer than four busy threads, and every program that is not on the list. All of these are tested in `test_yieldd.py`.
Containers and other users' programs are also skipped, but that is not tested.

## What can go wrong

- `make run` or `go run` may take the started program along. It goes back about 5 s after compiling ends.
- If the build was the only program in its group, there is nothing to go back to. It finishes in the background group.
- Stopping a terminal's group through systemd no longer reaches a build that was moved. Closing the terminal still ends it (tested).
- If the service is killed, a moved build runs on in the background group. If a move fails, the build runs on as before.
- With the lid closed on battery, a moved build is paused like everything else. This needed a change in [lid rest](../../rest/README.md), which is installed too.
- Not tested: cargo and go (not installed here), battery, Performance, days of use.

All pass: `./test_yieldd.py` (one minute, make-believe builds), `./test_real.py` (two minutes: real ninja, make and makepkg builds, two at once,
a terminal closed during a build, a build paused as by the lid) and `./test_install.sh` (a make-believe home). The first two take the lab lock.
