# Verifying shutdown of the graphics diagnostic

**The project diagnostic now incorporates this review.** Both signal cases could pass without testing the intended workload in the [archived version](../before/contain_check.py.txt). The [current diagnostic](../contain_check.py) includes further [safeguards](../AUDIT.md#checks-before-the-next-supervised-session). Only fakes have run.

## Findings

1. **Stale evidence, false pass (serious).** `started()` takes the first `.entry/*.json` that is not the current
   companion's. The work folder is shared by all scenarios, and `refusal` and every companion leave their entry
   files there. So by `sigterm` a stale file is found at once. The new entry process is signalled before Python has
   started, never creates a scope, and the old scope from the stale file is "gone". `sigkill` fails the same way,
   also after `sigterm` alone. A missing parent-death signal would go unnoticed.
2. **The entry was not checked, even in a run of one scenario.** Its state, unit and owner were ignored, so a
   `refused` runner could count as a pass. The scope was never seen active before the signal, and the exit status of
   the entry process was never looked at.
3. **Launch failure.** If the entry process had already ended, the check signalled a pid it had already reaped. That
   aborts the run, and in theory could hit an unrelated process with that pid.
4. **Timing.** A scope ended by its own `RuntimeMaxSec` looked the same as one ended by the signal. The companion had
   only 15 s, which a slow start could use up and cause a false alarm.
5. **Leftovers.** When a scenario failed, its own scope was left running until its time limit.
6. **Test gap.** X4 in `test_contain.py` runs seven scenarios and leaves out both signal ones.

## What changed

- The check picks the stamp, so it knows the exact unit name and reads only that child's entry file.
- It sends the signal only after a verified handshake, with the scope active and the child still alive.
- A pass now also needs the child to have ended by that signal, and the scope to be gone before its own time limit.
- The integrated diagnostic only signals its own child processes directly. If startup fails it never issues a cleanup signal to a scope based on the name. The companion may sleep up to 40 seconds.

## Checks

```sh
nice -n 19 prlimit --as=134217728 --cpu=10 --core=0 --fsize=1048576 -- python3 -IB test_isolation.py
```

Run from this folder. Seven tests use the actual `run_one()` and `judge()` in memory. Add `--proposal` to compare the archived version to the first patch. Leave the flag off to test the integrated code.

- **Before:** the sequence passes with both signals sent to a process that has no scope. Six of the seven injected
  faults go unreported.
- **After:** the healthy sequence passes, also with a 9 s start. Every fault is reported and nothing is left running.

## Limits of the result

- Expected launch or resource failures now retain earlier rows. A forced interruption can still prevent publication.
- A selected subset can report `ok`. Require `full_pass` and all eleven results for the complete diagnostic.
- `sigterm` proves the outcome, not the mechanism: the parent-death signal would also end the runner if the SIGTERM
  handler were broken.
- The payload has no child processes. That a runner's sandboxes end with it (`bwrap --die-with-parent`) is not tested.
- The integrated suite passed 182 simulated checks. No real systemd or graphics test ran.

Reviewed against `contain_check.py` SHA-256 `ab9f42aa…71d976` and `../tools/b79limits.py`, which is the module it
imports (it differs from `limits/b79limits.py`). Model claude-opus-5-6, effort xhigh as configured.
