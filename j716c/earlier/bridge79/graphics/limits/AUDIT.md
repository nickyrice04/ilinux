# Resource limits for the build 79 graphics checks

The project now includes the limits in [qual.py](../qual.py), [b79limits.py](../tools/b79limits.py) and [b79evidence.py](../tools/b79evidence.py). Hardware trials remain on hold after the [memory incident](../../../resilience/README.md). The limits apply when a trial runs. Nothing has been installed in the desktop or enabled at login.

## Offline verification

From `summit/bridge79/graphics` run the following with or without `--proposal`.

```sh
env MALLOC_ARENA_MAX=1 nice -n 19 prlimit --as=268435456 --cpu=17 --core=0 --fsize=8388608 -- \
  python3 -IB limits/test_contain.py
```

* Integrated runner passed all 182 offline checks. The parent waits for the worker to exit successfully and verifies its unit, plan, receipts and resource counters before publishing success. Early exit, late OOM and incomplete log checks all prevent qualification.
* Original proposal passed 120 offline checks. `limits/before/*.txt`, `limits/b79limits.py` and `limits/graphics79-limits.patch` preserve the original inputs and proposed changes. `python3 -IB limits/mkpatch.py` checks reconstruction against SHA-256 `57dcda45b6d1e4db08ee29adf59a017bedec03a6104576f0efcc1db703b14b8a`. Applying or reversing that archived patch on the integrated code would discard follow-up fixes.
* Both tests simulate systemd and graphics. A real scope enforcement test and new build 58 GPU references are still needed in an attended session. The pre-incident GPU results remain historical evidence.

The runner bounds scratch files, subprocess output, images and journal reads. The launcher also caps probe output at 1 MiB. The scratch area for CPU checks is under `graphics/scratch`. The lab harness receives its limits at runtime. The superseded v1 tests in `v1/` run real subprocesses and are excluded from this procedure.

## Containment design (graphics entry layer)

### Direct entry
`qual.py gpu PLAN --until T` without `B79G_SCOPE` runs the gpu_outer path:

1. It does the existing argument, pins and slot checks first, unchanged, with unchanged output.
2. It computes the caps and the unit `b79g-<build>-<plan>-<stamp>-p<entry pid>.scope`.
3. `before_scope` refuses in these cases:
   - **exit 2:** a unit of that name already exists. That unit is never touched.
   - **exit 6, not-ready:** another b79g scope is active (a run in progress, or survivors of one).
   - **exit 2:** the entry process is itself inside a b79g scope (a nested run).
   - **exit 2:** the entry process's own cgroup allows less than 256 MiB or 16 tasks.
   - **exit 2:** `systemctl list-units` fails.
4. It starts `systemd-run --user --scope --quiet --collect --unit=… --slice=b79g.slice` with these properties:
   - `-p MemoryMax=… -p MemorySwapMax=0 -p TasksMax=… -p RuntimeMaxSec=… -p TimeoutStopSec=2 -p OOMPolicy=kill`
   - then `-- python -IB qual.py gpu <same argv>`
   - systemd-run execs the runner in place, so the runner is the first process of the scope and every descendant stays in it.
   - The scope's environment gets `B79G_SCOPE`, `B79G_STAMP`, `B79G_ENTRY`, `B79G_OUTER_PID`, `B79G_CAPS` and `B79G_PARENT`.
5. It waits, and then acts on how the runner ended (see "How the entry process acts on the end").

### Runner in the scope
`contain_inner` runs before preflight, `lab()`, any device and the shared lease:

1. It validates the stamp, checks that `B79G_OUTER_PID` is its parent, and checks the unit name and entry path.
2. It computes the caps independently, then verifies:
   - **cgroupfs:**
     - the unit is a pure cgroup v2 leaf
     - the runner is alone in the scope
     - the memory and pids controllers are present
     - the effective memory.max, memory.swap.max (0) and pids.max along all ancestors are within the caps
     - memory.oom.group is 1
   - **one `systemctl --user show`:**
     - ActiveState is active
     - RuntimeMaxSec is between the plan bound and the cap
     - TimeoutStopSec ≤ 2 s
     - OOMPolicy is kill
     - CollectMode is inactive-or-failed
     - MemoryMax, MemorySwapMax and TasksMax are within the caps
     - the scope became active at most 30 s ago, so it is not a pre-existing unit
