# glfix offline checkpoint (2026-12-21 14:42 EST)

The coordinator suspended all build and launch paths after the host's forced shutdown at 14:22:43
(msg_af7ba89179ef, msg_b710ec95e8b7). No slot is assigned while the owner is away. This file records where the
work stands and what needs a fresh supervised slot. Incident details: `evidence/incident-20261221-reboot.md`.

## State, re-verified offline at 14:42 (one core, nice 19)

- `tools/src.py check`: commit d1c183b2c39e, tree d7929e02, 14317 blobs present, patch and patched-copy pins hold.
- `scratch/piglit.git` at 81f9eac8cc0b and `scratch/waffle.git` at 920b709036d7 (v1.8.3): `git fsck --full` clean.
- `scratch/pkg`: python-numpy 2.5.5-1, cblas, lapack and blas 3.12.1-2 archives match the recorded SHA-256
  (`evidence/piglit-sources.json`; signatures were checked at fetch with key 68B3537F...).
- 39 unit tests pass (`tests/test_glfix.py`), including the up-front refusals.
- `windows.json`: blocked, no light window, no slot, no GPU slot. `build.py all|tools|stock|cand|preflight`,
  `src.py export`, `piglit.py fetch|build` and every `launch.py` mode refuse before starting anything (checked).
- The tmpfs `/run/user/1000/glfix` does not exist (lost in the reboot and deliberately not restored). `out/` does not
  exist: no build has completed. `scratch/` is 108 MB.

## Done before the reboot (evidence kept)

| step | record |
|---|---|
| source export (byte-exact, cand differs only in agx_pipe.c, agx_query.c) | `evidence/src-export.json` (tmpfs copy lost) |
| preflight: toolchain tree hashes, GL deps in the sandbox, stage A `meson setup` | `evidence/build-preflight-20261221-140752/` |
| piglit, waffle, signed packages fetched and verified | `evidence/piglit-sources.json` |
| launcher pipeline, negative control (installed driver rejected by route.py) | 14:09 tmpfs run (lost); `evidence/runs/launch-system-probe-20261221-142543` (the post-reboot slip, same result) |
| aborted build start, 14:22:06-14:22:07, configure only | `evidence/build-all-20261221-142206/` (4 empty files) |

## Not yet exercised (will be tested in the slot)

Stage A compile, stage B builds and `collect`, the identical-control diff on real trees, the waffle/cmake/numpy
build sandbox for piglit, routing probes of the private builds (and the soname-mixed control), glmatrix and piglit
under the drm-shim (whether `g17s-kernel` runs them cleanly is unknown; `--chip g17s` is the fallback), and
every GPU path.

## Updated offline checkpoint at 16:34 EST

The build, export, launcher, test reader and session safeguards are integrated in the project. The previous work directory was lost in the reboot. A new private mount exists only inside a bounded session. The mount point doubles as the admission lock, so `build.py clean` refuses to remove it. [Offline tests and scope limits](containment/README.md) cover preflight, a whole build and the shim. The actual scope, nested sandbox and new limits remain untested. No window is open.

Use `python3 -IB containment/contain.py plan light` for the command preview. The following **future attended** steps each require an open, supervised window. Run them individually in this folder and review the evidence after each one. Never include the GPU in these sessions.

| Command after approval | Contents | Maximum runtime |
|---|---|---|
| `python3 -IB containment/contain.py run light` | Fresh export and sandbox preflight | 7 min |
| `python3 -IB containment/contain.py run build` | Fresh export, stock and changed Mesa, inventories, Waffle and Piglit | 40 min |
| `python3 -IB containment/contain.py run shim` | Routing controls, glmatrix with repeat, Piglit in the CPU shim | 15 min |

A process fault, cap event or incomplete record blocks further work. A complete record can still show rendering failures. Inspect the comparison and the private tag before deciding whether a hardware study is warranted. The [GPU design](README.md) and network fetch require separate implementation and review.

### Integrated SHA-256 inventory

