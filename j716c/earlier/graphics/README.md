# summit/graphics — Apple M5 Max graphics and compatibility lab (2026-12-21)

Owner: graphics worker (Orca task_7461e2bcbc02). Everything here lives under `summit/graphics/`; nothing outside it
was edited, installed or configured. All GPU trials ran offscreen in a bwrap sandbox under the shared
`/run/user/1000/eyelinux-v10.lock`, outside coordinator quiet windows, on AC, below 80 °C.

## Results in one page

1. **Blender 5.2.3 should use its Vulkan backend.** The current `eyelinux-blender` path (OpenGL through Zink) is
   2-5x slower and is about to break (item 2). Blender EEVEE, 48 samples at 960x600, 4 launches per configuration
   (`runs/apps-blenderwarm-20261221-011537`):

   | Configuration | Cold render | Warm render (median of 3) | Warm launch wall | Pixels vs Zink |
   |---|---|---|---|---|
   | `sys:gl-zink` (current launcher) | 3.40 s | 0.635 s (1.43, 0.60, 0.64) | 2.76 s | reference |
   | `sys:vulkan` (installed driver d1c183b) | 2.69 s | 0.308 s | 2.19 s | 405/576k differ, max 5/255 |
   | `d14:vulkan` (eyelinux-vulkan 53d0ae5) | 3.57 s | 0.266 s | 2.23 s | identical to sys:vulkan |
   | `d20:vulkan` (Dec 20 release 6ef90e9) | 2.48 s | 0.284 s | 2.54 s | 5013/576k differ, max 5/255 |

   The deployment candidate reproduces this through its own launcher (`runs/apps-cand-20261221-034206`,
   `runs/apps-blenderwarm2-20261221-034757`, 6 launches each): `eyelinux-gfx blender` cold 2.91 s, warm 0.307-0.311 s
   against 3.46 s and 0.66 s for the current launcher in the same series, and 41 J against 50 J per warm launch
   (SMC power sensor). Its images match the Zink reference within 5 levels (the system driver gives exactly the
   `sys:vulkan` pixels, the patched driver exactly the `d20:vulkan` pixels; `src/lab/pixdiff.py`).

   Interactive editing is where the difference is felt. `src/fixtures/viewport.py` runs the real Blender UI on a
   private headless Weston: same scene, EEVEE MATERIAL preview at 1440x900, 240-frame orbit, each frame a synchronous
   redraw and swap of the whole window (`runs/apps-viewport-20261221-034502`, 3 launches each, 120 Hz output):

   | Viewport | Frames/s | p50 | p99 | Max | Frames over 8.4 ms (median per run) | Shader compile cold / warm |
   |---|---|---|---|---|---|---|
   | `sys:gl-zink` (current) | 140 | 6.99 ms | 9.46 ms | 9.95 ms | 8 of 240 | 2.16 s / 0.19 s |
   | `sys:vulkan` | 236 | 4.11 ms | 5.03 ms | 5.24 ms | 0 | 0.85 s / 0.06 s |
   | `f20:vulkan` (patched Dec 20) | 249 | 4.03 ms | 5.00 ms | 5.27 ms | 0 | 0.83-1.88 s / 0.06 s |

   With the output uncapped at 1000 Hz the picture is the same (141, 258 and 213 fps;
   `runs/apps-viewportfast-20261221-034626`). On a 120 Hz panel Zink misses the frame deadline 8 times per orbit;
   Vulkan never does and has half the latency per frame.

   Each configuration renders exactly the same pixels on every launch in background mode (pixel digests are
   constant; PNG file hashes differ only by metadata); for the interactive viewport see item 6. No driver refusal,
   Mesa error or GPU kernel message occurred in any Vulkan launch. Native GL cannot replace either path: EEVEE is
   blank on the installed GL driver and incomplete on Dec 20 (3408 draws refused as "varyings outside the colour
   shape", 48 "fragment writes stencil"; `notes/upstream-research.md` shows these M5 gates are unchanged through
   `aurora-wip`).