3. It sets PR_SET_PDEATHSIG=SIGKILL, so the runner dies with the entry process, and re-checks its parent.
4. It writes the entry file (`evidence/runs/.entry/<unit>.json`). The entry process removes it after the run.
5. If any check fails, it prints `{"verdict":"refused","exit":2,"error":"containment: …"}` and exits 2. No run directory and no lab harness are created.

### Gates
`lab()` installs these limits:
- a GPU trial (`soft=False`) refuses outside a verified scope
- `SharedLock.acquire` refuses outside a verified scope, with `ContainmentError`, which deliberately is not the RuntimeError of the lock-busy path
- CPU trials still pass

### Run-time limits kept from v1
- **Sandbox:**
  - sized bwrap tmpfs: /tmp 1 GiB, /run 256 MiB, /home and /var 16 MiB, any other 64 MiB
  - RLIMIT_FSIZE 64 MiB (7.4× the largest saved file)
  - core dumps off
  - pdeathsig on children
- **Bounded reads:**
  - captures: 4 MiB per stream
  - evaluator reads: 8 + 8 MiB
  - journal streamed with limits of 16 MiB, 200,000 lines and 64 KiB per line. A cut or unreadable log leaves S7 unverified.
  - KernelWatch: bounded records
  - PNG: size and zlib-bomb check
- **ScopeGuard:**
  - stops a step at 0.9 × MemoryMax of *held* memory (current − reclaimable file cache) or 0.9 × TasksMax, before the kernel would kill the scope
  - also stops it when system MemAvailable falls below 12 GiB
  - writes its peaks into sensors.jsonl
- **Preflight:**
  - ≥ 8 GiB free on the evidence file system
  - ≥ 12 GiB MemAvailable
  - ≤ 64 MiB of our own /dev/shm scratch
- **No OOM score change anywhere.**
  - OOMPolicy=kill sets memory.oom.group, which is local to the scope.

### How the entry process acts on the end
| runner end | entry process | exit |
|---|---|---|
| normal success | verifies scope and counters, records `clean_exit` and publishes the complete result | 0 only after verification |
| stopped before containment with 2/6 (slot, pins) | returns it, prints nothing (the runner printed) | 2 / 6 |
| refused its scope | returns 2 (the runner printed the refusal) | 2 |
| no scope or no runner (systemd-run missing or failing) | prints the refusal | 2 |
| ended by the scope or by the entry process | rebuilds the run from each step's step.json. The first missing step becomes `safety-stop` with safety_kind `memory`, `timeout` or `killed`; later steps are `skipped`. It runs `write_verdict` (receipts, LATEST pointer) and prints the usual summary | 5 |

## paired.py compatibility (56 s local slot, 60 s outer kill for `gpu s2-d14`)

Times below are seconds after paired starts qual.py. The entry process spawns at about 0.3–0.5 s.

| plan | RuntimeMaxSec | scope SIGTERM | SIGKILL (TimeoutStopSec 2) | entry kills its own scope | paired kill |
|---|---|---|---|---|---|
| s2-d14 | min(290, floor(until − spawn)) ≈ 55 | ≤ 56 (= `--until`) | ≤ 58 | ≤ 59 | 60 |
| smoke / full | min(1325 / 2075, slot + 60) | slot + 60 | + 2 | + 3 | n/a |

- **No tail for s2-d14.**
  - The scope ends at `--until`.
  - The runner's own slot logic is unchanged: its Guard stops at `--until` − 2, and steps that cannot finish are skipped.
  - S7's journal read is bounded by the scope's remaining time. It comes from systemd's ActiveEnterTimestampMonotonic plus RuntimeMaxSec.
  - A read cut short makes S7 `unavailable` instead of getting the runner killed.
  - The saved s2-d14 run took 5 s of the 47 s plan bound.
- **SIGTERM to the entry process:**
  - It SIGKILLs its own scope, but only once its own child, the runner, has written the entry file naming that unit and its pid.
  - It kills its own child process.
  - Then it dies by SIGTERM with the default action, as before.
  - It never queries, signals or resets any other unit.
