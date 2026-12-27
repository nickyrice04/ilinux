# Build 79 graphics qualification and acceleration (bridge79/graphics)

**Hardware tests remain on hold after the [memory incident](../../resilience/README.md).** The [resource limits](limits/AUDIT.md) are integrated into the project runner. The [parent process](qual.py) confirms a clean exit before publishing a pass. The [result reader](tools/b79evidence.py) requires a complete plan, current source hashes, confirmed limits, both sets of resource counters and a clean kernel log. A successful subset cannot mark a build qualified.

The following historical runs used the earlier runner. Both succeeded on December 21 before the new checks were added.
- `evidence/runs/58-s2-d14-20261221-140732` (14:07:32-14:07:37): S0, S2-sys, S2-d14 and S7.
- `evidence/runs/58-smoke-20261221-140754` (14:07:54-14:08:44): all 11 steps, chip at most 57.8 °C, no kernel stop
  line.

Until a `qual.py gpu smoke` run passes on 79, build 79 is **untested hardware** for GPU rendering (static pins
only), and `probe.py` says so (`runtime.status: untested`, `hardware_tested: false`).
Interface for the coordinator: `INTERFACE.md`. S2-d14 contract: `contract-s2-d14.json`.

What the 58 GPU runs confirmed:
- S1 features `0x0003393e7cfe7c07` with bits 4 and 5 clear, as the source reading predicts; driver 1.0.0.
- S2 hashes are identical across both runs, and identical between the system driver, d14 and lavapipe for all 8
  hashed scenes, MSAA included. The CPU references therefore pin the exact output on any conforming driver.
- S3: Zink 37/37; native GL fails exactly the 7 known scenes, and all 30 others match the 58 image hashes.
- S4 and S5: the Godot and Blender pixel digests and the Blender render digests equal the earlier 58 runs.
- S6: hardware TSO gives 0 forbidden reorderings in 302 million samples; the STRONGMEM=0 control gives 34.4 million.

## Reproduce (from `summit/`, no device opens, nothing written outside this directory)

```
python3 -IB bridge79/graphics/probe.py --pretty               # snapshot, < 1 s, exit 0 pass / 1 regression / 2 unavailable
python3 -IB bridge79/graphics/qual.py cpu                      # CPU fixtures, about 1 min, see "Tests" (exit 0 = all as expected)
python3 -IB bridge79/graphics/launch/test_gfx79.py             # launcher proposal, 18 cases in a scratch tree
python3 -IB bridge79/graphics/qual.py d14-guard                # the S2-d14 guard on the real library
python3 -IB bridge79/graphics/qual.py plan smoke               # GPU plan, bounds and pass rules
python3 -IB bridge79/graphics/tools/uapi_abi.py matrix         # kernel/Mesa uAPI ABI matrix (gcc, about 5 s)
python3 -IB bridge79/graphics/tools/mkpins.py --check          # pins.json still describes this machine
nice -n 19 python3 -IB bridge79/graphics/tools/ref58.py        # 58 references from summit/graphics/runs (read only)
nice -n 19 sh bridge79/graphics/vk/build.sh                    # rebuild bin/vkqual and bin/drmparams
python3 -IB bridge79/graphics/qual.py ref58                    # the 58 reference commands (GPU, coordinator only)
```

## Findings

1. **Pins** (`pins.json`, `tools/mkpins.py`). 58 = `7.3.0-1-58-ARCH`, linux `84734bd09c79` (main), `aurora.ko`
   sha256 `eed343da08a4...`, 65 module parameters (41 exported in sysfs, core size 14368768). 79 = `7.3.0-1-79-ARCH`,
   linux `eaa4888ea110` (rtb-1), `aurora.ko` `5e734c2c8f87...`, 66 parameters (adds `g16_vertex_clustering`) and the
   `of:...Capple,agx-t6050` alias. Userspace is shared by both builds: mesa-aurora and vulkan-aurora
   `26.3.0_devel.202612020256.d1c183b2c39-1`, libdrm 2.4.134, vulkan-icd-loader 1.4.363.0, libglvnd 1.7.0, llvm-libs
   23.1.1, plus 9 pinned file hashes. The render node must be bound to `aurora`; builds 80+ switch to drm_aurora and
   are not qualified here.
