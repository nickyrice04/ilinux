# Private native GL comparison for M5

**Suspended after the December 21 restart.** The stock build, two-patch candidate and GPU checks have not run. This folder holds sources, previous probes and the [offline checkpoint](CHECKPOINT.md). No installed driver, cache or desktop settings changed.

The build tools now require a [bounded session](containment/README.md). A private scratch mount exists only inside the session. The three implemented profiles have no GPU or network access. Even an open GPU window cannot enable a launch with these tools. No build window is scheduled.

See the incident timeline and [the recovery report](../../resilience/README.md) for the preflight and subsequent loss of temporary files.

## What is built

| | stock | cand |
|---|---|---|
| source | d1c183b2c39 (tree d7929e02), the installed mesa-aurora 26.3.0_devel...d1c183b2c39-1 | the same + `native-fixes/patches/0001` and `0002` |
| differs in | - | `src/gallium/drivers/asahi/agx_pipe.c`, `agx_query.c` (byte-equal to `native-fixes/patched/`) |
| options | identical (`tools/build.py plan`) | identical |
| in-sandbox paths | `/build/src`, `/build/out`, `/build/tools` | identical |
| GL_VERSION | `... Mesa 26.3.0-devel (git-d1c183b2c3+glfix)` | identical (variant is proved by path and hash) |

