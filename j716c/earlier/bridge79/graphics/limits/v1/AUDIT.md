# Resource-safety audit of the graphics helper paths (2026-12-21)

This review covers the runner `qual.py` and the lab harness it reuses read-only (`summit/graphics/src/lab/gfx.py`, `apps.py`, `png.py`). It also covers `probe.py`, the launcher proposal `launch/eyelinux-gfx79` and the dev tools `tools/cpufix.py`, `tools/uapi_abi.py` and `launch/test_gfx79.py`.

The review is a proposal only. No published or shared file was edited: `qual.py` ffe2c98e, `probe.py` e3cccc80 and `launch/eyelinux-gfx79` e818ab09 are unchanged. Everything is in `limits/`:

| file | what |
|---|---|
| `b79limits.py` | The limits, standard library only. `install(q)` applies the run-time parts to an imported `qual.py` and the lab harness. The parts that need call-site changes are `bounded_run`, `read_bounded`, `preflight` and `sweep_stale`. |
| `adopt.diff` | The call-site changes: 6 files, 17 hunks, not applied. `mkadopt.py` regenerates the diff and refuses if a base file has changed. The base sha256 values are in the diff header. |
| `test_limits.py` | 43 cases: units, an install check, and end-to-end runs in the lab's real bwrap sandbox without the render node. |
| `test_adopt.py` | 13 cases on the patched copies, loaded with their real paths. |
| `evidence/` | The last runs, as JSON and logs. |

## Machine context

- 125 GiB RAM with no swap. systemd-oomd logs "No swap; memory pressure usage will be degraded".
- `/dev/shm` and `/tmp` are 62 GiB tmpfs each, and `/run/user/1000` is 13 GiB. Every tmpfs page is unswappable RAM.
- The incident: at 14:19:20 the kernel's global OOM killer killed a `python3` holding 55.8 GB of anonymous memory. It was piped into `jq` and ran in an agent provider scope. Every user process had `oom_score_adj` 200, so the choice of victim came down to size.
- No graphics helper was running then: the last graphics run ended at 14:08:44, and my last command before the incident ended at 14:08:28.
- Even so, the same failure shape is possible in these paths: an unbounded capture or file read in a Python parent (F3, F5).

## Findings

The severity reflects what could take the machine down on its own.