1b. **79 drops 20 exported module parameters.** Of the 41 parameters 58 exports in sysfs, 31 are Rust-side with
   no modinfo entry, and the 79 module no longer contains 20 of them: 19 `g17p_*` diagnostics and `gem_stats`.
   Nothing sets them: there is no `aurora.*` on the kernel command line or in modprobe.d. probe.py therefore
   matches the exported names against the pinned module's bytes, and a 58 module loaded under the 79 name fails
   (fixture C6b). The exact exported set and core size of 79 are recorded on its first supervised run
   (`tools/mkpins.py` while running 79).
2. **The uAPI is compatible 58 -> 79** (`tools/uapi_abi.py`, `evidence/pins/uapi-matrix.json`). The tool compiles
   gcc probes of every struct layout, enum and define. 79 only adds feature bits 54-58. All three Mesa builds in
   use pair compatibly with both kernels: d1c183b2c39 (installed), 53d0ae50e04 (d14) and 6ef90e98042 (d20/f20).
   One pad was reused: `drm_asahi_vm_create.pad` became the kernel's `flags`, and Mesa zero-fills it.
   `struct drm_asahi_params_global` keeps its 624-byte layout.
   The 79 header tightens semantics without changing the ABI:
   - `max_mesh_workgroups` becomes a correctness bound; only 6ef90e9 reads it.
   - SUBMIT sleeps after about 2048 pending jobs per queue.
   - `SPARSE_TILE` is accepted when advertised.
   - `BIND_CACHED` refuses userptr and dma-buf. Mesa sends it only on driver v2, and both kernels report 1.0.0.
3. **One runtime feature change applies to this GPU.** G17 `get_params` on 79 adds `RENDER_TIMESTAMP_COPIES` and
   `COMPUTE_TIMESTAMP_COPIES` (bits 4 and 5). The other 79 additions apply to other boards: WHOLE_ATTACHMENT_RENDERS
   to non-M5 variants and RAY_QUERY_RESOURCES to G17P. The installed Mesa does not read bits 4 and 5, so it takes the
   same feature paths on both builds, and the deterministic outputs (S2-S5) must be bit-identical to 58.
   53d0ae50e04 reads them, so the d14 driver takes a new timestamp path on 79. S1 checks the exact delta.
4. **The real risk is runtime, not ABI.** drm/asahi changed by 44,421 insertions and 12,910 deletions across 276
   files, mostly G17 scheduling, fences, the RtScheduler and doorbell coalescing. The Vulkan probes therefore
   target ordering and completion rather than features:
   - timeline semaphores across two queues, with a host signal released after all submits
   - a 3000- or 6000-submit burst past the new 2048-job throttle
   - per-submit compute chains and indirect dispatch
   - timestamps with availability
   - partial renders that need many layers of depth-tested geometry
   - MSAA resolve, copies and blits
   Every output is checked exactly against a CPU reference, so a silent rendering error fails the scene.
5. **x86 translation.** `PR_SET_MEM_MODEL` (TSO) is identical at both pins, and the config enables it in both. SME
   is hidden by default on 71-79 (`arm64.nosme`) and visible on 58, so probe.py reports it as a warning. S6 checks
   TSO and the Box64 message-passing litmus at runtime, with a negative control that must show reorderings.
6. **Launchers on 79 today**: `eyelinux-vulkan` refuses (58 only), and `eyelinux-gfx` f20 falls back to the system
   driver. Everything else runs unchanged with no kernel check. That includes Blender's selected `vulkan` path
   (`~/.config/eyelinux/gfx-select.json`). So without an adapter, Blender would run on an unqualified GPU path on 79.

## What is here

| Path | Purpose |
|---|---|
| `probe.py` | Snapshot (pins, uAPI pairing, bound driver, loaded module identity, userspace, TSO/SME, launchers, latest GPU run) |
| `qual.py` | Plans, CPU fixtures, the guarded GPU runner, compare, the static d14 guard, the 58 reference commands |
| `vk/vkqual.c`, `vk/shaders/` | Vulkan 1.3 probe, 9 scenes with exact CPU references, fault injection (`flip`, `drop`, `nobarrier`), self-tests (`crash`, `hang`, `silent`) |
| `vk/drmparams.c`, `vk/uapi/asahi_drm.h` | Read-only DRM_IOCTL_VERSION and ASAHI_GET_PARAMS (79 header, layout-asserted) |
| `tools/uapi_abi.py`, `tools/mkpins.py`, `tools/ref58.py`, `tools/cpufix.py` | ABI comparator, pins, 58 references, CPU fixtures |
| `refs/ref58.json`, `refs/lvp-vkqual.json` | 58 GPU references (glmatrix per scene, Godot and Blender pixel digests); lavapipe hashes |
| `lab/` | lavapipe and validation-layer manifests, d14 ICD manifest, the bwrap runner `cpurun.sh` |
| `launch/` | `eyelinux-gfx79` adapter proposal, `mkshims`, `fallback.json`, tests |
| `evidence/` | pins and uAPI evidence, CPU fixture runs, GPU runs (`runs/`) |