2. **The Dec 20 Vulkan driver crashes every Zink client that hits one NIR pattern, and this lab fixed it.**
   The signed alarm-aurora release `testing-20261221.5` (mesa/vulkan-aurora 27.0.0_devel 6ef90e9) makes Blender
   EEVEE through Zink die with SIGSEGV (5 of 5 variants: background compiles off, shader objects off, lazy
   descriptors, sync). Once that release is installed system-wide, the current `eyelinux-blender` launcher crashes.
   - Crossed stacks localized the fault to the Vulkan driver: GL 26.3 on Vulkan 27.0 crashes, GL 27.0 on Vulkan 26.3
     works (`runs/apps-zinkcross-*`).
   - `bin/crashtrace.so` (gdb cannot attach on this CPU) gave the same PC in every case:
     `libvulkan_aurora.so+0x6c7f8c`, a NULL load inside `agx_extract_nir_src`/`agx_emit_extract`, called from shader
     emission on the GL thread (`runs/apps-debug-zinkbisect-*`).
   - `AGX_MESA_DEBUG=shaders` with line-buffered stdout captured the failing shader
     (`runs/apps-debug-nirdump-*/000-*/crash-shader.nir.txt`): a 32x32 compute shader where late NIR passes left
     swizzling vector moves (`con 32x2 %600 = mov %598.yz`, then `vec3 %599, %600.x, %600.y`). `agx_emit_alu`
     emitted every `mov` as a scalar move, so the 2-component result was never registered and the next extract read
     a missing vector. `HK_FS2CS=0` does not help. Full write-up for an upstream report: `notes/zink-crash.md`.
   - Fix: `src/patches/0001-agx-emit-swizzling-vector-movs-as-collects.patch` (21 lines) builds the vector from its
     channels with `agx_emit_collect_to`, the same path the `vecN` case uses.
   - Private build: `bin/sys/vulkan-aurora-6ef90e9-agxmov/usr/lib/libvulkan_aurora.so`
     (sha256 `b89770ec835d2634420ac28203b3c105af4ca8e2b488df3709a4336cfe4b4e51`), built with the release's compiler
     (GCC 16.1.1 20260430, Arch makepkg flags), linking the same libraries as the release except the installed
     libdisplay-info 0.3 (so no private library is needed).
   - Validation (`f20` = patched build with the Dec 20 GL stack, `g26f20` = installed GL on the patched build):
     - Blender through Zink, the configuration that always crashed, renders on both stacks (`runs/apps-zinkfix-*`,
       `runs/apps-cand-*`: 2 of 2 launches, within 5 levels of the reference).
     - No regression against the unpatched release where the release works: Godot Forward+, Mobile and
       Compatibility-through-Zink give bit-identical images on `f20` and `d20` at the same frame rates
       (`runs/apps-godotf20-20261221-034319`, table below); Blender Vulkan gives exactly the `d20` pixels; the
       64-material pipeline study (`runs/studio-full-20261221-034724`) finds 0 materials with different colour or
       depth and the same compile cost (cold create 343 ms against 338 ms, warm 26 against 24 ms, first draw 54 ms).
   - Side finding: Blender through Zink on the Dec 20 stack works with the fix but is 3x slower warm than through
     today's Zink (2.05 s against 0.66 s), one more reason to move Blender to Vulkan before that update.

   | Godot 4.6.3, 1200 frames at 1440x900, 2 launches | fps cold / warm | p99 | Image |
   |---|---|---|---|
   | Forward+ `f20` / `d20` / `sys` | 1287/1335, 1302/1336, 1317/1308 | 0.80, 0.80, 0.81 ms | identical (97b85cca) |
   | Mobile `f20` / `d20` | 883/876, 882/887 | 1.40, 1.30 ms | identical (4c5af99f) |
   | Compatibility through Zink `f20` / `sys` | 852/864, 485/486 | 1.35, 2.37 ms (max 1.68, 6.12) | identical (d3845779) |