| id | sev | where | risk | fix (test) |
|---|---|---|---|---|
| F1 | high | `gfx.py:311-315` `sandbox()` | Four private tmpfs mounts (`/tmp`, `/run`, `/home`, `/var`) have no `--size`, so each may grow to 62 GiB of RAM with no swap. The pages are charged to the runner and freed only when the sandbox ends. Blender temp files, Xwayland sockets and any misbehaving client write there. | `--size` before every `--tmpfs` (bwrap 0.13.1 supports it): `/tmp` 1 GiB, `/run` 256 MiB, `/home` and `/var` 16 MiB each, and 64 MiB for any other mount. The sandbox HOME is a disk bind and is not affected. (U1, U2, E3, E4) |
| F2 | high | `gfx.py:529-531` `_trial()` | Client stdout and stderr go to evidence files with no size limit. A log flood from a validation layer, a driver debug switch or a Box64 log can write at disk speed until the step timeout (up to 150 s), and F3 then reads it all back. | `RLIMIT_FSIZE` 64 MiB per file for the sandboxed tree. The writer gets SIGXFSZ, the step fails (rc 153), and the file stops at the cap. Core files stay off. (U3, E5) |
| F3 | high | `gfx.py:563-564`; `qual.py` `eval_s2`, `eval_s3` | Whole evidence files are read into the runner, and the lab concatenates stderr and stdout into another copy before splitting lines. A multi-GB file becomes several times that in Python memory, the same shape as the incident. | With F2 the lab's read is bounded at 64 MiB per file. The evaluators use `read_bounded` (first 8 MiB and last 8 MiB). A truncated read adds a problem and turns a pass into a regression, never a silent pass. (U8, A5) |
| F4 | medium | `qual.py` `kernel_snapshot`, `new_lines`, `KernelWatch` | Kernel journal handling has four problems. (a) Every call reads the whole boot kernel journal twice as text, and there are two calls per trial (four reads) plus the plan start and S7. (b) `new_lines` rebuilds `set(a)` for every line when the prefixes differ, so it is quadratic: about 7 s at 20,000 lines (estimated from a 2,000-line run) and minutes beyond that. The same fallback misses a repeated identical stop line. (c) `KernelWatch.lines` grows without bound during a plan; a fault flood of 10k lines/s over 276 s makes 2.8 M records. (d) `journalctl -f` has no parent-death signal, and a journal timeout raises an uncaught `TimeoutExpired`. | (a) One streamed call that keeps the newest 200,000 lines, each cut to 64 KiB. (b) Linear multiset `new_lines`, which is exact for windows and counts repeats. (c) A bounded watch: 1000 records plus up to 1000 stop records, with counters. (d) Parent-death signal for `journalctl -f`. S7 becomes `unavailable` when a journal read did not finish. (U9, U10, U11, A6) |
| F5 | medium | `qual.py` `run_s0`, `run_tso`; launcher `run_probe` | `sp.run(stdout=PIPE)` keeps everything until the timeout. On a timeout it kills only the direct child, so descendants live on (U7a). A descendant holding the pipe blocks the caller (U6a). In `run_s0` and `run_tso` the `TimeoutExpired` is uncaught, so a hung probe ends the plan with no verdict (A3a). | `bounded_run`: 4 MiB per stream, its own session, the whole session killed at the end, a 0.5 s grace for a held pipe, and no exceptions. S0 becomes `unavailable` with a note. The launcher reads at most 1 MiB and kills the probe's session at 5 s. (U5-U7, A2-A4, A8, A9) |
| F6 | high | everything under the runner | No memory or task containment: no memory.max, no pids.max, no rlimits, no swap. The global OOM killer chooses by size and every process is at score 200, so the desktop or another agent can die in place of the workload. GPU buffer memory does not show in RSS. | Run-time part (in `install`): `oom_score_adj` 1000 for the sandboxed tree, so it is the first victim (U3c, E8). A guard thread in the lab sampler raises a safety stop for: RSS plus private tmpfs over 16 GiB (`mem-tree`), more than 4096 threads (`tasks`), or system MemAvailable under 12 GiB from any cause, such as a foreign 55 GB process (`mem-low`). Peaks go into `sensors.jsonl`. (U12, E1, E2, E6, E7) **The hard bound is the cgroup (see below).** |
| F7 | low | `cpufix.py:436`, `test_gfx79.py:71`, `uapi_abi.py:97` | Scratch goes to `/dev/shm`. It is KiB-sized and removed in `finally`, but a SIGKILL leaves it in RAM until reboot. | Scratch on disk (`graphics/scratch`). `preflight` refuses when more than 64 MiB of `b79g-*` is in `/dev/shm`. `b79limits.py sweep` is a dry run unless `--apply` is given, and touches only our own, old entries, never following links. (U14, A9, A10) |
| F8 | medium | `qual.py` `cmd_gpu`, `wait_ready` | No free-space or memory check before a plan: `wait_ready` checks only AC, temperature and foreign GPU use. | `preflight` before the lock: at least 8 GiB free on the evidence file system, MemAvailable of at least 12 GiB, and no leftover scratch, else exit 6 `not-ready`. The same check runs inside `wait_ready` before every GPU step. (U14, A7) |
| F9 | low | lab `png.read` (`apps.run`, `pixel_digest`, `ref58`, `cpufix`) | All IDAT data is inflated, and `w*h*ch` is allocated from the header. A broken `proof.png` declaring 60000x60000 would allocate 14.4 GB. | `png_check` before decoding: the file and the decoded image must each be at most 64 MiB, and the inflated data at most what the header declares. (U13) |
| F10 | low | `probe.py` `runtime()` | Every `verdict.json` is read on every call, so the 5 s budget erodes as runs accumulate. | Only the newest 200 are read, and files over 1 MiB are skipped. The output is unchanged on this machine. (A11) |

Already sound, and kept as is:
- bwrap `--die-with-parent --new-session`.
- `start_new_session` with a SIGTERM-then-SIGKILL of the process group in `_trial`.
- `RLIMIT_CORE` 0.
- `nice` on the workloads.
- `file_identity` checks the pinned size before reading.
- `sha()` streams the file.

Not used, with reasons:
- `RLIMIT_AS` and `RLIMIT_DATA`: GPU drivers, llvmpipe and Blender reserve large address ranges, and these limits are untested on the applications.
- `RLIMIT_NPROC`: it counts every process of the uid, including the desktop, and user namespaces complicate it. pids.max is the right tool.

