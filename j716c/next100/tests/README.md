# What was proven without starting kernel 100

All on December 26, 2026, on this Mac under kernel 58. Results are in `results/`.

| Test | Command | Result |
|---|---|---|
| Signatures and checksums of the packages | `signatures.sh` | 6 of 6 ok: known signing key, same checksum as the release list on GitHub and as pacman's own list |
| Bundle | `../trial.sh check` | 2177 files match, plan `4dababa554f0` |
| Trial tool, unit tests | `run-tool-tests.sh` | 77 run, all ok, 1 skipped (it needs an older bundle that is not in this copy) |
| Whole procedure on a copy of the boot partition's layout | results `dry-real-*.txt` | both plans passed: stage, arm, one start of 100, then 58 again, remove |
| Power cut at any point, small stand-in files | `crash-matrix-synthetic.json` | 367 of 367 cases, no failure |
| The same with the real bundle | `crash-matrix-real.txt` | **partial**: 82 cases of the first staging step, then the time limit. No failure, the next start was always 58 |
| Drivers | `modules.sh` | 2013 drivers, every symbol fits. All 132 loaded today exist in 100. All 77 kinds of device find a driver |
| Kernel 100 with this bundle's start image, virtual machine | `vm/boot.py` | 10 of 10: finds root, loads 132 drivers, a crash restarts it by itself |
| Conditions on the running system | `baseline.py` | all met, start files are those of 58 |
| Boot partition, read only | `results/boot-partition.txt` | the four start files of 58 are the ones the plan expects, the old marker is spent, 1.7 GB free |
| Taking back the files of December 21 | `results/clean79.txt` | all of them unchanged, the old tool's service checks pass on today's system |
| Proof of the return to 58 | `test_back.py` | 3 ok |
| Sleep steps against a pretend Mac | `../sleep/test_sleeptest.py` | 29 ok |
| Power at rest, made-up readings | `../power/test_idle.py` | 12 ok |
| Clock controller | `../clock/test_clockd.py`, `clock_machine.py` | 19 ok, and the pretend machine all good |
| Touch ID, source of 58 against 100 | `touchid-source.sh` | same format, same rules ([TOUCHID.md](../TOUCHID.md)) |
| Settings and device tree | `config-differences.txt`, `device-tree-79-100.txt` | lists to read, no pass or fail |

**Not run yet:** every step of `../trial.sh` after `check` on the real system. Its commands are those of the rehearsals, with a root copy of the tool.

**Not provable here:** graphics chip, screen, sound, radio, Touch ID chip, any real sleep, the timer that resets a hang during sleep, and the start with our b19 and b20 start files. The virtual machine has none of these.

## Changed after the review, December 26

Two readers (Astra and the coordinator) went through the plan. The kernel, the bundle and the trial tool are untouched. Old versions: `../work/before-review/`.

| Weak point | Now |
|---|---|
| `trial.sh check` said `ready` even after `BAD` lines | It stops, also when `visit.sh` does not reach its last line |
| `visit.sh` looked for `DART` in capitals and missed the kernel's `apple-dart ... translation fault` | It finds them. On 58 those of the video decoder are left out, they come from damaged films |
| `keep` worked without a fresh `PLANNED`, and minute 3 was too early for one | `keep` asks again itself. The look is at minute 4 |
| The sleep test assumed that the radios were off and the wake alarm was set | Both are read back before any sleep, also the test mode. An alarm set by somebody else is left alone and stops the step. Radios return to what they were |
| The wake alarm was set before the slow reading of the kernel log, so its 30 seconds could run out before the sleep | It is set last, right before the sleep |
| One part that could not be put back (alarm, test mode, radios) kept the others from their turn | Each gets its turn. Whatever fails is recorded as `STOP`, also when nothing slept |