3. **Zink itself got much faster in Dec 20** for Godot: GL Compatibility through Zink runs at 852-864 fps on the
   Dec 20 stack against 485-486 installed (table above; the earlier pilot gave 899 against 460). Native GL
   Compatibility works on both (523 and 564 fps, `runs/apps-pilot-20261221-005350`).

4. **Dec 20 adds 18 Vulkan extensions** over the installed driver (186 to 204), including ray tracing pipelines,
   fragment shader barycentrics, 64-bit atomics and conservative rasterization (`runs/probe-20261221-004947`).

5. **x86 translation: Box64 breaks x86 memory ordering by default, and hardware TSO fixes it cheaply.**
   The kernel's `PR_SET_MEM_MODEL` (Apple TSO bit) works per process (`bin/tso-probe`), is inherited by threads and
   `fork`, and is reset by `exec` (`bin/tso-exec` cannot hand it to a child). The Proton build's FEX already requests
   it (`TryEnableHardwareTSO`). Box64 does not, neither the installed b1a1667 nor upstream b954f7d (Dec 20), which
   only has software barriers (`BOX64_DYNAREC_STRONGMEM`, default 0). `bin/tso-preload.so` requests TSO from a
   constructor inside the Box64 process (and again after Box64 re-executes itself). Evidence in `runs/x86-tso/`:

   | Box64 mode | x86 message-passing litmus (`bin/x86/mp`, 200M rounds, 3 runs) | Contended wall | Uncontended loop (`bin/x86/st`, 400M) |
   |---|---|---|---|
   | default (STRONGMEM=0) | **59-88 million forbidden reorderings** (16-28% of samples) | 0.76 s | 0.322 s |
   | STRONGMEM=1 | 0 | 10.8 s | 0.314 s |
   | STRONGMEM=2 | 0 | 9.5 s | 0.327 s |
   | hardware TSO (`tso-preload.so`) | 0 | 7.8 s | 0.332 s |

   The litmus test is an x86-64 static binary assembled here (`src/x86/mp.S`, `src/x86/mkelf.py`): one process
   stores data then flag, the other loads flag then data, and x86-TSO forbids seeing the new flag with old data.
   Hardware TSO makes Box64 correct, costs nothing measurable on uncontended code, and is 18-28% faster than the
   software modes in the worst case of two cores writing the same cache lines. Candidate wrapper:
   `bin/eyelinux-x64-tso` (same as `eyelinux-x64` plus the preload; pinned hashes; delete to roll back).
   Not yet measured on real x86 applications.

6. **Blender's Vulkan viewport keeps a trace of startup timing inside EEVEE; the drivers are not involved.**
   Background renders are pixel-identical on every launch, and so is the viewport whenever EEVEE's shaders are ready
   at the first frame: 7 of 7 such launches on the installed driver and 6 of 6 on the patched one gave one image each,
   at 120 Hz, 1000 Hz and after a 3 s pause. When EEVEE still compiles while frames are drawn (first launch, or the
   driver cache disabled), the converged viewport ends in one of a few states and keeps it for the whole session:
   unchanged by 2-3 s of idle time and a fresh accumulation, no compile job running at the screenshot
   (`runs/apps-vsettle-*`, `runs/apps-vnocache-*`, `runs/apps-vresettle-*`; tables by `src/lab/vdet.py`). The
   differences are zero-mean speckle on the glossy spheres (5.7-6.3% of pixels, 3.9k-6.2k of them by more than 2
   levels, max 19-88 of 255; `runs/vdiff/sys-cold-vs-warm.png`), and the most common shift is the same on both
   drivers (73.5k pixels, 3936 over 2 levels, max 19). The deciding test (`runs/apps-vreset-20261221-063727`, driver
   cache disabled so that every launch compiles): restarting the viewport engine after compilation (SOLID shading
   and back, same compiled shaders) gives one image in 5 of 5 launches on each driver, although the images before the
   restart fell into two states on each. The variation therefore lives in EEVEE's per-viewport sampling and temporal
   history, not in compiled shaders or in the Vulkan driver. GL through Zink gives one image in all 6 launches. For a
   user it is a faint noise pattern on reflections that differs between sessions; image tests of the viewport
   should compare warm starts or images taken after an engine restart.

