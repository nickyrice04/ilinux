# Offline review of the media lab containment

**The lab now checks for surviving tasks.** See [the integration and remaining checks](../CONTROL.md#confirming-shutdown). `INCIDENT_HOLD` stays active. The following findings concern the version before integration. In that version, the caller could report a finished run and save evidence while part of the job was still alive. I found no unbounded memory or shared storage path in the reviewed code.

This was a source review plus four in-memory tests. No scope, sandbox, player, driver or device was started. It ran as claude-opus-5-6 at xhigh, as configured.

## Why the original completion check could miss a survivor

1. A device job hangs in a driver call that ignores signals, and the 20 s deadline passes.
2. `guard.run` signals the process group of its direct child, the bwrap monitor ([guard.py:262-271](../live/guard.py)). The payload is in its own session because of `--new-session` ([guard.py:194](../live/guard.py)), so the signal does not reach it. It depends on `--die-with-parent`, which also cannot end an uninterruptible wait.
3. The monitor exits, so the wait returns. SIGKILL is not sent, nothing looks for survivors, and `Deadline` is raised as for any slow job.
4. `execute` returns an ordinary `aborted` report (run.py:589-612). Python exits, which also releases the shared lease.
5. `cage.collect` checks the pipe, the exit code and available memory ([cage.py:191-208](../live/cage.py)). It never reads the scope's state, and it kills only the direct child, and only if that is still running.
6. `supervise` accepts the reply and saves the evidence (run.py:893-896).

[CONTROL.md](../CONTROL.md) line 14 says evidence is written "after the scope has finished". The code does not establish that. Line 12 does warn that a kernel wait can delay cleanup, but no report would show it.

**Effect.** The survivor stays under the 1 GiB, 384 MiB and 96-task limits, so this is not a repeat of the incident. It can keep its memory, scratch and device open past the reported end. systemd's 120 s limit cannot end an unkillable process either. A later run gets a new scope with its own 1 GiB. For device suites, the `fuser` check in the plan should refuse a node that is still open. The software controls have no such check.

**Reachability.** The hold blocks device suites today (run.py:887 and 935). The trigger is a driver hang, which these suites exist to detect. I found no current job that leaves an ordinary, killable survivor.

**The planned control would miss it.** `test_deadline_kills_group` ([test_offline.py:883-885](../tests/test_offline.py)) only checks that `Deadline` is raised. It does not check that the group is gone, which CONTROL.md step 3 requires.

## Suggested fix

- In the caller, after the child exits or is killed, wait up to `STOP_S` for the scope's `cgroup.events` to show `populated 0` or for the group to disappear. Otherwise refuse, name the unit, save no normal evidence and block the next run. The scope would need to report its cgroup path, because the caller only knows the unit name.
- Make the deadline control check for survivors.

The independent reviewer supplied the reproducer. The coordinator integrated the fix and changed the two regression expectations to require refusal.

## What looks bounded

| Path | Limit |
|---|---|
| Player and FFmpeg raw output | expected size plus one byte, then an exact size check before the next job |
| Job stdout and stderr | files in the private work area. 256 KiB each when stdout is saved (4 MiB for the audio graph), otherwise the job's file limit. At most about 8 KiB of stderr is read back |
| Frame comparison | 64 KiB chunks, no whole-file reads |
| Reply to the caller | 256 KiB, with a deadline |
| `/tmp` and `/dev/shm` | private tmpfs of 384 MiB and 8 MiB, checked before and after each completed job |

## Reproducer

From the media folder:

```sh
nice -n 19 prlimit --as=134217728 --cpu=10 --core=0 --fsize=1048576 -- python3 -IB offline-review/test_leftover.py
```

The coordinator reproduced all four original cases on `guard.py` at 36192839bfc6 and `cage.py` at a53a973c84c3 before editing either file. The revised five checks require the runner to detect a survivor, the caller to reject a populated slice, a clean deadline to remain a normal timeout, a stubborn leader to receive SIGKILL and a held pipe to be refused. All five passed with fakes. No real driver hang was observed.

## Limitations

- Statements about bwrap, systemd and kernel behavior come from general knowledge and were not tested here.
- Buffers allocated by a video driver may not count against the scope's memory limit. Available memory is checked only before and after a job. I did not review the drivers.
- bwrap's own `/dev` tmpfs has no `--size`, and `verify` does not check it. The per-file and scope memory limits should still apply.
- The original launcher inherited the caller’s standard error. The [revised caller](../live/cage.py) counts and discards up to 64 KiB of diagnostics and refuses excess or late output. The [parent tests](../tests/test_cage.py) exercise both pipes without starting a process.
- I read only the relevant parts of `run.py` and of `test_offline.py`. The existing test sets were not rerun.
