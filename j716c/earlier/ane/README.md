# summit/ane: Apple Neural Engine, device side (J716c, M5 Max)

Scope: the host driver ABI, firmware and kernel compatibility, offline
diagnostics and packaging. ML, models, Qwen and performance belong to the
coordinator. No step here opens `/dev/accel`, submits work, loads firmware,
touches drivers or changes the live system.

## State of this board (read-only, 2026-12-21)

| Item | Value |
|---|---|
| Board / SoC / ANE | J716c / T6050 / H17, HWX subtype 9, chip family 17 |
| Kernel | 7.3.0-1-58-ARCH (Aurora build 58), 16 KiB pages |
| Driver | `ane_t6021` plus `ane_h16_{program,preload,hwx,load}`, `ane_fw_pages` |
| DRM / ABI | `ane` 3.2.0, accel ABI v3 |
| Node | `/dev/accel/accel0`, 261:0, `crw-rw-rw-` root:render (any local user) |
| Firmware | iBoot-preloaded 27.2 26B123, TEXT sha256 `9f3cc82b…c719` = build-58 pin |
| Stage | `probe`, runtime `suspended`, `wedged` 0, 0 jobs, 0 busy ns this boot |
| Kernel log | hand-off verified, "raw-boot evidence and cold child power verified; no writes" |

The engine has never been brought up on this board this boot. The first
H16_LOAD or EXEC runs the lazy firmware bring-up. `open()` and GET_CAPS do not.

## Findings

1. **Firmware bring-up is lazy and is triggered by LOAD, not open.** In build-58
   `ane_h16_accel.c`, `ane_h16_load_ioctl()` admits the request
   (`ane_h16_load_admit()`, which wakes the session) *before* it copies the
   sections or parses the HWX. A malformed program therefore still boots the
   firmware first. An offline check is the only side-effect-free dry run.
2. **The node is world read/write (0666).** Any local process can trigger the
   first firmware bring-up. This is upstream policy, not a local change.
3. **Firmware pin hazard.** Build 58 pins 27.0 26A428 and 27.2 26B123/26B8125.
   Upstream main adds 27.3 26C5035r. If iBoot preloads a 27.3 firmware after a
   macOS update, build 58 refuses the ANE. It fails safe: the ANE is unavailable,
   and nothing else breaks.
4. **A different T6050 board now has public execution evidence.** The
   [December 21 Vane report](https://github.com/aurora-silicon/vane/pull/216)
   covers a J775c Mac Studio on a different kernel. See the
   [workload comparison](../system/video-review/README.md) and the
   [build 58 ABI review](../system/accelerator/README.md). Aurora hardware
   validation still marks the J716c ANE as untested. J714s is "bound".
   An earlier run on the same kernel source used J704 (M5, T8142,
   same H17 subtype 9, same kernel source
   84734bd09c79 and firmware 27.2 26B123): 20 calls of `binary_add` were
   bit-exact, with a median of 0.132 ms, a return to suspended and no kernel
   errors.
5. **Host ABI agrees end to end.** There are 34 of 34 checks between the
   build-58 uapi (compiled with gcc), the main uapi, vane's Go runtime (base and
   extended structs) and the kernel selftests (`ane-run.py`, `h16-run.py`).
   vane's GET_CAPS falls back correctly on 3.2 (size 32 < 40).
6. **The LOAD section builders are byte-exact.** The kernel's
   `h16-sections.py` (build 58) and vane's Go `BuildSectionsFromHWX` reproduce
   all four sections of the kernel-pinned fixtures byte for byte. The fixtures
   are H16G add128 (HWX sha256 pin matched) and the H17 MobileNet skeleton
   (subtype 9, 8,585,216 bytes).
7. **vane Go host runtime tests pass offline in the sandbox:** 391 pass,
   0 fail, 1 skip (it needs the compiler binary). The tests ran with no
   network and no `/dev/accel`.

## Kernel and firmware compatibility (T6050)

| | build 58 (booted) | build 71 (staged, not booted) | upstream main 072cb474 |
|---|---|---|---|
| Driver source | 84734bd09c79 | e5ad5200035c | 072cb474d8de |
| DRM `ane` version | 3.2.0 | not read (binary only) | 3.4.0 |
| T6050 firmware accepted | 27.0 26A428, 27.2 26B123, 27.2 26B8125 | adds **27.3 26C5035r** | adds 27.3 26C5035r |
| ANE compatibles | 14 (t6050 and t8142 among them) | adds t8152 | adds t8152 (15 in source) |
| ABI vs 58 | - | not compared | GET_CAPS, H16_LOAD and EXEC_SYNC grow (new ioctl numbers); adds EXEC_TIMELINE and SURFACE_CREATE |