The GPU runner reuses the lab's harness (`summit/graphics/src/lab/gfx.py`, `apps.py`) read-only. It provides the
offline bwrap sandbox with only the render node, a private home, mapped-library verification, the Weston headless
compositor and the sensor sampler. Its outputs are redirected here, and it adds a 75 °C guard, the slot end and a
kernel-journal follower.

## Tests (`qual.py cpu`, no device)

Last run: `evidence/cpu-20261221-140655/fixtures.json`, **101/101 as expected in 22 s**, plus
`evidence/logs/cpu-20261221-140655.log` (launcher tests, `mkpins --check`, uAPI matrix, probe: all exit 0).

| Group | Count | What is shown |
|---|---|---|
| A, the real harness on lavapipe | 17 | All 9 vkqual scenes pass at cpu and smoke size, with hashes equal to `refs/lvp-vkqual.json` (unchanged across rebuilds). `--inject flip` and `--inject drop` fail 9 of 9 scenes. A missing barrier passes on results alone (A4, a known limit) but fails under sync validation (A5). A clean validation run maps the layer. Crash, hang (timeout, exit 5), exit 0 without output, a truncated stream and a reference hash mismatch are all caught. Lavapipe answering for the system driver or for d14 is caught; d14 is caught by device name and mapping, because lavapipe shares its Mesa revision. drmparams in the sandbox finds no render node. |
| B, evaluators | 43 | drmparams 58->79 rule (bits 4,5 required, any other bit, field or version change fails); glmatrix against the 58 reference (an image change, a missing scene or a wrong renderer fails, and a fixed known failure only warns); a one-channel change to the real 58 Blender proof image; Blender digest; a foreign Vulkan driver mapped; kernel stop lines, near misses and the PMP exemption; TSO litmus; verdict precedence |
| C, probe.py | 19 | Fake sysfs trees: no render node (2), drm_aurora (1), kernel 80 (2), changed loader (1), unknown parameter (1), the 58 module under the 79 name (1), 79 static pins (0, `untested`), a 79 run failed (1), passed (0, `qualified`), a failed s2-d14 or a thermal stop or a CPU dry run (ignored), a kernel-line stop (1) |
| D, uapi_abi | 5 | identical, 58 header on the 79 kernel compatible, a widened field, shifted ioctl numbers and a moved feature bit are breaking |
| E, glmatrix | 2 | 4 scenes pass on Zink over lavapipe; `--corrupt` fails |
| F, G, H, I | 15 | TSO on this CPU; the d14 guard passes on the real library and refuses an override variable, another release, a different file, mode 0644, a symlink and a group-readable directory; plan bounds; the gpu command refuses a too-short slot (exit 6, no lock), a missing `--until` and an unknown plan; `compare` re-evaluates the run identically |

The suite found five defects before they could matter:
- a fixture that tested nothing (bit 27 was already set);
- a runner deadlock (after one failed 79 run, S0 would have stopped every re-qualification);
- the recurring PMP line that would stop slots;
- the app mapping check asking for libraries apps.run does not verify;
- a fake 79 sysfs that used 58's parameter set. The last one led to finding 1b.

`launch/test_gfx79.py` covers 18 launcher cases:
- run unchanged on 58 and on a qualified 79
- CPU fallback on 79 when untested or failed, on a probe timeout or garbage output, and on an unpinned kernel
- `--policy refuse` and `--policy gpu`
- `eyelinux-vulkan` running its command on the CPU path
- `--check`
- refusal of an unknown launcher, a changed or symlinked launcher, or a changed lavapipe
- shims

## Fallback and launcher adaptation (proposal, not installed)