## Deployment candidate (not installed)

`bin/eyelinux-gfx` (Python standard library only) chooses a qualified render path per application, for this account
only. Nothing changes until the user chooses, and every step is reversible:

```
eyelinux-gfx paths                         list the qualified paths, their measurements, what verifies, the choices
eyelinux-gfx select blender vulkan         remember a path (blender: zink | vulkan | vulkan-f20; godot: system | f20)
eyelinux-gfx select blender --undo         previous choice;  --clear: no choice, the app starts exactly as before
eyelinux-gfx run [--path P] [--dry-run] blender [ARGS]   start through the chosen path (or P, for one launch)
eyelinux-gfx install [--prefix BASE]       user-only copy, BASE/bin link, menu entry "Blender 5.2 LTS (chosen renderer)"
eyelinux-gfx verify [--prefix BASE]        the checks of summit/gfx_check.py, changing nothing
eyelinux-gfx uninstall [--prefix BASE] [--purge]   checked removal of what install made (--purge: also the choices)
eyelinux-gfx blender [--driver system|f20] ARGS / vulkan [--driver f20] -- CMD / --check   (direct profiles)
```

- `zink` and `system` start the existing `eyelinux-blender` / `eyelinux-godot` unchanged. `vulkan` reuses the
  pinned `blender_launch.prepare(..., zink=False)` from `parity-blender-5.2.3`, adds `--gpu-backend vulkan` unless
  the user passes one, and removes the Zink variables. `vulkan-f20` and Godot `f20` set `VK_DRIVER_FILES` to the
  patched build only while its hash, `verified.json`, the kernel release and the host loader and libdrm hashes still
  match; a choice that no longer verifies falls back to the existing launcher with a message.
- Choices live in `~/.config/eyelinux/gfx-select.json` (mode 600; refused if another account could write it; `run`
  then ignores it).
- Install and removal, hardened for promotion (coordinator msg_b67903106a34). `install` writes only the fixed layout
  that `summit/gfx_check.py` checks (tag `graphics-6ef90e9-agxmov`, link `BASE/bin/eyelinux-gfx` ->
  `BASE/share/eyelinux/graphics-6ef90e9-agxmov/eyelinux-gfx`, exactly 7 files), with BASE = `~/.local` unless
  `--prefix` is given. It reaches every path from BASE one folder at a time without following symbolic links, never
  replaces anything, writes the manifest first and records every write by device and inode, so a failure or
  SIGINT/SIGTERM/SIGHUP removes exactly those writes and nothing else. `uninstall` checks everything before removing
  anything: the manifest must be a plain file of this account with one link, not writable by others, at most 64 KiB,
  with only the keys tag, link, files and dirs, the exact tag and link pair, exactly the 7 canonical files, the pinned
  driver hash, and only folders from the 4 that install may create; no path may pass through a symbolic link. If any
  check fails it exits 1 and changes nothing. Otherwise it removes files whose hash, owner and single link count are
  unchanged and that are still the checked inode, the command link only if it still points at the installed launcher,
  the installed folders if empty, and folders install created if empty. Changed or extra items stay and are listed
  (exit 3), together with the manifest, so uninstall can be run again once the user has decided. Exit 0 means
  everything was removed. `EYELINUX_GFX_FAULT=N[:TERM]` (tests only) makes install fail, or receive SIGTERM, after its
  Nth write.
- To deploy: `summit/graphics/bin/eyelinux-gfx install`, then `python3 -I summit/gfx_check.py` (or
  `eyelinux-gfx verify`), then `eyelinux-gfx select blender vulkan`. The existing `eyelinux-blender`, its menu entry
  and the packages stay unchanged. To roll back: `eyelinux-gfx select blender --clear` (Blender starts exactly as
  before), then `eyelinux-gfx uninstall --purge`.
