# bridge79/graphics interface (for the coordinator)

All commands run from `summit/` as the desktop user and write only under `summit/bridge79/graphics/`.
Nothing here installs, configures, reboots or touches boot files. GPU steps open `/dev/dri/renderD128` only inside a
bwrap sandbox, only with `qual.py gpu` and only inside a slot you grant. **Build 79 is untested hardware for GPU
rendering until a `qual.py gpu smoke` run on 79 passes. The coordinator's 58 runs at 14:07-14:08 passed and are the
references.**

## Snapshot (no GPU, no writes, no device opens, about 0.2 s)

```
python3 -IB bridge79/graphics/probe.py [--pretty]
```

One JSON document. Exit **0** pass, **1** regression, **2** unavailable (no Apple AGX render node, a kernel that
is not 58 or 79, missing pins, or an internal error). Key fields: `verdict`, `exit`, `build` ("58" or "79"),
`failed` (check ids), `warnings`, `runtime.status` (`reference` on 58, `untested` until a 79 GPU run passes,
then `qualified` or `failed`), `hardware_tested` (false = untested hardware label), `uapi`, `launchers`
(the effect of each installed launcher on this build). There are no serials, IDs, host or user names.
A regression means the running kernel module, the uAPI pairing, the installed Mesa/loader/libdrm/ICD, the bound
driver or x86 hardware ordering differs from the pins, or the latest recorded system-driver GPU run (`smoke` or
`full`) for this build and userspace failed or stopped on a kernel line or a timeout. A private-driver case
(`s2-d14`), a CPU dry run, or a run that ended incomplete (not ready, thermal, battery, slot end) neither qualifies
nor fails the build.

## Qualification runner

```
python3 -IB bridge79/graphics/qual.py plan smoke|full|s2-d14   # steps, bounds, pass rules; no device, no writes
python3 -IB bridge79/graphics/qual.py cpu                      # fixtures on lavapipe and synthetic data; no device
python3 -IB bridge79/graphics/qual.py d14-guard                # static S2-d14 guard; no device
python3 -IB bridge79/graphics/qual.py gpu smoke|full|s2-d14 --until HH:MM[:SS] [--steps ID,...]   # granted slot only
python3 -IB bridge79/graphics/qual.py compare RUN [REF_RUN]    # re-evaluate a run's raw outputs; exit 0/1/2/5/6
python3 -IB bridge79/graphics/qual.py ref58                    # the 58 reference commands
```

`gpu` refuses to start when the slot ends sooner than the plan's bound (`plan` prints it: smoke 161 s, s2-d14 47 s,
full 276 s) and takes the shared lock `/run/user/1000/eyelinux-v10.lock` without waiting. Before every GPU step
it needs AC, a chip below 60 °C and foreign GPU use below 40 ms/s (waits up to 30 s). It does not start a step
that cannot finish before `--until`. It stops the current step at 75 °C, on battery, at `--until`, at the step
timeout, or at the first new kernel line about the GPU, DART, firmware, a hang or a panic. Any error-level kernel
line also stops it. Later steps are then skipped (exit **5**).
It follows the kernel journal while it runs and diffs it at the end (S7).
Results: `bridge79/graphics/evidence/runs/<build>-<subset>-<stamp>/verdict.json`, one directory per step with the
raw stdout/stderr, command, client env, sensors and `step.json`. Exit **0** pass, **1** regression, **2**
unavailable or refused, **5** safety stop, **6** not ready or incomplete (lock busy, slot too short, too warm, no 58
record yet for a step that needs one).