Patch 0001 routes M5 `clear_buffer` to `u_default_clear_buffer` (CPU) instead of the precompiled fill kernel; 0002
sends query-buffer-object results down the CPU path on M5. On the installed driver both kernels are refused by
`agx_m5_precomp_admitted` and the batch is dropped ("precompiled compute program has no proven native descriptor
encoding" / "dropping work"), which is what glmatrix `copies` (128 of 256 words unwritten) and `queries_sync`
(query buffer 0 instead of 800) show on the GPU (summit/graphics/GRAPHICS-EXT.md, 09:16 retest).

Runtime files collected per variant into `out/<variant>/usr/...` (read-only): `libEGL_mesa`, `libGLX_mesa`,
`libgallium-26.3.0-devel.so`, `libgbm`, `gbm/dri_gbm.so`, `dri/*` (the X-server shim links), `drirc.d`, the glvnd
vendor file, and `libasahi_noop_drm_shim.so` (d1c's own drm-shim, built with `-Dtools=drm-shim`).

## Provenance

- Mesa: private bare repo `scratch/mesa.git` (no remote, `gc.auto 0`, alternates to `summit/graphics/dist/mesa`,
  read only). `tools/src.py check` verifies commit and tree ids, the two patch sha256 pins, the patched copies
  and that `native-fixes/orig-d1c/*` are the d1c blobs. `tools/src.py export` writes `git archive` into tmpfs and
  re-hashes all 14317 blobs (byte-exact: `info/attributes` disables the tree's `eol=crlf` conversions, which only
  touch 33 CI/docs text files, none a build input), applies the patches with no fuzz and no offset, and requires
  `diff -rq` to show exactly the two files. Record: `evidence/src-export.json`.
- Toolchain: the staged, hash-recorded build environment of `summit/graphics/dist/build` (LLVM 23.1.7, libclc,
  SPIRV-LLVM-Translator, SPIRV-Headers, mako, markupsafe, ply, meson 1.12.1, ninja 1.13.2, wayland-protocols
  1.50) re-verified against `provenance.json` tree hashes before every build; system GCC 16.1.1 20260430 (the
  compiler of the installed package).
- piglit `81f9eac8cc0b` (the revision d1c's `.gitlab-ci/container/build-piglit.sh` pins) and waffle v1.8.3
  (`920b709036d7`, upstream release tag, re-checked with `ls-remote`), fetched by commit id over HTTPS into private
  bare repos (`transfer.fsckObjects`). Arch Linux ARM `python-numpy`, `cblas`, `lapack`, `blas` (piglit's CMake
  requires `import numpy`): mirror database over HTTPS for file name, size and SHA-256, then `gpgv` against the
  system's packaged keyring, key 68B3537F39A313B3E574D06777193F152BDBE6A6. cmake 4.5.1: the local staged copy
  (`~/.local/share/eyelinux/cmake-4.5.1+ninja-1.13.2`, PyPI wheel sha256 6254189b...), tree hash recorded per build.
  Record: `evidence/piglit-sources.json`.
- glmatrix: `summit/graphics/bin/glmatrix`, sha256 b7ce5a8e... checked before every run.

## Build (tools/build.py)

Two stages, as `summit/graphics/src/build/mesafix.py`: stage A builds `mesa_clc`, `vtn_bindgen2` and `asahi_clc`
from the stock tree with LLVM; stage B builds each variant with `-Dllvm=disabled -Dmesa-clc=system
-Dprecomp-compiler=system` and a native file pointing at those tools, so both variants use the same compiled
precomp compiler. bwrap: every namespace unshared (no network), capabilities dropped, `/usr` overlaid read-only
with the staged toolchain, read-only sources, cleared environment with the Arch makepkg flags,
The commit time sets `SOURCE_DATE_EPOCH`. The session uses low CPU and I/O priority and at most three build jobs. A hot build pauses at 80 °C until it reaches 70 °C, with a 120-second cumulative limit per step. Loss of AC, an unreadable temperature, less than 8 GiB available or a closed window stops the job.

`tools/inventory.py` hashes both runtime trees (sha256, mode, link targets, SONAME, NEEDED, RPATH/RUNPATH,
build-id, compiler, version tag). The identical-control rule (`inventory.py diff`): same file list and links,
same ELF dependency metadata, no RPATH/RUNPATH anywhere, the private tag in libgallium, and byte-identical
files except exactly one, `libgallium-*.so`, which must differ.

## Isolated per-process launch (launch/glfix-run, tools/launch.py)

```
launch/glfix-run run cand shim -- /opt/bin/glmatrix ...     # or: stock; probe | shim | gpu
```

Each launch: verify `out/<variant>` against its inventory; bwrap with all namespaces unshared, `/usr`
read-only, only `/etc/ld.so.cache`, a tmpfs `/tmp` with private HOME and XDG dirs (no `~/.drirc`, no shader
cache), `out/<variant>` read-only at `/opt/glfix/<variant>`, a generated glvnd vendor file whose `library_path`
is the absolute private `libEGL_mesa.so.0`; cleared environment with `__EGL_VENDOR_LIBRARY_FILENAMES`,
`__GLX_VENDOR_LIBRARY_NAME=mesa`, `LD_LIBRARY_PATH`, `LIBGL_DRIVERS_PATH`, `GBM_BACKENDS_PATH`, `DRIRC_CONFIGDIR`,
`MESA_SHADER_CACHE_DISABLE=true`, `LD_DEBUG=libs`. Modes: `probe` (no device), `shim` (no device node; the
variant's drm-shim preloaded, `ASAHI_SHIM_CHIP=g17s-kernel` by default: the M5 Pro as the G17 kernel presents it,
with the M5 submission gate; G17S is in `agx_chip_g17_m5` like the real G17C), `gpu` (only
`/dev/dri/renderD128`; refused unless `windows.json` grants a GPU slot, the shared lock is free, AC, below
60 C; stopped at 75 C; new kernel lines recorded).

Routing hazard and how it is closed: the private and installed `libgallium-26.3.0-devel.so` (and `libEGL_mesa`,
`libgbm`) share sonames and the libraries carry no RPATH, so a private vendor library without the private
`LD_LIBRARY_PATH` silently binds the installed libgallium. `tools/route.py` therefore checks, for every process
that touched Mesa, the loader's own log (`calling init:` lines) and `/proc/self/maps` where available: every
Mesa object must come from `/opt/glfix/<variant>/` and be in that variant's inventory, `libEGL_mesa` and
`libgallium` must both be private, and in shim mode the shim must be preloaded. Negative controls run every time
(`runner.py routing`): the installed driver and the soname-mixed case must be rejected.

## Reproduce the offline checks

The [offline checks](containment/README.md) exercise the actual code with simulated child processes and archived graphics results. The [supervised procedure](CHECKPOINT.md) covers preflight, builds and the software shim. Direct exports, builds and launches refuse outside their sessions.

## Future GPU test design

This remains blocked even with a GPU slot. It needs a new, separately reviewed and tested session, both successful builds, matching inventories, verified routing, the shim checks and an exclusive shared lock. These are requirements for a future hardware session.

Every launch (`launch.py`, mode `gpu`): refuse outside the GPU slot, off AC or at 60 C and above; take the shared
lock non-blocking (opened read-only, never created) and release it after the launch; bwrap exposes only
`/dev/dri/renderD128` (plus read-only `/sys` and `/run/udev` for device discovery); private environment and
`LD_DEBUG` routing check as in shim mode; inventory re-verified before and after; stop at 75 C, off AC or at the
slot end; `journalctl -k` compared before and after. `runner.py` stops the campaign at the first new GPU kernel
line, guard stop, routing failure or tree change.

Order (one process at a time, about 1 min of GPU work, under 6 min wall time with cooling waits):
1. glmatrix `--scene copies,queries_sync`: stock, then cand.
2. glmatrix, all 37 scenes: stock, then cand (`runner.py glmatrix gpu`).
3. piglit, 14 tests: stock, then cand (`runner.py piglit gpu`), one process per test.

Expected: stock equals the installed driver scene by scene (status and image hash; `stock_vs_installed` against
summit/graphics' 09:08 and 09:16 runs), including its 7 failures (copies, queries_sync, varyings_16, varyings_24,
stencil_export, polygon_line, depth_clamp). cand passes copies and queries_sync without the "no proven native
descriptor encoding" / "dropping work" messages, and matches stock in every other scene. On cand the
arb_clear_buffer_object and arb_query_buffer_object tests should pass where stock fails.