- Recommended: `eyelinux-gfx select blender vulkan` (system driver, no private binary, keeps working after the
  Dec 20 system update). `vulkan-f20` gives the same speed with a faster cold start (2.51 against 2.91 s) and the
  newer driver's extensions. The first launch after switching is a cold start, because Blender's Vulkan shader cache
  is separate from the Zink one.
- Tests, in disposable places only:
  - `src/lab/instest.sh`: 85 checks in prefixes under `runs/`, inside bwrap with all of /home read-only except the
    test folder. They cover a clean cycle accepted by `summit/gfx_check.py`, 25 broken manifests (truncated, list,
    empty, not UTF-8, wrong tag or link, foreign or missing files, wrong driver hash, bad hashes and folders, unknown or
    missing keys, symbolic link, hard link, group-writable, oversized, FIFO, folder, missing), symbolic links at five
    levels and at the prefix, an edited README and menu entry, a re-pointed or replaced command link, extra files and
    folders, installed files replaced by a symbolic link or hard-linked, a fault and SIGTERM after every write (also
    with existing folders), refusals and --purge. 85/85 pass, and the real account is unchanged
    (`runs/instest-20261221-071254/log.txt`).
  - `src/lab/seltest.sh`: 25 checks of choose, run, undo, clear, install and uninstall in a scratch home without a
    GPU device. 25/25 pass (`runs/seltest-20261221-071310/log.txt`).
  - On the GPU (`runs/apps-gfxsel-20261221-063706`), `eyelinux-gfx run --path P blender` started all three paths
    correctly. zink mapped the installed libgallium and Vulkan driver, vulkan mapped the system driver and
    vulkan-f20 the patched one. They rendered pixels bit-identical to `sys:gl-zink`, `sys:vulkan` and `d20:vulkan`
    (cold renders 3.33, 2.56 and 2.40 s). The direct profile passed 12 of 12 launches (`gfxblender`).
  - Launcher sha256 at this report: `ae6f450b4cd996cbf1f5be711804a2a77a5ecb00d7d4e392a2554fb5c81f4fa2`.
- `bin/eyelinux-x64-tso`: x86-64 programs through Box64 with hardware TSO (item 5); delete to roll back.

## Tooling (reusable)