- **SIGKILL to the entry process (hard deadline):**
  - The runner dies by PR_SET_PDEATHSIG. Its bwrap sandboxes go with it (their own pdeathsig, `--die-with-parent`, own PID namespace), and so does its journalctl watch (pdeathsig). The short S0 and TSO probe captures have no pdeathsig; they end by their own 5 s timeouts.
  - Anything else still ends at RuntimeMaxSec + 2 s, which for s2-d14 is before 60 s.
- **`--collect`:** the unit is unloaded when it ends, failed or not, so no failed unit is left behind and no `reset-failed` is needed. The patch has none.
- **Unit names:**
  - They carry the entry pid, so concurrent or same-second entries never share a name.
  - A pre-existing name is refused, not reused.
  - systemd-run itself also refuses an existing name. The entry side then touches nothing: it found no entry file from its own runner.
- **Parent caps:**
  - The entry process stays outside the scope and starts no GPU work.
  - `parent_check` records the entry process's cgroup and its effective memory.max, memory.swap.max and pids.max. If paired runs qual.py in its own scope, these are paired's caps.
  - It refuses below 256 MiB or 16 tasks, or when the entry process is already inside a b79g scope.
  - It records its rlimits and warns about finite RLIMIT_AS/DATA (< 64 GiB), RLIMIT_CPU, NPROC (< 4096) or NOFILE (< 1024), because the runner and every GPU client inherit them.
  - These records go into the entry file and the verdict (`guards.containment.parent_process`).
  - The entry process's own lifetime is bounded by RuntimeMaxSec + 3 s plus systemctl calls of at most 3 s each, normally milliseconds.
- **The runner's memory is not inside paired's cgroup.** The scope is a sibling under `b79g.slice`.
  - If paired wants one budget over both, it should set `B79G_SLICE=<its slice>.slice` with a MemoryMax on that slice.
  - `verify` takes the effective minimum along all ancestors, so such a slice cap is honoured and checked.

## Caps and their basis (`limits/caps.json`, from `limits/sizing.py`, read-only over saved data)

| plan | MemoryMax | TasksMax | plan bound | design worst | saved wall |
|---|---|---|---|---|---|
| s2-d14 | 2 GiB | 256 | 47 s | 290 s (no tail) | 5.0 s (S2-sys 0.26 s, S2-d14 0.26 s) |
| smoke | 8 GiB | 1024 | 161 s | 1325 s | 50.0 s (largest step S6-tso 9.4 s) |
| full | 12 GiB | 1024 | 276 s | 2075 s | none saved |

- **No saved memory or task peaks exist.** No run was contained yet, so the memory and task caps come from composition:
  - **s2-d14:** one Vulkan process per step, no compositor.
  - **smoke and full:** weston plus Xwayland and blender, or weston plus godot. App walls are at most 7.0 s.