Containment (`tools/b79limits.py`, `limits/AUDIT.md`): `gpu` runs the whole runner and every process it starts in
a transient systemd user scope `b79g-<build>-<subset>-<stamp>-p<entry pid>.scope` (slice `b79g.slice`, or
`B79G_SLICE=NAME.slice`) with MemoryMax (s2-d14 2 GiB, smoke 8 GiB, full 12 GiB), MemorySwapMax=0, TasksMax (256,
1024, 1024), RuntimeMaxSec (s2-d14: the slot, so the scope ends by `--until`; smoke and full: the slot plus 60 s; at
most the plan's worst case), TimeoutStopSec=2, OOMPolicy=kill and `--collect`. No OOM score is changed. The runner
checks the scope in cgroupfs and systemd before it opens any device or takes the lock, and ends with the entry
process (parent-death signal). When the scope cannot be established or verified, when a unit of that name exists,
or when the entry process itself is in a b79g scope, `gpu` prints `{"verdict": "refused", "exit": 2, "error":
"containment: ..."}` and exits **2** without a run directory; while another b79g scope is active it exits **6**
(not ready). When the scope ends the runner (memory or runtime), the entry process writes the verdict and receipts
as a safety stop (exit **5**, safety_kind `memory`, `timeout` or `killed`). SIGTERM to the entry process ends its
own scope and then itself. `plan`, `cpu`, `d14-guard`, `compare`, `ref58` and probe.py never start a scope.

## Brief 79 smoke subset (`smoke`, about 90 s of GPU work, 2-3 min wall clock)

| Step | What | Pass on 79 |
|---|---|---|
| S0 | `probe.py` | exit 0 |
| S1 | `drmparams`: DRM_IOCTL_VERSION and ASAHI_GET_PARAMS group 0 (read only) | features = the 58 value plus bits 4 and 5 (G17 timestamp copies); driver 1.0.0 and every other field unchanged |
| S2-sys | `vkqual --size smoke` on the system driver: 9 Vulkan scenes with exact CPU references (compute chains, 3000-submit burst, cross-queue timeline ordering, timestamps, rects, partial renders, MSAA, copies, indirect) | every check exact; result hashes equal to the 58 receipt |
| S3 | glmatrix on Zink and on native GL (37 scenes each) | Zink 37/37; native: the 30 that pass on 58 pass with the same image hashes, the 7 known failures stay known |
| S4 | Godot 4.6.3 Forward+ and Compatibility through Zink (1200 frames each) | pixel digest equal to 58 (`refs/ref58.json`) |
| S5 | Blender 5.2.3 EEVEE background render, Vulkan backend and OpenGL through Zink | render digest and pixel digest equal to 58 |
| S6 | x86: `tso-probe`, the Box64 message-passing litmus with the TSO preload, and a STRONGMEM=0 control (CPU) | TSO on, 0 forbidden reorderings, and the control must reorder |
| S7 | kernel log over the plan | no new stop line |

`full` adds S2 repeated (determinism), S2 at full size, S2 under Khronos synchronization validation, Godot Mobile
and Compatibility on native GL.

**A new 58 reference is required.** The two passing 14:07–14:08 records predate the resource limits.
The automatic reference selector requires the whole plan to pass under the current [checks](limits/AUDIT.md).
The earlier results remain available for explicit historical comparisons.
On 79 a step without a 58 record ends `no-reference` (exit 6), never `pass`. S3-S5 compare with the 58 GPU results
that `summit/graphics` recorded (`tools/ref58.py` -> `refs/ref58.json`).

## S2-d14: the private Dec 14 driver beside the system driver (`s2-d14`)

Contract: `contract-s2-d14.json`. Steps: S0, S2-sys, S2-d14, S7. S2-d14 runs `vkqual --size smoke` against
53d0ae50e04 (`~/.local/share/eyelinux/parity-vulkan-53d0ae50e04/libvulkan_asahi.so`, sha256 `fb086459...`) through
its own ICD manifest `lab/profiles/d14_icd.json`. It runs no applications, no layers and no launcher, and has no
release override. Its guard is independent of S2-sys: exact pinned release, library sha256, size, owner, mode
0400, no symlink, a private directory, pinned host loader and libdrm, and no override variables in the caller's
environment. A refusal skips S2-d14 only.
Each case writes `S2-<case>/receipt.json` (schema `bridge79.s2.receipt/1`) with its own case id, library hash,
`driver_info` and mapping proof. `evidence/runs/LATEST-s2d14-<build>.json` points at the latest d14 receipt and
holds its sha256. Its status now describes the entire run. The parent must observe a clean exit before writing
a pass. Consumers verify `guards.containment.clean_exit` in the matching verdict and check for a newer attempt.
On 79, S2-d14 is compared only with a passing 58 S2-d14 receipt of the same library hash.
Expected difference: 79 advertises the timestamp-copy feature bits that 53d0ae50e04 reads, so d14 takes a new
timestamp path on 79 and the installed driver does not.

## Launchers on 79 (proposal only, nothing installed)

`launch/eyelinux-gfx79` wraps the nine pinned graphics launchers. It runs them unchanged on 58 and on a qualified
79, and otherwise on verified CPU rendering (lavapipe, OpenGL through Zink on it). `--policy refuse` refuses
instead, and `--policy gpu` runs unqualified by explicit choice. It refuses a launcher whose file differs from its
pin. `launch/mkshims DIR` writes PATH shims for a session. Tests: `python3 -IB launch/test_gfx79.py`.
Today on 79 without it: `eyelinux-vulkan` refuses (58 only), `eyelinux-gfx` f20 falls back to the system driver,
and Blender's chosen `vulkan` path and every other launcher run unchanged with no kernel check.