| Path | Purpose |
|---|---|
| `src/lab/gfx.py` | Harness core: driver profiles (`sys`, `d14`, `d20`, `f20`, crossed `g26v20`/`g20v26`/`g26f20`, `+zink`), bwrap sandbox (no network, tmpfs home, only the render node), private headless Weston/Xwayland, shared GPU lock with cool-down outside the lock, coordinator quiet windows (`notes/quiet.json`), 10 Hz power/temperature/GPU-busy sampling, per-client GPU engine time from DRM fdinfo, mapped-library verification, kernel-log diff, Mesa message classification, CPU-only `soft` mode (lavapipe, Weston pixman, no lock) for logic checks |
| `src/lab/apps.py` | Godot 4.6.3 and Blender 5.2.3 campaigns: `pilot`, `series NAME REPS CFG...`, `debug NAME CFG...` (crashtrace). Configs `APP:DRIVER:PATH[+ENV=VAL][+LAB_...]`; apps `godot`, `blender`, `blenderui` (interactive viewport), `gfxblender` and `gfxsel` (the launcher and the selector themselves); harness parameters `LAB_HZ`, `LAB_FRAMES`, `LAB_MODE`, `LAB_SETTLE`, `LAB_RESET`, `LAB_SIZE`, `LAB_SOFT` |
| `src/fixtures/viewport.py` | Blender editor workload: EEVEE viewport, shader-compile latency, per-frame draw+swap times, converged screenshot; optional settle and engine restart with digests before and after |
| `src/lab/summary.py` | Cold/warm summaries of campaigns (`summary.py runs/apps-*`) |
| `src/lab/pixdiff.py` | Pixel comparison of every configuration's images against a reference configuration, with self-consistency |
| `src/lab/vdet.py` | Viewport determinism table: images per launch against compile time and frames drawn during compilation |
| `src/lab/studio.py`, `src/lab/studiosum.py` | Pipeline compile and first-draw cost (64 materials; nocache/cold/warm disk cache) per driver, and its medians, determinism and per-material colour/depth comparison |
| `src/lab/seltest.sh`, `src/lab/seltest.py` | Sandboxed functional test of the selector's choose/run/install/uninstall cycle |
| `src/lab/instest.sh`, `src/lab/instest.py` | Installer hardening tests in disposable prefixes (broken manifests, symbolic links, edits, faults at every write) |
| `src/lab/slot-0342.sh`, `src/lab/slot-0637.sh` | GPU slot plans with deadlines (the record of what ran in each coordinator slot) |
| `src/lab/probe.py`, `src/vkprobe.c` | Vulkan device, extension and feature diff per profile |
| `src/lab/png.py` | Stdlib PNG reader and pixel comparison |
| `src/crashtrace.c` → `bin/crashtrace.so` | LD_PRELOAD crash reporter (pc/lr/registers/unwind with library offsets); `CRASHTRACE_LINEBUF=1` keeps stdout dumps |
| `src/signed.py` | Fetch and verify alarm-aurora signed packages (pinned key) into `bin/sys/` |
| `src/archpkg.py` | Fetch and verify Arch Linux ARM packages (system keyring) into `bin/sys/` |
| `src/build/stage.py` | Stage a pinned build environment (clang/LLVM 23.1.7, libclc, SPIRV-LLVM-Translator, Meson 1.12.1) as copy-on-write copies, verified against the earlier lab's pins |
| `src/build/mesafix.py` | Sandboxed two-stage Mesa build of the Borealis driver from a pinned commit plus `src/patches`, 3 jobs at nice 15, paused during quiet windows, off AC or above 80 °C |
| `src/tso-probe.c`, `src/tso-exec.c`, `src/tso-preload.c` | Hardware TSO probe, exec-inheritance test, and the in-process TSO preload for translators |
| `src/x86/mp.S`, `src/x86/st.S`, `src/x86/mkelf.py` | x86-64 litmus and loop tests without a cross toolchain (llvm-mc + a minimal ELF writer) |

## Reproduce

```
python3 -I -B src/lab/gfx.py check
python3 -I -B src/lab/apps.py series blenderwarm 4 blender:sys:gl-zink blender:sys:vulkan blender:d14:vulkan blender:d20:vulkan
python3 -I -B src/lab/apps.py debug zinkbisect blender:g26v20:gl-zink "blender:g26v20:gl-zink+ZINK_DEBUG=nobgc"
python3 -I -B src/lab/apps.py debug nirdump "blender:g26v20:gl-zink+ZINK_DEBUG=nobgc+AGX_MESA_DEBUG=shaders+CRASHTRACE_LINEBUF=1"
python3 -I -B src/lab/apps.py series zinkfix 1 blender:g26f20:gl-zink
python3 -I -B src/lab/apps.py series viewport 3 blenderui:sys:gl-zink blenderui:sys:vulkan blenderui:f20:vulkan
python3 -I -B src/lab/apps.py series vnocache 3 blenderui:sys:vulkan+MESA_SHADER_CACHE_DISABLE=true
python3 -I -B src/lab/summary.py runs/apps-blenderwarm-*      # also pixdiff.py blender:sys:gl-zink RUNS..., vdet.py RUNS...
src/lab/seltest.sh                                            # selector, no GPU
src/lab/instest.sh                                            # installer hardening, disposable prefixes, no GPU
# rebuild the patched driver (about 3 + 3 minutes of compiling at 3 jobs)
python3 -I -B src/build/stage.py && python3 -I -B src/build/mesafix.py config && python3 -I -B src/build/mesafix.py tools \
  && python3 -I -B src/build/mesafix.py config2 && python3 -I -B src/build/mesafix.py driver
```