- Build 71 facts come from strings and symbols in `ane_t6021.ko`, extracted
  offline from the staged package. The symbols are `ane_t6050_platform_26c5035`
  and `ane_t6050_text_pin_26c5035`. The
  build-71 module hashes are in `evidence/compat.json`.
- The 27.3 pin is a whole-TEXT SHA-256 measured on a **K114c**, not a J716c.
  Upstream notes that the loader fills a board table into TEXT, which is why
  the J714s and J716c TEXT differ on 27.0. A J716c running 27.3 may therefore
  still be refused by build 71 or main, until a J716c 27.3 TEXT hash is
  pinned. This fails safe: the ANE stays unavailable.
- The J716c 27.2 preload geometry in the driver (TEXT 0xbc000, DATA 0x2b0000)
  matches the live reserved-memory nodes (752 KiB and 2752 KiB).
- Old binaries keep working: a 3.2 client on a 3.4 kernel uses the unchanged
  ioctl numbers. A main-built client must check GET_CAPS `size` and keep
  `bank_count`/`bank_idx` at zero on 3.2. vane already does this.
- Full ioctl and struct table: `docs/ABI.md`, generated by
  `tools/abi_table.py` from the gcc-compiled layouts in `evidence/abi/`.

## Offline diagnostics (deliverable 1)

| Tool | What it does | Device access |
|---|---|---|
| `tools/preflight.py` | Board, kernel, module hashes, DT preload nodes, software-only sysfs state, firmware code pin from this boot's log, DRM version, node mode, holders (by char-device identity plus fdinfo `drm-client-id`), ANE warnings and AC. Exit 0 means ready, 1 means a check failed, 2 means wrong or unreadable machine. | stat/access only; refuses to open `/dev` paths |
| `tools/compat_scan.py` | Hashes, accepted firmware builds, board symbols and compatibles of any `accel/ane` module directory or package extraction | none |
| `tools/abi_dump.py` | Compiles a given `ane_accel.h` with gcc and dumps struct sizes, offsets, ioctl numbers and macros | none |
| `tools/abi_table.py` | Renders two dumps as `docs/ABI.md` | none |
| `tools/abi_crosscheck.py` | Compares vane Go and kernel selftest layouts against the dumps (34/34) | none |
| `tools/fixtures.py` | Rebuilds the kernel-pinned HWX fixtures and checks the LOAD section builder output byte for byte | none |

Latest preflight result (`evidence/preflight-*.json`): state `pre-bring-up`,
failures none, ready for owner stage Q1, DRM 3.2.0, no visible holders.

## Packaging

`packaging/make_bundle.sh` produces `dist/ane-devtools-0.1.0/` and a
reproducible tarball. Two runs give the same sha256, recorded in
`dist/ane-devtools-0.1.0.tar.gz.sha256`. The bundle holds four commands
(`ane-preflight`, `ane-compat-scan`, `ane-abi-dump`, `ane-abi-table`), both
uapi headers, the docs, `LICENSES.md` and a `MANIFEST.sha256`.

- `install.sh` installs per user into `~/.local/lib/ane-devtools`, with
  symlinks in `~/.local/bin`. It is a dry run unless given `--apply`. It refuses
  to run as root, refuses a bundle that fails its manifest, and refuses a
  prefix that is not an ane-devtools install.
- `verify.sh` checks the manifest. `remove.sh` deletes only the prefix and the
  symlinks that point into it, and is also a dry run unless given `--apply`.
- `packaging/test_bundle.sh` passed 14/14 in the sandbox with a throwaway HOME
  (`evidence/bundle-test.log`). It covered install, verify, tamper detection,
  refusal cases and remove. Nothing was installed on the live system.
  Deployment is the coordinator's call.

## Reproduce (all offline)

    nice -n 19 python3 -I -B tools/preflight.py --json evidence/preflight-$(date +%Y%m%dT%H%M%S).json
    python3 -I tools/abi_table.py evidence/abi/uapi-58.json evidence/abi/uapi-main.json > docs/ABI.md
    python3 -I tools/compat_scan.py build58=/usr/lib/modules/7.3.0-1-58-ARCH/kernel/drivers/accel/ane \
        build71=work/pkg71/usr/lib/modules/7.3.0-1-71-ARCH/kernel/drivers/accel/ane > evidence/compat.json
    sh packaging/make_bundle.sh && tools/sandbox.sh sh "$PWD/packaging/test_bundle.sh" "$PWD"

