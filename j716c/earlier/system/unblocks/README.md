# Shared lock messages · 22 December 2026

**Studio, Blender, Eyelinux Export and the control panel need no change. They never use the shared test lock, so a stuck test cannot block them.** The confusing case is in two Terminal commands, `eyelinux-boost` and `eyelinux-auto`. I recommend [`explain.diff`](explain.diff), which only changes what they say when refused.

Nothing is installed. No app was started and no lock was touched.

## What you see when the lock is taken

| Command | Today | With `explain.diff` |
|---|---|---|
| `eyelinux-boost -- make` | `Boost stopped: [Errno 11] Resource temporarily unavailable` | `Boost stopped: another Eyelinux boost, test or local model session holds the shared lock. Nothing was started. Finish or close it, then run this again. If you paused it with Ctrl+Z, run fg in its terminal first.` |
| `eyelinux-auto --session 600` | `Stopped: [Errno 11] Resource temporarily unavailable` | The same explanation after `Stopped:` |
| `eyelinux-boost --check` | `Boost stopped: a boost or benchmark is active, please retry later` | Unchanged |

Today's boost message is misleading as well as vague. It reads as if a boost ended early, but `make` never ran.

These messages come from running the real command text in memory against a pretend lock. I found no saved record of you hitting this, so how often it happens is unknown.

## Can a command explain this reliably?

- **That something holds the lock: yes.** Linux gives [one specific error](https://man7.org/linux/man-pages/man2/flock.2.html) for it. Other failures, such as a permission problem, keep their own message.
- **Who holds it, or for how long: no.** The lock does not record that. Finding out means inspecting processes or having every tool write its name.
- **An old lock file is harmless.** Linux drops the lock when the program holding it exits, even if the file remains. **Do not delete the file.** That could let two tools run at once.
- **A paused command is the real trap.** After Ctrl+Z it still holds the lock, so retrying later never works. From the code, a paused `eyelinux-boost` returns the CPU to normal after about 15 seconds but keeps the lock.

## The two ideas

Both keep the same exclusive lock and still exit with status 1 when refused. Times are simulated, and both commands gave the same results.

| Lock holder | Today | `explain.diff` | [`wait.diff`](wait.diff), up to 3 s |
|---|---|---|---|
| None, or only an old file | Starts | Starts | Starts |
| Finishes in 0.4 s | Refused, unclear | Refused, clear | Starts after 0.4 s |
| Finishes in 2 s | Refused, unclear | Refused, clear | Starts after 2 s |
| Finishes in 6 s, 300 s or 600 s | Refused, unclear | Refused, clear | Refused, clear, after 3 s |
| Paused or left open | Refused, unclear | Refused, clear | Refused, clear, after 3 s |

**Waiting is not worth it.** It only helps if the other command is about to finish, and it adds a silent 3 seconds to every other refusal. Boosts can run for 300 seconds and sessions for 1,798. The 3 seconds was my choice, not a measured value.

## Other tools

| Tool | Finding |
|---|---|
| Studio, Export, Blender, graphics launcher, control panel | No lock code in the installed files |
| Movie player | Has its own lock. It says "Another Apple player is already running" and uses standard playback. |
| Shots and Eyelinux Media | Each locks only its own installed file. The same `Errno 11` text could appear if you start one while it is being removed or switched. I left this alone. |
| `eyelinux-balanced` | Uses the shared lock and already gives the readable message |

That readable message says "retry later", which is wrong for a paused command. I did not change it because other active tools check the exact contents of [`session_lock.py`](https://github.com/nickyrice04/eyelinux/blob/main/ai/reuse/session_lock.py).

## Linux and macOS

They agree. [Apple's manual](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/flock.2.html) describes the same kind of lock and the same refusal, with no way to ask who holds it. The saved Mac reference has nothing on locks or launches, so there is no timing to compare.

## Install and undo

Run the tests first. They expect the unpatched files and will fail once the patch is in.

```sh
cd ~/Projects/eyelinux
patch -p1 < summit/system/unblocks/explain.diff
python3 -IB auto/build.py
install -m 700 adaptive/eyelinux-boost auto/eyelinux-auto ~/.local/bin/
```

To undo, run the same steps with `patch -R -p1`. Update both commands together, because `adaptive/verify.py` checks that the installed and project copies match.

## Still needs a physical check

1. Run `eyelinux-auto --session 60` in one Terminal and `eyelinux-boost -- true` in another. Expect the new message.
2. Pause the first with Ctrl+Z and try again. Then run `fg`, press Ctrl+C, and confirm that the boost starts.

## Tests

All 9 tests pass. They also failed, as they should, on four deliberately broken versions of the edit. Both patches pass a dry run.

```sh
cd ~/Projects/eyelinux/summit/system/unblocks
run() { taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IB "$@"; }
run test_unblocks.py
run compare.py
```

- The commands' own argument handling, lock line and exit text are real. The lock, clock, hardware checks and program starts are [stand-ins](fakes.py).
- I did not run the existing `auto/test.py` against the patched version.
- A few small file commands, such as creating this folder and listing files, ran outside the CPU wrapper.
- Full results are in [`results.json`](results.json).