```
73c3daa8a67e10879eb537fe5b1463573be1b6d78e4709af0fb50e5f809f59a3  tools/build.py
0726c62e00c9c4022b17811265cdfc2f9ed711ccaa935a4c6a43c2a7dd7c4017  tools/common.py
738b5c617f10e56e2d5473549d8e0580dec38552c6a9f7ffa94da1ff45109345  tools/inventory.py
c94056b40d36b21554e7f1478b94a92f52c71789cb6a7976e0ee45fb97910f61  tools/launch.py
7bf18e88e936b295a9c0d57c91365ab53d4679cc892c4c92e91ceddb37f66823  tools/piglit.py
e53005e00a29e0d0022defcef8d0254057c520420705742f06cea893d12fe9ef  tools/route.py
b945be14f56eb3b0b6a03200990748ad9b1474badd1d1cd0c3da374dbc46929b  tools/runner.py
6480a6f29b32a79aa55999fc3ba633cd192f7e7bb3676c6ff8a620f440df4e9b  tools/src.py
81f29db04dd1537b6ab4408d8d165786f7ef65ec099aa4674e02f7e4a8b8f74f  tests/test_glfix.py
3c907204b17db1324de911af31508cdb9fef446fe39dc3620f75149a36064ac6  launch/glfix-run
29f5f22146536f932f1ea32d9e46d208e5041eff8939631da35c28bf6849f765  windows.json
072ac9822d08248f10e0fbfb5fc00f1be8013bc70e5785303887412b61db1a38  containment/contain.py
6cd84b4d1e2f58e5bfb1d08329a31bb18326d8750d5effa94ebd93976b054755  containment/replay.py
1e426de40860056956a27a4fcacdb6c8e00c4b4177c4b1ddfae8085cc37deeaf  containment/test_completion.py
64384f6e4f44da6ca2447701f04a67b786dbdaffe909a8f91be6276051f7e518  containment/test_contain.py
f921da796f4222c58ce8bb84ed627ad6bf97285f4c45482b285a599a4cd1864a  containment/test_records.py
ec34c294b88c8e875a332e58ad2c3d4f1fd96e8177fdf21a1de72b5ffb39da5a  containment/glfix-containment.patch
454cf755450f297ee320905a481e3d7f6cdbd67878cbdf64df490549c7ebe8ed  containment/pathcheck/session-home.patch
8a5857a543cbc364d76258bbb5df5dfdf2c47d94b6c6e473c4a7ca4d09238a03  containment/pathcheck/test_paths.py
```

## Historical file hashes at 14:42 EST

```
57955d8145518d9bd9538c8a6314fa09ab7de6e67f23df782eeb07650af45fbf  tools/build.py
f15d9ddd5543ceb4cad36fe62d00b4ab69fceb15d97b26871dd4ffc899492894  tools/common.py
738b5c617f10e56e2d5473549d8e0580dec38552c6a9f7ffa94da1ff45109345  tools/inventory.py
604539a336b47a693f83abd36ad6ad7d25af941e4807cbe65af5570759150441  tools/launch.py
75b7f1c30201bb652b89c88042e09b6b97f8c4ca0344c66e8a1d5b316e383d14  tools/piglit.py
e53005e00a29e0d0022defcef8d0254057c520420705742f06cea893d12fe9ef  tools/route.py
ebd203745634233333bbc7dba2f4c3a76d0fb5970007bfe6adc4feae981c4f09  tools/runner.py
36c1c8fc5699a4f2c981cf35343ee7eb1b301eddb376d18020f194c98446cf88  tools/src.py
034fd23dab6646888afa5d3850f5166122c81dd1364e9baf0e52316f59d06cec  tests/test_glfix.py
3c907204b17db1324de911af31508cdb9fef446fe39dc3620f75149a36064ac6  launch/glfix-run
29f5f22146536f932f1ea32d9e46d208e5041eff8939631da35c28bf6849f765  windows.json
```