`tools/sandbox.sh` runs commands under bwrap with no network, sysfs hidden,
no `/dev/accel`, a read-only root, nice 19, on CPUs 9-11.

## Opt-in qualification path for this board (owner-run, never run here)

`qualify/` holds a staged kit: Q0 is the offline preflight and package check.
Q1 is open, VERSION and GET_CAPS, which starts no firmware per the build-58
source. Q2 is the first LOAD and EXECUTE of a pinned H17 package through the
kernel's own sha256-pinned `ane-run.py`. Q3 is 20 runs, then a return to
runtime-suspended. Every live stage needs `--owner-opt-in`, and Q2/Q3 also
need `--allow-first-bringup`. The kit stops at the first warning, error,
timeout, wedge or mismatch, and never retries; reboot is the rollback. Its
offline self-test passes 20/20 in the sandbox. The Q2 program package (HWX,
inputs, expected output) has to come from the ML side. See `qualify/README.md`.

## Other device work in this directory

- `devices/`: J716c camera, USB and onboard readiness, all metadata-only and
  privacy-preserving. See `devices/README.md`. It contains:
  - `readiness.py`, a stable CLI with `check`, `baseline` and `drift`
    subcommands (schema `device-readiness/1`);
  - the isolated PipeWire/WirePlumber camera lab, 297/297 checks, synthetic
    sources only (139/139 for the 0.1.0 bundle's copy);
  - `m2m-rule/`, an exact-name WirePlumber rule for the Apple m2m engines
    with a per-user preflight/install/verify/undo tool (no overwrite, no
    restart, 22/22 tests); it supersedes the published prefix rule;
  - a reversible Chromium PipeWire-camera opt-in;
  - the WirePlumber m2m prefix rule (as published in 0.1.0; do not deploy it,
    use `m2m-rule/`).

  It is packaged separately as `dist/device-readiness-0.1.0.tar.gz`
  (sha256 `8bf8104e363079608e2c382ef549d8270075311b065b17e116249e5ce2e4ce41`,
  reproducible; the bundle test passes 19/19). ane-devtools is unchanged.
- `hostcheck/`: a userspace port of the build-58 HWX validator, **paused** at
  the coordinator's request. Only the shim headers exist; it is not built or
  used.

## Hard limitations

- Nothing here has executed on the ANE. All evidence is offline or read-only.
  Whether the J716c's first firmware bring-up succeeds is unknown until the
  owner runs the opt-in kit in `qualify/`.
- Holder detection sees only this user's processes without privilege.
- Build 71's DRM minor version was not measured (it is binary only and was not
  disassembled). The ABI table compares build 58 with main.
- The 27.3 firmware is unpinned for the J716c board (see above).
- `/dev/accel/accel0` is 0666, so other local software could bring the engine
  up at any time. The preflight records the state at the moment it runs.

## Rollback

Nothing in this directory changes the system. To undo: delete
`summit/ane/work`, `dist` and `dl` (the downloaded toolchains). If the bundle
was installed per user, run `remove.sh --apply`. A reboot always returns the
ANE to the `probe` stage. The driver keeps no persistent state.

## Licenses and attribution of reused upstreams (cloned read-only under `upstream/`)

| Project | Commit | License |
|---|---|---|
| aurora-silicon/linux, `drivers/accel/ane` | 84734bd09c79 (build 58), 072cb474d8de (main) | Dual MIT/GPL (`MODULE_LICENSE`), files `GPL-2.0-only OR MIT` |
| same, `include/uapi/drm/ane_accel.h` | both | (GPL-2.0-only WITH Linux-syscall-note) OR MIT, Copyright 2022 Eileen Yoon |
| same, `tools/testing/selftests/drivers/ane` | both | GPL-2.0-only (h16-sections.py layouts follow libane, MIT, Copyright 2026 Joshua Warren) |
| aurora-silicon/vane | f5eba5db076e | MIT, Copyright (c) 2026 Bartosz Nitka |
| joshuaswarren/omarchy-ane (fork of eiln/ane) | fd2ee22e0ec9 | MIT, Copyright (c) 2022 Eileen Yoon |
| aurora-silicon/aurora-diag | 7b8c1ab2b3f2 | MIT, Copyright (c) 2026 Aurora Silicon |

Only the two uapi headers are redistributed (inside the bundle, unmodified).
vane's Go code was copied into `work/vane-go` for offline tests only and is not
shipped.