## Cgroup interface for the coordinator's proof

The guard samples at 5 Hz and is a backstop: a fast allocator can outrun it. A hard bound needs a cgroup around the runner, or around each bwrap trial. Suggested values (not tested; no unit was created here):

```
systemd-run --user --scope -p MemoryHigh=20G -p MemoryMax=24G -p MemorySwapMax=0 -p TasksMax=8192 -- \
  nice -n 10 python3 -IB qual.py gpu smoke --until HH:MM
```

How the two layers compose:
- The guard's 16 GiB `mem-tree` fires before MemoryHigh, so a normal overrun ends as a recorded safety stop with its cause.
- MemoryMax makes the kernel kill inside the scope, not across the desktop.
- DRM GEM shmem objects are charged to the allocating task's memcg, so the cgroup also covers GPU allocations that RSS misses.

`safety_kind` reports the guard's stop reasons as `mem-tree`, `tasks` and `mem-low`. `probe.py` counts only `kernel` and `timeout` stops as build failures, so a run that keeps stopping on `mem-tree` never qualifies a build, but it does not fail the build either. Whether a repeated `mem-tree` on 79 should count as a regression is a decision for the coordinator.

## Limit values: what is and is not validated

- Validated on fakes:
  - Each mechanism stops at its limit.
  - Each control shows the unlimited behaviour.
  - Nothing is left behind afterwards.
- Not validated:
  - Whether 1 GiB `/tmp`, 64 MiB per file and 16 GiB tree memory are enough for Godot, Blender and Box64 under GPU drivers. No application or GPU run was allowed.
  - Mesa's single-file shader cache, if enabled, would hit the 64 MiB file cap only after much longer runs than these 10 s steps.
- First check after adoption: run the 58 smoke (the reference) and compare the `limits` peaks in each step's `sensors.jsonl`. If a 58 step stops on `guard:mem-tree`, `guard:tasks` or rc 153, raise that limit rather than accept the stop.

## Reproduce (light, one nice-19 job, no GPU, nothing outside `limits/`)

```
cd summit/bridge79/graphics
nice -n 19 python3 -IB limits/test_limits.py --json limits/evidence/test_limits.json   # 43/43, about 14 s
nice -n 19 python3 -IB limits/test_adopt.py  --json limits/evidence/test_adopt.json    # 13/13, about 11 s
python3 -IB limits/b79limits.py preflight     # exit 0 when ready
python3 -IB limits/b79limits.py sweep         # dry run
patch -p1 --dry-run < limits/adopt.diff       # applies cleanly to the current files
```

What the tests run:
- The end-to-end cases start the lab's bwrap sandbox in soft mode, which has no render node and no shared lock. Sensors and kernel-line reads are stubbed. The fakes are `python3` or `head`. Each sandbox uses at most 512 KiB of private tmpfs.
- `test_adopt` reads the real `pins.json`, probe and evidence, and writes only under `limits/scratch`.
- The `cmd_gpu` case refuses in preflight. Its `lab()` is replaced by a function that raises, so no lock or GPU can be reached.

Last results (`evidence/`):
- `test_limits` 43/43 at 14:46:43.
- `test_adopt` 13/13 at 14:46:08.
- Launcher test suite (patched copy, scratch on disk) on the patched launcher: 18/18.
- Module `b79limits.py` 63c6b9b4f19f, diff cc808265d00a.

One mistake while testing: the leftover-process cleanup matched the fake marker anywhere in a command line, and it killed my own tool shell twice, because that command mentioned the marker. It now matches only arguments that begin with the marker (U15), and no other process was affected.

## Adoption order

1. `patch -p1 < limits/adopt.diff`. This installs the limits in `lab()`, bounds S0 and S6, bounds the evaluator reads, adds the S7 status and the preflight, records the limits in the verdict, moves scratch to disk and bounds the launcher.
2. Run `tools/cpufix.py` (101 fixtures) and `launch/test_gfx79.py` once. Group A of cpufix runs lavapipe workloads, so give it a light-test slot.
3. Run the 58 smoke under the coordinator's cgroup scope, then compare the limit peaks and adjust.
4. Then 79.

Reverting is `patch -R`. `b79limits.uninstall()` restores every run-time hook (I1).
