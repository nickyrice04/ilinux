# Playback controls after the December 21 incident

The build 58 playback experiment ran out of memory. Its exact final files were lost at restart. See [the event timeline](../../resilience/README.md) and [frame-rate analysis](../../resilience/timing/README.md).

The revised harness is in the project only. Neither the new scope configuration nor a real player has run under these controls. Keep `INCIDENT_HOLD` on. The installed player and normal speaker policy are separate.

## What is bounded

* [The outer wrapper](live/cage.py) runs the lab in a transient foreground [systemd scope](https://man7.org/linux/man-pages/man1/systemd-run.1.html) with a 1 GiB memory limit, 768 MiB high watermark, no swap, 96 tasks, 120 s runtime, a 2 s stop allowance and group OOM handling. It checks the [cgroup counters](https://docs.kernel.org/admin-guide/cgroup-v2.html) for memory and process limit hits after the jobs too. Hitting the high watermark alone can slow a run. It never grants extra time.
* Private mounts limit the work area to 384 MiB and shared memory to 8 MiB. Outer software controls use a private PID namespace. Future device checks still need process visibility for busy checks. There are no writable host directories passed to the lab. The media step itself has its own sandbox with no network, no real home and only the requested device nodes. The software reference requests none.
* A process can write at most 64 MiB per file. The two raw captures each need exactly 44,236,800 bytes. The test runner allows only one extra byte of headroom so an overrun also fails the exact length check. The output has no intermediate container or frame-rate conversion step. [The reader](live/bounded.py) bounds input and compares frames incrementally.
* [Job guards](live/guard.py) check AC, the thermal controller and a direct reading, including after a child exits between samples. A fresh session requires at least 8 GiB available, a valid sensor below 60 °C and the shared lease. Jobs stop at 70 °C. No individual media job has more than 20 seconds. An uninterruptible kernel wait can still delay cleanup.
* The parent drains both output pipes concurrently. It accepts a single JSON report of at most 256 KiB on standard output from its own scope. It counts and discards up to 64 KiB of diagnostics on standard error, so a diagnostic never becomes a result or a log entry. Both pipes must close and the child must exit in time. Excess output, a signal, a held pipe, malformed data or mismatched fields invalidate the result.
* Only the caller writes evidence, after the scope has finished. Publication requires explicit `--record`, a checked 79 success and a saved report. It rechecks the release, lease, speaker protection and conflicting records. A failed publication returns code 2. Multiple files are published separately, so a storage failure may leave individual records for review. Reports are local consistency checks and do not authenticate a hostile worker.

## Confirming shutdown

The [independent review](offline-review/README.md) reproduced a false completion with fake processes. A launcher could exit after a deadline while its payload remained stuck in a driver. Pipe closure and the exit code alone did not establish shutdown.

* Inside a job the guard compares the original visible process set, task count and scope identity with the ones after the job, even on a timeout. This catches a second session with a reaped launcher. A mismatch stops the suite. No process numbers go into evidence.
* The caller serializes preflight and launch with a nonblocking lock on the lab directory. Each foreground scope now runs in a dedicated [user slice](https://www.freedesktop.org/software/systemd/man/latest/systemd-run.html) named `eyelinuxmedia.slice`. The worker has to see the exact path under the [user manager](https://www.freedesktop.org/software/systemd/man/latest/user@.service.html). A different layout is a refusal.
* The caller checks the slice before launch and again on every exit path. The kernel's [cgroup.events](https://docs.kernel.org/admin-guide/cgroup-v2.html#un-populated-notification) reports whether the group or any descendant has a live process. The caller needs `populated 0` or an absent slice under the verified manager. It refuses missing or malformed counters on an existing slice. Cleanup gets up to two seconds of polling, without extending the result deadline.
* If shutdown is uncertain, the caller saves no normal evidence and publishes no feature. Later attempts remain blocked while the slice has live tasks. This cannot interrupt a blocked kernel call. Stop and inspect the reported unit from the supervised session. Never retry against an occupied device.

## Verified offline

Run each command from the media bridge folder. No helper in this block starts a scope or player.

```sh
for file in test_bounds.py test_thermal.py test_records.py test_cage.py test_measurements.py
do
  nice -n 19 prlimit --as=134217728 --cpu=10 --core=0 --fsize=1048576 -- python3 -IB "tests/$file" || break
done
nice -n 19 prlimit --as=134217728 --cpu=10 --core=0 --fsize=1048576 -- python3 -IB offline-review/test_leftover.py
```

The five main sets passed 16, 8, 5, 30 and 17 tests respectively. Five [shutdown cases](offline-review/test_leftover.py) bring the total to 81. They cover size mismatches, sensor and file changes, malformed scope readings, pressure followed by recovery, a crash after a valid reply, deadlines, missing tests, incomplete evidence and publication ordering. Tests exercise independent byte limits, a report written to the wrong pipe and a diagnostic pipe held open after a valid reply. [The parent tests](tests/test_cage.py) use tiny ordinary files, anonymous in-process pipes, fake timers and 128-byte stand-ins. Their audit hook disallows live commands, signals, sockets and device reads. A disposable directory tests lock contention and release.

The real user manager path, process counts inside the PID namespace, timing of cgroup removal and behavior of a blocked driver remain unverified. The supervised deadline control now runs two sleepers inside the same separate-session sandbox as a job. It requires a startup marker, a deadline and a return to the original process and task counts.

The [measurement tests](tests/test_measurements.py) include six existing cases. The old comparison accepted four altered examples with unchanged success flags. These had a wrong codec, an implausible size ratio, SSIM of 0.03 or a first mismatch outside the 12 frames. The reader now repeats the producer's decisions using the saved measurements before comparison or publication. Timing covers all sequential jobs. The playback summary records whether the decoder and fallback appeared, without copying the player log. The original build 58 reference agrees on the decisions but lacks resource data and remains historical.

A complete comparison returns 1 for a regression. Contradictory evidence returns 2. Two consistent failures do not qualify either build. These checks establish internal consistency only. They cannot reconstruct discarded video pixels or authenticate records someone rewrote coherently.

## Future attended software work

These are independent stages for a quiet, supervised window on build 58 only. Run one at a time and stop on any error. These checks are outside the timed kernel visit. They do not authorize a hardware test.

1. Start with `python3 -IB live/cage.py check`. This creates a real scope with a 128 MiB limit and checks file and volume refusal in a 1 MiB private mount. The earlier proof used a different wrapper. Confirm the group, process and mount cleanup after exit.
2. Use `python3 -IB tests/test_offline.py --software-play` for one 12-frame, 1280 × 720 reference. This invokes software FFmpeg and mpv with a fresh 24 fps pattern. Require the two raw files to match, the quality check to pass and both Apple acceleration claims to fail. A missing prerequisite, skipped case or early exit is an incomplete trial.
3. Use `python3 -IB tests/test_offline.py --contained` for the six isolation, forced timeout, playback, ProRes and H.264 software checks. Verify cleanup and resource use. The summary must say six checks with no hardware credit. In particular the forced timeout must terminate its process group. If the scope or scratch survives, leave everything blocked and investigate.

Do not change the installed player, boot configuration or speaker services for this procedure.