- **Ordering:** s2-d14 is the smallest cap and full ≥ smoke, as requested.
- **Recalibration:** once contained runs record `memory.peak` and `pids.peak` (in the verdict's `guards.containment.end`), `sizing.py` recommends 3× and 4× the largest peak. It exits 1 when a cap is below that basis.
- **GPU memory is counted.** DRM GEM shmem pages are charged to the memory cgroup of the allocating process, so MemoryMax includes GPU buffers. That is why smoke and full need GiBs.

## Review notes and exact limitations

1. **systemd properties.** Each was confirmed read-only from the man pages and the D-Bus API of systemd 262:
   - TimeoutStopSec on a transient scope
   - RuntimeMaxSec on scopes (v244+)
   - OOMPolicy on scopes (v253+)
   - CollectMode via `--collect`

   systemd-run accepting all of them in one call has not been run live. If it rejects one, `gpu` refuses (exit 2). It never runs uncontained.
2. **OOM classification with `--collect`.** systemd's Result is usually gone when the entry process looks, so OOM is inferred from memory.events:
   - the scope's own events, polled every 0.2 s while it runs
   - `b79g.slice`'s hierarchical events, counted from the runner's containment step

   In a shared slice (B79G_SLICE), another cgroup's OOM in the same window could label a SIGKILLed runner `memory` instead of `killed`. Both are safety stops.
3. **Safety stops.** A later kernel, timeout, resource, memory, killed or task-limit stop takes precedence over an older matching smoke or full pass. A stopped run requires investigation before requalification.
4. **End of a short slot.** The scope can expire during S7 or the verdict write. Even if S2-d14 passed, the latest pointer carries the verdict for the entire run. A missing pointer or missing clean exit cannot prove success. `paired.py` and the inference checker require the matching complete run.
5. **SIGINT (Ctrl-C).** The entry process waits up to 3 s for the runner, which got the same SIGINT, then kills its own scope.
6. **Entry files.** They live in `evidence/runs/.entry/` and are removed after each run. A run killed with its entry process leaves one small JSON file. `probe.py`'s `*/verdict.json` glob and `compare` ignore it.
7. **Other commands.** `cpu`, `plan`, `d14-guard`, `compare`, `ref58` and the probe start no scope. A CPU trial still applies the limits installed through `lab()` and needs an attended check.

## Tests (`limits/test_contain.py`)

The command above uses a single process. Pass `--keep` only to inspect the private scratch tree.

**Sandbox.**
- An audit hook refuses subprocess, fork, exec and kill, and every open or listdir under /proc, /sys, /dev and /run. Z1 asserts none was attempted.
- The test reconstructs the proposal from the saved inputs in a unique private scratch directory. The default run then checks the actual integrated sources. Cleanup removes only that private directory.
- Mocks:
  - cgroupfs: a small directory tree
  - the systemd user manager: systemd-run scope creation, `show`, `list-units`, `kill`, `--collect` unloading
  - clocks, rlimits and signals
  - child processes: real pipes inside the process

**Groups.**
- **P1–P8, patch:** regenerated byte for byte; strict apply; compile; no OOM score text; reverse apply; drift refused; scratch-only changes in the three tools.
- **C1–C8, caps and units:** caps, unit names, argv, timespans, slice, classification.
- **V1–V19, verify:**
  - every cgroupfs and systemd check, each with a fault
  - ancestor-limit inheritance
  - hybrid cgroup
  - systemctl unreachable
- **I1–I8, contain_inner:** containment, the parent-death signal, the scope-end budget, and every refusal of the environment handshake.
- **R1–R13, run_scoped:**
  - no systemd-run
  - normal exit and status passthrough
  - refusal; runner-exited
  - pre-existing unit untouched
  - OOM with the unit collected
  - timeout, killed, outer kill
  - SIGTERM: own scope only, the other run untouched, default action
  - SIGTERM before containment
  - only own units named
- **B1–B8, before_scope:** same-name unit, other active scope, failed unit, list-units failure, nested run, tight parent cgroup, rlimit warning.
- **G1–G3, guard:** decisions, `observe`, ScopeGuard thread.
- **Q1–Q19, qual.py end to end:**
  - direct entry with a paired 56 s slot
  - argv contents
  - containment before lab, lock and steps
  - verdict and receipts
  - success publication after a clean exit and consistent evidence, including failure after an otherwise successful write
  - refusals: no systemd-run, unverified scope, scope env outside a scope, active run, lock busy, no evidence space
  - OOM, runtime and outer-kill reconstruction into exit-5 verdicts with receipts
  - plan, ref58, usage, gpu errors and compare: byte-identical output and exit, no systemctl
  - d14-guard identical
- **A1–A5, AST:**
  - only the intended functions change
  - only cmd_gpu and gpu_outer reach the scope API
  - cmd_gpu ordering
  - probe.py change limited to Probe.runtime
  - main, cpu, plan, compare and d14_guard unchanged
- **H1–H9, helpers:** bounded_run's four outcomes; S0 and TSO on bounded captures; truncated evaluator text; S7 short read; journal streaming; bounded KernelWatch; new_lines.
- **F1–F5, files.** PNG checks, bounded reads, tmpfs sizing, listing stale names without deleting them, and preflight.
- **N1–N4, install:** the real patched `lab()` over a fake lab harness: gates, limits, uninstall, missing hooks.
- **L1–L2, launcher:** `run_probe` gives the same results and error strings as the published version for ok, exit 1, bad JSON, missing and hang; flooding is capped.
- **S1–S3, sizing:** derive, below-basis flags, paired fit.
- **X1–X4, contain_check:** plan (nothing started), approval required, judge, and run() against the mocked user manager.

Each run writes a unique record under `limits/evidence/` with the test mode, stamp and process ID.

## Checks before the next supervised session

The [isolation review](isolation-review/README.md) found that both signal scenarios could appear to pass without ever testing their own workload. The integrated [diagnostic](contain_check.py) now identifies the exact child and its active unit. A signal test must finish before that unit's own deadline and return the expected signal. The other workload must remain active and then exit during cleanup. Cleanup only signals the diagnostic's own children directly. A name match alone never triggers cleanup.

Run these additional synthetic checks from `summit/bridge79/graphics`.

```sh
nice -n 19 prlimit --as=134217728 --cpu=12 --core=0 --fsize=1048576 -- python3 -IB limits/test_diagnostic.py
nice -n 19 prlimit --as=134217728 --cpu=12 --core=0 --fsize=1048576 -- python3 -IB limits/isolation-review/test_isolation.py
```

All 23 [diagnostic tests](test_diagnostic.py) and seven isolation tests passed. Two earlier integration attempts exposed a missing cleanup event in the simulated user manager. Its model now collects a stopped single-process scope even when it gets the signal directly. A failed cleanup remains a failure. The real user manager has yet to be checked.

## What a non-GPU integration check still requires (`limits/contain_check.py`)

`python3 -IB limits/contain_check.py` prints the plan and starts nothing. The operator must approve an attended `run --approved`. Each diagnostic checks for an existing run and at least 12 GiB of available RAM before starting. Unknown arguments, repeated cases, unexpected inherited test settings or a failed check stop the run. The operator should expect the following limits.
- a cap of 64 MiB and 16 tasks
- runtimes of 3 to 30 s for the main check and 40 s for the sleeping companion
- a tiny Python payload
- no GPU, device, bwrap or app

The evidence file is `limits/evidence/contain-check-<stamp>-p<PID>.json`. Check `full_pass` and all eleven results. A successful subset can only claim `ok`. An interrupted check can have no file. An ordinary failure after a successful case keeps the earlier results. These judgments are specific to the diagnostic and grant no permission to run hardware tests.

1. **Real scope creation.** systemd-run must accept `--collect`, `--slice=b79g.slice` and all six properties for a transient scope (scenario `verify`). That includes the environment and the entry-file handshake across the exec, and the runner being the scope's only process.
2. **stdout and exit passthrough** (`passthrough`).
3. **OOM kill confined to the scope.** The unit must be unloaded, and the entry side must still classify it as `memory`:
   - The heap test touches at most 65 MiB of payload data even if the memory controller fails.
   - The shared memory test writes at most 65 MiB to an anonymous memfd. It creates no desktop shared-memory file. The memory charge of a real sandbox's tmpfs mounts remains to be measured.
4. **Task limits.** The controller must record a refused task after the workload reaches 16 tasks. A generic Python thread error is inconclusive.
5. **Timeouts.** Require SIGTERM from the scope timer in the runtime case and SIGKILL from the entry process in the fallback case. Verify the workload began in both.
6. **Refusal of the same runner without a scope** (`refusal`).
7. **Behaviour with another b79g scope active:** not-ready 6; same name refused 2; the other scope not touched (`preexisting`).
8. **SIGTERM and SIGKILL to an entry process** end its own scope only, while another b79g scope stays active (`sigterm`, `sigkill`). This is the paired deadline case.

Still outside contain_check, also non-GPU but heavier, each needing the owner:
- `qual.py cpu` on the patched tree (lavapipe, nice 19). It shows the CPU path still passes with the limits installed: sized tmpfs, RLIMIT_FSIZE 64 MiB, ScopeGuard, bounded reads.
- `launch/test_gfx79.py` on the patched tree. It uses real subprocesses and now `graphics/scratch` instead of /dev/shm.
- bwrap tmpfs pages charged to the scope (a sized `--tmpfs` filled inside a scope).
- Whether 64 MiB RLIMIT_FSIZE and the tmpfs sizes suit Blender and Godot. Their saved outputs are at most 9.1 MB.

On the GPU side, which is not mine:
- the first contained `gpu s2-d14` and smoke runs on 58, to record `memory.peak` and `pids.peak` and recalibrate the caps with `sizing.py`
- one paired.py run inside its 56/60 s window