`launch/eyelinux-gfx79 [--check] [--policy cpu|refuse|gpu] LAUNCHER ARGS` runs the pinned launcher unchanged on 58
or when probe.py reports a qualified 79. In every other case (79 untested or failed, pin regression, unpinned
kernel, drm_aurora, probe error or timeout) it applies the policy. The default policy, `cpu`, uses the pinned
lavapipe (sha256-checked) through `VK_DRIVER_FILES` and runs OpenGL through Zink on it (the installed Mesa has no
software GL). `eyelinux-vulkan` is skipped and its command runs directly.
It refuses a launcher whose file is not the pinned one. It changes nothing on disk: call it directly, or put a
`launch/mkshims DIR` directory first on PATH for a session. Delete it to roll back.
The CPU path is correct but slow. It is proven by the vkqual and glmatrix fixtures, but it is untested with
interactive Godot or Blender sessions.

## Limits

- No GPU data for 79. Obtain a fresh, supervised 58 reference with the current runner before any comparison.
- lavapipe executes serially, so a missing barrier does not change results there (fixture A4). Only
  synchronization validation (A5, and S2-sys-validation in `full`) or a real GPU shows it.
- S2 hashes are compared only with the same driver's 58 receipt. On 58 they also equal lavapipe's, so on 79 a
  mismatch can be checked against an independent CPU result (`refs/lvp-vkqual.json`).
- The kernel stop pattern is deliberately broad (any `drm`, `fault`, `timed out` or error-level line). An unrelated
  display or USB error during a run can stop it; the run then reports the line, and exit 5 is conservative.
  One exact line is exempt: the power-management coprocessor's `apple_pmp ...: RTKit: refused auxiliary buffer
  request <hex>`. It recurs at error level in bursts of 6 every 15 minutes on this 58 boot (13:11:39, 13:26:39,
  ...), and without the exemption it would stop about one 3-minute slot in five. Fixture B4 shows that near
  misses, including the same text from the GPU, still stop.
- Godot results are compared by the final frame's pixel digest only. Frame pacing is not a pass criterion here
  (the summit/graphics pace work covers it).

## Incident (reported to the coordinator at the time)

At 12:49:26-12:49:32 I ran `git cat-file` and `git ls-tree` on the existing partial clones in `summit/kernel/upstream`
(linux-delta, linux-hist, linux-hist2). That triggered lazy fetches, which wrote new promisor packs. I saved the
two uAPI headers I needed into `evidence/pins/uapi/` and deleted exactly the new pack files at 12:50:00; only the
pack directory mtimes remain changed. Details: `evidence/pins/lazy-fetch-revert.txt`.
Since then, object reads use my own clone in `scratch/linux` or `GIT_NO_LAZY_FETCH=1`, and no existing tree has
been written (checked for summit/graphics/dist/mesa after two read-only `git grep` calls at 13:36).

## Sources and revisions

- Kernel: https://github.com/aurora-silicon/linux at `84734bd09c79f298a478c7483a1ba611621d6964` (58) and
  `eaa4888ea110be7d054c0d8c04de44b90971fc0d` (79): `include/uapi/drm/asahi_drm.h`;
  `drivers/gpu/drm/asahi/g17/mod.rs:3217-3218` (58) and `:3470-3473` (79, timestamp-copy bits);
  `drivers/gpu/drm/asahi/driver.rs:100-102` / `:101-103` (version 1.0.0);
  `arch/arm64/kernel/process.c` and `include/uapi/linux/prctl.h` (PR_SET_MEM_MODEL).
- Mesa: https://github.com/aurora-silicon/mesa at `d1c183b2c39e8be2a5ffd3b99c350c241b793725` (installed):
  `src/asahi/lib/agx_device.c:1402-1405` (vm_create zero-fill). At `53d0ae50e04` (d14):
  `src/asahi/vulkan/hk_frame_anatomy.c:389-391` (reads bits 4 and 5). At `6ef90e98042` (d20/f20):
  `include/drm-uapi/asahi_drm.h`.
- Vulkan 1.3 core (timeline semaphores, synchronization2, dynamic rendering, standard sample locations):
  https://registry.khronos.org/vulkan/specs/latest/html/vkspec.html
- Khronos validation layer 1.4.363.1, synchronization validation (`VK_LAYER_VALIDATE_SYNC=1`):
  https://github.com/KhronosGroup/Vulkan-ValidationLayers/blob/main/docs/syncval_usage.md
- 58 GPU references: `summit/graphics/README.md`, `GRAPHICS-EXT.md` and `runs/` (glmatrix 09:08 and the 09:16
  retest, binary `b7ce5a8e`; apps-* Godot and Blender runs), extracted by `tools/ref58.py`.