Inputs: signed packages in `bin/sys/*/verified.json` (alarm-aurora key `A33623FB…19B20F7`, Arch Linux ARM key
`68B3537F…2BDBE6A6`), source `dist/mesa` (aurora-silicon/mesa, MIT) at `6ef90e9804236a94800b40cb21bde70a5c65434f`,
worktree `dist/mesa-fix` = that commit + `src/patches`. Applications: Blender 5.2.3 and Godot 4.6.3 already installed
by the parity lab (hashes pinned in `src/lab/apps.py`).

## Boundaries

- No installs, no system or user configuration changes, no privilege escalation, no network publication.
  Downloads were limited to signed packages and public GitHub metadata/source.
- Trials run in bwrap with a fresh home per configuration, no network, no access to user data; only
  `/dev/dri/renderD128` is exposed. No games or apps with saves were run. The selector's tests ran against a scratch home
  and the installer's tests in disposable prefixes, both in bwrap with the real home read-only; no live installation
  was made.
- GPU trials took the shared lock, respected coordinator windows and stopped at the first new GPU kernel message
  (none occurred in any trial; the 22 kernel lines present are from boot).
- Builds: nice 15, idle I/O class, 3 jobs, paused automatically during quiet windows; die temperature peaked at
  71 °C.

## Pending and open items

- The patch should go upstream (Aurora's contributor policy in `dist/mesa-fix/CLAUDE.md` applies); this lab did not
  publish anything. Upstream `aurora-wip` at 5c1919ef6b2 (Dec 21 02:10) still emits every `mov` with `UNOP(mov, mov)`.
- Box64 hardware TSO: measure `bin/eyelinux-x64-tso` against `eyelinux-x64` on real multithreaded x86-64 programs;
  the change belongs upstream in Box64 itself (a `prctl(PR_SET_MEM_MODEL, 1)` at startup when the kernel offers it).
- Blender through Zink on the Dec 20 stack is 3x slower warm than today's Zink (item 2); not investigated, since the
  recommendation moves Blender off Zink.
- Two helper deliverables were interrupted by the usage limit and are incomplete: `src/glmatrix/glmatrix.c`
  (GL coverage matrix) and the frame-pacing layer (`src/pace/`, empty). The viewport workload measures frame pacing
  directly instead.

## Provenance and licenses

- Mesa source: aurora-silicon/mesa (MIT), local clone `dist/mesa`, pinned at 6ef90e9804236a94800b40cb21bde70a5c65434f;
  the release binaries come from the signed alarm-aurora `testing-20261221.5` packages (`src/signed.py`, pinned key).
- The patch in `src/patches/` was written here against `src/aurora/compiler/agx_compile.c` (MIT, same license) and
  is unpublished.
- Build environment: Arch Linux ARM packages (clang/LLVM 23.1.7, libclc, SPIRV-LLVM-Translator, SPIR-V headers,
  Mako, MarkupSafe, PLY, Meson 1.12.1, ninja 1.13.2) reused from the earlier lab after re-verifying its pins
  (`dist/build/provenance.json`), plus wayland-protocols 1.50 fetched and verified here (`src/archpkg.py`).
- Build and sandbox recipes adapt `parity/src/next-build.py` and the parity lab's sandbox conventions (same project).
  The Godot/Blender fixtures `src/fixtures/scene.gd`, `ev.py` and `ui.py` are copies of the parity lab's fixtures with
  the output path changed to `$HOME`; `viewport.py` is new.
- Box64 (MIT): the installed b1a1667 was used unchanged; upstream b954f7d (`dist/box64-upstream`, shallow clone) was
  only searched. Blender 5.2.3 (GPL) and Godot 4.6.3 (MIT) are the installed parity copies, unmodified.
- Upstream research with file and line references: `notes/upstream-research.md` (written by a helper agent working
  read-only on `dist/mesa`).
