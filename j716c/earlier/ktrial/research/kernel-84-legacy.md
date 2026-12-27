# Build 84 with today's Mesa: a guarded-legacy one-shot trial

Question (coordinator, 2026-12-21 03:50 EST): can build 84 be trialled once, recoverably, while
keeping the installed Mesa (`mesa-aurora 1:26.3.0_devel.202612020256.d1c183b2c39-1`), to reach 84's
display (PRC) and idle improvements? If not, plan a private paired userspace instead.

**Answer (04:30 EST):**
- **The pairing works mechanically.** Explicit coexistence parameters, enforced in two layers, keep
  drm/asahi (today's driver). The UAPI changes are additive. The board differs only by CLKREQ#, and the
  internal display is not hit by 84's cursor-freeze bug.
- **But build 84 lies inside an open, unbisected T6050 hard-reset range on that same drm/asahi path
  (#7199, section 7).** The option is therefore implemented, restricted to the signed 84 package, and
  covered by sandbox tests and a real-world dry run, but it is marked **HOLD**. Do not run it until #7199
  is understood or fixed.
- **79 guarded stays the recommended next supervised trial** (already planned and dry-run).
- See section 8 for the decision and the paths to PRC and idle.

Status: nothing staged on the live system and nothing run there. Build 84 stays on **HOLD** and experimental.
The code was merged into the shared `ktrial/` on 2026-12-21 at 08:19 EST: tool `d6e7c4ad830d…`,
`evidence/merge-d6e7c4ad830d.json`, and the previous tool is archived in `archive/ktrial-01c6c0a72306/`. Build 84's
bundle and plans stay private (`work/next`, bundle on tmpfs).

Tested in the coordinator's slot, 2026-12-21 07:10 to 07:48 EST. All runs were nice 19 on AC, scratch and
bundles were on private tmpfs (`/dev/shm/ktrial-next.Arn2m5`), and shared files were read-only. A snapshot of
the shared `bundles/`, `plans/`, `ktrial/` and `tests/` (path, size and mtime) was identical before and after.
- **Unit tests** (private copy): 45 passed, 1 skipped (`test_real_module_modinfo`: no eye71 bundle in the
  private copy). This includes the coordinator's `test_board58.py` (5), CLKREQ# (2) and legacy GPU (5).
- **Bundle:** `bundle-package 84` gives `aurora/eye84 7.3.0-1-84-ARCH`, 2,176 files,
  `bundle.json` sha256 `e2e2387b47e5…`, and only the `guarded-legacy` loader (`15f7df8e1ae4…`).
  - Signer `E35EC749219B20F7`, `testing-20261221.5`.
  - Its one warning is the known, non-blocking firmware-name row (section 5: `apple/display/adcl.bin` and
    four ProRes names for other SoCs).
- **Plan:** `plans/837aa8dc54a1-guarded-legacy.json` (id `5abada23f1cf…`), made with the live
  `/etc/ilinux/update-v10.json`, read-only. `show` lists the words of section 8, the expected units, the GPU
  binding row and the HOLD note.
- **Dry run, real world: PASSED.**
  - The sequence covered gates (24), install, a repeat install (idempotent), a default start, arm, the trial
    start, verify-boot (planned trial), the start back to default, and rollback to clean.
  - The EFI tree was restored byte-exact; the root tree was restored except for ktrial's journal.
  - Evidence: `work/next/evidence/dry-run-837aa8dc54a1-guarded-legacy-real.json`.
- **Compatibility with 79 and dart1:**
  - The shared `eye79` (guarded) and `eye58d` (guarded, `--allow-local`) bundles verify, plan and dry-run
    PASS with the private code.
  - The private plans equal the shared plans except for `tool_sha256` (private `ee800fae6bf7…`, shared
    `01c6c0a72306…`) and therefore `id`. After the merge every bundle needs a fresh `plan`; nothing else
    changes for them.
- **Power-cut matrix, private code before the combination** (`tests/crash_matrix.py`; new `--bundle` option
  for the real world; kept distinct):
  - Synthetic world, guarded: 367 cases, 0 failures, complete (43 s,
    `work/next/evidence/crash-matrix-synthetic-guarded-private.json`).
  - Real world with eye84 and guarded-legacy, strata sampling, tmpfs: **stopped unfinished** at case 109
    (07:24). The coordinator asked for no redundant matrix on code about to change (msg_9e58a254fad6). The
    install scenario's 9,609 points were recorded and 76 of them cut. There is no verdict and no evidence
    file, because the tool reports failures only at the end. Peak SoC 68.6 °C.
- **Combined code** (the vfat order, the fail-closed raw ESP guard and the experimental opt-in; the tool
  digest is in the merge report):
  - 72 unit tests passed, 1 skipped.
  - Synthetic power-cut matrix: 367 cases, 0 failures, 55 s on tmpfs
    (`work/next/evidence/crash-matrix-synthetic-guarded-combined.json`).
  - `plan bundles/eye84 --policy guarded-legacy` is refused without `--experimental`. With it:
    `plans/eye84-guarded-legacy-combined.json` (id `cdc276afa54e…`). Real-world dry run PASSED
    (`work/next/evidence/dry-run-837aa8dc54a1-guarded-legacy-real-cdc276afa54e.json`). Dry-run evidence is
    now named by plan id, so earlier files are not overwritten.
- **Final code** (one more change: sandbox volumes no longer call the host's `sync()`, live unchanged):
  - Private tool `d3acfef6fe42…`: 73 unit tests passed (1 skipped). Synthetic matrix 367 cases, 0 failures, and 0
    bytes of the run's own storage writes (was 96 MB from btrfs commits charged to the caller of `sync()`). The 884
    exported power-loss states were replayed through `fat.hazards` (`tools/replay_guard.py`): the same states as
    the coordinator's Aura replay, and all 33 broken ones refused. The eye84 plan and dry run PASSED. All files are
    `work/next/evidence/*-final2.json`.
  - Shared tool `d6e7c4ad830d…` after the merge: 73 unit tests passed, none skipped. Build 84's plan for this tool
    is `work/next/plans/eye84-guarded-legacy-shared-d6e7c4ad830d.json` (id `a5b14c2c46c8…`, made by
    `work/next/tools/dry_run_shared.py` with the shared code). It needs `--experimental` to plan, install and arm.
    Its real-world dry run PASSED (`work/next/evidence/dry-run-837aa8dc54a1-guarded-legacy-real-a5b14c2c46c8.json`).

Sources (pinned; each download is in its own folder under `summit/kernel/upstream/`):
- **Package:** `linux-aurora-7.3.0.aurora1-84-aarch64.pkg.tar.xz`, sha256 `2285c4bd7eb1…`, signature
  VALIDSIG `A33623FB…`, unpacked in `pkg-84/root`. The same asset digest is published in
  `testing-20261221.3`, `.4` and `.5` (`releases-0411/`).
- **Kernel source:** `aurora-silicon/linux` at `5d87fa79150a` (84's pin, the merge of #7095), compared
  with `84734bd09c79` (58), `eaa4888ea110` (79, rtb-1 head) and main `9c5282cb6e1a` (98 commits after
  84, `linux-after-84-0401/`).
- **kmod:** v34 `libkmod/libkmod-config.c`, sha256 `ae520a0721aa…` (`kmod-ref-0408/`).
- **Issues:** the upstream issue search of 04:18 EST (`issues-0418/`).

Labels: **Confirmed** (read in code or files), **Likely** (strong inference), **Unknown**.

## 1. Two GPU drivers in 84, one GPU

| Fact | Evidence | Label |
|---|---|---|
| 84 ships both `kernel/drivers/gpu/drm/asahi/aurora.ko` (drm/asahi, today's driver on 58) and `kernel/drivers/gpu/drm/aurora/drm_aurora.ko` (new driver, new UAPI, needs Mesa 27 aurora-agx). 79 and 71 ship drm/asahi only, so their trials are unaffected by anything here. | package module trees | Confirmed |
| This GPU is `compatible = "apple,agx-g17c", "apple,agx-g17s"`. In 84 both modules alias `of:N*T*Capple,agx-g17s` (and `apple,agx-t6050`, `gpu,t6050`), so udev's modalias load pulls in **both**. | `modules.alias`; live `/proc/device-tree/…/gpu@2302600000/compatible` | Confirmed |
| drm/asahi decides with `should_bind_generation(is_g15_plus, aurora_available = cfg!(CONFIG_DRM_AURORA), …, g15_plus_support)`. `0` never binds and `>0` always binds. `-1` (the default) **yields whenever drm_aurora was built**, which is a compile-time fact. On 84 the default therefore leaves the GPU to drm_aurora, even if drm_aurora never loads. | [asahi/driver.rs @84 L185-L241](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/drivers/gpu/drm/asahi/driver.rs#L185-L241) | Confirmed |
| drm_aurora's probe returns `ENODEV` for G15 and later when `drm_aurora.g15_plus_support=0` ("coexistence explicit opt-out"). Once probed it cannot be unbound (`suppress_bind_attrs`, `retain_module`: "the GPU firmware runs until reboot"). | [aurora/driver.rs @84 L435-L470](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/drivers/gpu/drm/aurora/driver.rs#L435-L470) | Confirmed |
| `aurora.ko` depends on `appledrm` (and pmp, sio, dcp-fabric-core, macsmc-hwmon, cpufreq). Nothing depends on `drm_aurora`, so refusing it breaks no other module. | `modules.dep` | Confirmed |

**Consequence for the command line.** Four words, each covering a different failure:

- `aurora.g15_plus_support=1`: without it drm/asahi yields and the GPU stays unbound.
- `module_blacklist=apple_sep,drm_aurora`: the kernel refuses to load drm_aurora at all, so it can never
  bind first and keep its firmware for the whole start. `module_blacklist` is a single string, and a
  later occurrence replaces an earlier one, so the SEP guard and this entry must share one word.
- `modprobe.blacklist=drm_aurora`: libkmod drops drm_aurora when udev resolves the GPU's alias, which
  both modules match. The alias load then inserts `aurora.ko` without meeting an error, and so doesn't
  depend on what the loader does after a refused module. With only the kernel blacklist, drm_aurora's
  insert fails with `-EPERM`. systemd's loader is believed to go on to the next module after that
  (Likely, not verified offline).
- `drm_aurora.g15_plus_support=0`: redundant with both blacklists. It is kept so the intent still holds
  if they are ever dropped.

On the real default Stage 2 the guarded-legacy line is 518 characters (guarded 421, plain 173; ktrial's
limit is 1000). It undoes exactly to the default, and `classify_policy` tells all three policies apart.

## 2. How the parameters reach the modules at boot (pinned)

- **The kernel.** `module_blacklist` is a `core_param` string. `blacklisted()` splits it on commas
  ([kernel/module/main.c @84 L2933-L2952](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/kernel/module/main.c#L2933-L2952)).
  `load_module()` refuses a listed module with "Module %s is blacklisted" and `-EPERM`
  ([L3403-L3407](https://github.com/aurora-silicon/linux/blob/5d87fa79150ac61d161df0f5e2408d04d9a296c8/kernel/module/main.c#L3403-L3407)),
  whoever asks: udev, modprobe or insmod. The kernel does not apply dotted `name.param=` words to
  loadable modules.
- **libkmod.** `kmod_config_parse_kcmdline()` (`libkmod-config.c` L637; it opens `/proc/cmdline` at
  L651) runs while libkmod builds its configuration (L1083). Each `name.param=value` word becomes
  `options name param=value` (`kcmdline_parse_result()`, L610-L633; module names are normalized with
  `underscores()`), and `modprobe.blacklist=` becomes blacklist entries. A word with no dot before its
  `=` (such as `module_blacklist=`) is skipped by its state machine (L700-L760). Each layer therefore
  reads only its own words. systemd-udevd's built-in kmod loader and `modprobe` both use libkmod, so
  the options apply however `aurora.ko` is pulled in.
- **The trial initramfs** built by `ktrial/payload.py` holds only the root-file-system modules. The GPU
  and display modules load after switch-root, from the staged module tree, through udev.
- **verify-boot reads the effect** (private copy, `engine.verify_boot`):
  - hard rows "GPU bound by drm/asahi" (`/sys/bus/platform/devices/2302600000.gpu/driver/module` ->
    `aurora`), "render node on drm/asahi (today's Mesa)" (`renderD128` -> `aurora`) and "module
    drm_aurora withheld";
  - WARN rows "aurora.g15_plus_support in effect" and "internal panel connected".
  On 58 today both links point at module `aurora` (read 04:22 EST).

## 3. Does today's Mesa work with 84's drm/asahi?

| Fact | Evidence | Label |
|---|---|---|
| `include/uapi/drm/asahi_drm.h` from 58 (`84734bd09c79`) to 84 is +93/-15 lines: new feature bits (54-58), comments, and the now-implemented `DRM_ASAHI_BIND_SPARSE_TILE` behind its feature bit. No struct member, ioctl number or enum value was removed or changed. | `git diff 84734bd09c79 5d87fa79150a -- include/uapi/drm/asahi_drm.h` | Confirmed |
| Mesa only uses features the kernel advertises, so an older Mesa ignores bits 54-58. | UAPI design (feature bits) | Likely |
| drm/asahi's G17 runtime changed a lot between 79 and 84 (render batching, retirement, sleep, teardown, M5 initdata). Whether every path still behaves as the 58-era Mesa expects cannot be proven offline. See also #7199 in section 7. | `git diff --name-status eaa4888ea110 5d87fa79150a -- drivers/gpu/drm/asahi` | Unknown |
| Upstream pairs 80 and later with Mesa 27.0.0 aurora-agx and drm_aurora. drm/asahi on G17C with the old Mesa is a supported opt-out, but not what upstream tests by default. | `kernel-delta-71-84.md` §3.4 | Likely |

## 4. Device tree

- **GPU and its OPP tables.** 84's J716c tree has the same GPU node and the same three 14-point tables
  as 79 (`operating-points-v2`, `apple,afr-opp`, `apple,cs-opp`), zero-filled for the loader to
  complete. The live tree shows them completed. `ktrial/payload.py gpu_shape` checks the shape
  (`work/dt-gpu-dcp-79-84-live.txt`).
- **The one board difference is CLKREQ# for both PCIe ports:**
  - `pinctrl-0 = <&wifi_clkreq_pins &sd_clkreq_pins>` on `/pcie@1cb0000000` (pinmux `0x1004c`,
    `0x1004d`: pins 76/77), with `pinctrl-names = "default"`;
  - `supports-clkreq` on `pci@0,0` (Centauri Wi-Fi/BT, `0000:01:00.x`) and `pci@1,0` (GL9755 SD
    reader, `0000:02:00.0`);
  - pins 76/77 dropped from `gpio-reserved-ranges` (now `[0,76,78,2,82,24,108,26,135,1,140,81]`).

  This enables ASPM L1/L1 substates, Clock PM and REFCLK gating on those ports (#6510, #6511, #6512).
  The v10 rule "SD wiring equals build 58" rejects exactly this delta.
- **The exact allowance (private copy, `payload.clkreq_delta`, `package_options`)** applies only to the
  package whose digest is pinned for 84. It requires:
  - exactly two pin groups under `pinctrl@29c000000` with only `pinmux` and `phandle`, set to those
    values;
  - `pinctrl-names = "default"`;
  - `supports-clkreq` on both ports;
  - exactly that reserved-pin list.

  Every other SD wiring property must still equal 58's reviewed tree. The bundle's provenance records
  which wiring it carries.
- **Check results** (`work/clkreq_check.py`, 04:07 EST, read-only):

  | Tree | Check | Result |
  |---|---|---|
  | 79 | normal | passes; output `2a3fdabbe984…`, equal to eye79's recorded board tree, so 79 is unchanged |
  | 79 | CLKREQ allowance | refused: "CLKREQ: pinctrl-names" |
  | 84 | normal | refused: "SD controller, power, reset or interrupt wiring changed" |
  | 84 | CLKREQ allowance | passes; output `5a94bfccb7b4…` |

  The earlier diagnostic `work/board84_probe.py` printed another output digest (`7ee7115a…`) because it
  re-inserted the set-aside properties at the end of their nodes, changing property order. The allowance
  never edits the tree. Unit tests cover eight single-property departures from the delta.
- **Sleep controller.** `/sleep-controller@280600000` (`apple,t6050-j716c-sleep`, `okay`) is present in
  the 58, 79 and 84 package trees, in both trial trees and in the live tree (`work/sleep_node.py`).
- **USB-C displays.** The pinned v10 rewrite (`usb_c()`) removes the dcpext type-C routes, so external
  USB-C displays are not expected in any ktrial trial (71, 79 or 84).

## 5. Display: PRC, firmware, and 84's cursor freeze

**PRC is panel refresh compensation.** `dcp-prc-cal.c` "parses factory display calibration blobs
(ADCL containers, optionally wrapped in an IMG4/IM4P DER envelope) and builds the block payloads
uploaded to DCP firmware ahead of display power-on".

- **It applies here (Confirmed, code and live tree).** `dcp_v27_prc_cal_needed()` (`dcp-internal.h`
  L2573-L2579) requires:
  - firmware 27 and `v27_idle_cache` (T6050 match data);
  - an internal panel with a mini-LED;
  - a firmware build whose property id is verified (`iomfb_v27_prc_property()`: 114, for 27.2 only).

  This Mac has `apple,t6050-dcp` at `dcp@48ae00000`, DCP firmware 27.2.0 and an
  `apple,panel-mini-led` child.
- **Without calibration** the T6050 match data clears property 114 before display power-on ("Active
  replay (state 4) requires clearing panel refresh compensation … when no panel calibration tables are
  loaded"). This is the uncalibrated fallback of #6580, reported working on a J716c
  (`summit/sleep/FINDINGS.md`). #6580 is in 84, not in 79 (rtb-1 branch) and not in 58 (pinned
  2026-12-07).
- **With calibration:** `apple/display/adcl.bin` (`MODULE_FIRMWARE`) is requested with
  `firmware_request_nowarn` once the system is running (`iomfb.c` L6083-L6190).
  - Missing: retried at 1 s … 64 s (7 tries, about 127 s, for slow LUKS unlocks), then left
    uncalibrated.
  - Invalid: "panel refresh compensation calibration invalid: %d; falling back to disabling
    compensation".
  - Valid: "loaded panel refresh compensation calibration (…)".
- **The file is per-device factory data and is not installed here.** `/usr/lib/firmware/apple/` holds
  only `centauri`, `isp` and `tpmtfw-j716c.bin`. Its source and licence are unknown, so ktrial does not
  stage it. A later, separately reviewed policy could deliver it for one start with
  `firmware_class.path=<ktrial's own folder>`; this is not implemented.

**Display initialization by the loader is the same as on 58** (Likely: code reading of Aura b20 in
`upstream/aura-b20`, and the trees compared with `work/` scripts):
- **The `dcp` alias.** The 79 and 84 board trees add `dcp = &dcp;` to `/aliases`
  (`t6050-j716c.dts` @84 L30-L36). 58's tree and the live tree have no such alias. Otherwise the trial
  trees' aliases equal 58's v10 tree.
- **Same hand-off path for 58, 79 and 84.** Each tree's DCP node already carries `clocks`,
  `apple,clock-ids` and `apple,bw-scratch`. Aura's T6050 internal-display hand-off therefore takes its
  "prewired" path in all three, finding the DCP by compatible and ADT address rather than by alias
  (`kboot_display_handoff.c` `t6050_prewired()`, `t6050_check_dt()`).
- **Other readers of the alias** are:
  - the "handoff already published" test (a no-op on a fresh tree);
  - a generic external-engine gate;
  - T8122/J613 code.

  The live 58 start already hands over all four `apple,t6050-dcpext` engines without the alias. Each
  is `okay`, with firmware UUID `F7A23EEA-…`, bound to `apple-dcp`.
- **84's kernel does not need the alias.** Its only `of_find_node_by_path("dcp")` is in J613 code.
- **Observed on a trial by:** verify-boot's "internal panel connected" row, and Aura's `handoff
  published` line in the Stage 2 log.

**GPU operating points are completed by the loader as on 58** (Confirmed by code): Aura b20 finds the
main, AFR and CS tables through the GPU node's `operating-points-v2`, `apple,afr-opp` and
`apple,cs-opp` phandles (`kboot_gpu.c` L1190-L1305), not by name. That matters, because 79's and 84's
tables are named `/opp-table-gpuafr` and `/opp-table-gpucs`, while 58's are `/opp-table-gpu-afr` and
`/opp-table-gpu-cs`. In every trial tree all three are zero-filled 14-point tables;
`payload.gpu_shape` checks their shape before a bundle is accepted.

**84's cursor freeze (#7095 / #7089) does not reach this panel** (Confirmed by code, observable on a
trial):
- **What 84 does.** Its pin is the merge of #7095. It refuses (`-EINVAL`) every atomic commit that
  shows the hardware cursor over an XRGB8888/XBGR8888 primary, unless `iomfb_v27_opaque_x_offers_xrgb()`.
- **How it freezes Hyprland.** Hyprland/aquamarine resubmits the cursor with every frame, so the
  desktop freezes. This was reported on a J713 (T8132, firmware 27.2): about 130000 rejected commits in
  20 s.
- **The fix is not released.** Main reverted it in `74308ef3ce49` (merge #7246, 2026-12-21 08:26Z); no
  release carries the revert yet.
- **Why this panel is safe at 84.** The path is:
  - `apple,t6050-dcp` → `apple_dcp_hw_t6050` (`fw27_xrgb_x_alpha`, no v27 variant, so the common tables);
  - firmware `27.2.0` → `dcp_methods_27_2` (it names A352);
  - a non-M4 DCP with an `apple,panel-mini-led` child (present in 84's tree) → `panel_identity`;
  - → `iomfb_v27_opaque_x_id()` = `0x4f`, verified for `dcp_methods_27_2` → `offers_xrgb` is true → the
    refusal never applies.
- **Supporting evidence.** The 27.2 id was measured on a K114s (T6050) eDP (linux#4663). The test is
  static, not the firmware's runtime answer, so even a refused property would only bring back the
  cosmetic fault (low-red pixels under the cursor), not the freeze.
- **What to look for in a trial's kernel log:** `opaque X property 0x4f set` (or `… refused: …; XRGB X
  stays alpha`).

## 6. Idle

| Change | 79 | 84 | Note |
|---|---|---|---|
| #6535 cpufreq no-op unpark no longer arms a 1 ms timer (J716c idle wakeups) | yes | yes | |
| #6533 T6050 idle power domains | yes | yes | |
| #6624 dynamic power-down of secondary CPU clusters | no | yes | |
| #6510-#6512 ASPM L1.x / Clock PM on Wi-Fi and SD (CLKREQ#, section 4) | no | yes | untested here; GL9755 and Centauri are the open questions in `kernel-delta-71-84.md` §7 |
| #6580 PRC uncalibrated fallback (section 5) | no | yes | display idle (active replay) |

Membership is by merge-commit ancestry in `upstream/linux-hist2`. drm_aurora's GPU idle work (PMGR
state adoption, Tier 3 S2R) is **not** used in the legacy path. Related open issue #6847: on a T6050
K114s, deep sleep parks the SD reader's port and removes a mounted card. Do not test sleep with a
mounted SD card on any trial.

## 7. Boot blockers and fixes after 84

- **There is no release after 84** (checked 04:11 EST). `testing-20261221.3`, `.4` and `.5`
  (01:47Z-05:12Z) all ship the same 84 package (`sha256:2285c4bd…`). Main is 98 commits past 84's pin.
- **No J716c boot blocker** was found in 84's code paths for this board, nor among the 98 later
  commits:

  | Commit (PR) | What | Effect on a J716c 84 trial |
  |---|---|---|
  | `74308ef3ce49` (#7246) | reverts the #7095 cursor refusal | not triggered on this panel (section 5) |
  | `5dbea3dc6173` | sleep: `-EOPNOTSUPP` when no sleep node is available | the trial tree has the node enabled, so this case is never reached |
  | `bfeb4b1c098c` (#7208) | T6030 dcpext without deep sleep | T6030 only |
  | `5c2e847a4bc5` (#7061) | DART: match the retained DCP ADT against the DT instead of a fixed M4 list | 84's `apple-dart-dcp-format.h` is byte-identical to 58's (blob `52b853b5…`), which runs here |
  | `5e4e2e785691` (#7145) | io-pgtable-dart: separate DART1/DART2 validation | validation only; relevant to the dart1 work as reference |
  | `b7aa1c7ed184` (#7114) | SEP Touch ID list off the stack | apple_sep is withheld by the guarded policies |
  | `e36be35e5948` (#7207) | brcmfmac ring bounds | this Mac uses `apple_centauri_t6050` |
  | `8701bb4e3ff8` (#7175), `8fbbae1e4999` (#7243) | ISP and JPEG teardown fixes | camera only: avoid the camera during a trial |
  | `68fd44040d62` (#7200) | DCP host-test indicator check | test only |
  | `c88c9607db12`, `7c5a45d9a5f7` (#7186) | Type-C missing-EDID HPD retries | external displays, not in any trial |
  | many `drm/aurora` | the new driver | withheld |

- **Open issue #7199 (filed 2026-12-21 04:06Z): spontaneous hard resets under active desktop load on a
  T6050 (K114s, M5 Pro, firmware 27.2).**
  - **Who and what:** the reporter runs drm/asahi (`CONFIG_DRM_ASAHI=y`) with Mesa 27 and Hyprland
    0.57.2. They saw 5 resets in 18 minutes on `9e644d8c8d06`, and 3 in 15 minutes on `db05e9c6e162`
    (main, after 84). The last good build was `44e5d71a3b36`.
  - **Suspect range:** 344 commits, including G17 render batching `2c6047e462b3`. It is not bisected;
    the reporter suspects a firmware or coprocessor reset (the kernel was set not to reboot on panic).
  - **84 contains the whole range** (Confirmed: `44e5d71a3b36`, `9e644d8c8d06` and `2c6047e462b3` are
    ancestors of `5d87fa79150a`).
  - **79 does not:** 79 is the rtb-1 branch, which forked from main on 2026-12-16 (merge base
    `c7eccabbc8ee`). Only 1 of the range's 169 non-merge subjects ("soc: apple: register core providers
    before device_initcall") appears in 79's history.
  - **What it means for the legacy pairing.** Guarded-legacy forces the same drm/asahi path on the same
    SoC family. Whether the old Mesa avoids the trigger is Unknown. A reset during a trial is
    recoverable for booting, because Stage 1 has spent the marker and the next start is 58. It still
    loses unsaved work and shuts the file systems down uncleanly.

## 8. Decision

1. **Mechanism: workable, implemented, restricted** (private copy, merged later):
   - **Policy** `guarded-legacy` = every `guarded` word, with `module_blacklist=apple_sep,drm_aurora`
     in place of the SEP-only word, plus `aurora.g15_plus_support=1`, `drm_aurora.g15_plus_support=0`
     and `modprobe.blacklist=drm_aurora`.
   - **Allowed for:** only `7.3.0-1-84-ARCH` with package sha256 `2285c4bd…`. This is checked when the
     bundle is assembled and again when the plan is made. Planning also needs both modules with their
     `g15_plus_support` parameter.
   - **Loaders:** the 84 bundle carries only this loader; `plain` and `guarded` on 84 would leave the GPU
     to drm_aurora.
   - **Board:** 84's exact CLKREQ# delta, accepted for that package only.
   - **Duplicate words:** none of these words may already be set on the default command line.
   - **Explicitly experimental, never normal** (added 07:40 at the coordinator's request, msg_9e58a254fad6):
     - `plan` refuses this policy without `--experimental`, and the plan records `"experimental": true`.
     - `show` prints an EXPERIMENTAL line, and the install and arm gates carry a WARN row.
     - Live `install` and `arm` refuse an experimental plan without `--experimental`. `disarm` and `rollback`
       never need it.
   - **Checks:** the verify-boot rows of section 2, plus the existing absent-module, unit, measurement and
     watchdog rows.
   - **Coverage:** unit tests (binding model, words and undo, the restriction, GPU rows, the CLKREQ
     exactness cases), the sandbox cycle, and a real-world dry run after 06:20.
2. **Use: HOLD.** Do not run 84 guarded-legacy while #7199 is open and unbisected; build 84 sits inside
   its range on exactly the driver path this option forces. The plan carries this as a note, and the
   README marks it.
3. **The next supervised trial stays 79 guarded.** It brings #6535 and #6533 and avoids the #7199 range.
   It is already planned and its real-world dry run PASSED.
4. **Paths to PRC (#6580), ASPM L1.x (#6510-#6512) and #6624:**
   - **(a) A later signed build** that resolves #7199 and carries the #7246 revert. Its digest must be
     added to `LEGACY_GPU_RELEASES` and `CLKREQ_PACKAGES` after the same review: module parameters,
     board delta, this section's issue check.
   - **(b) A lettered local build on rtb-1 (79)** with those merges backported. This is the dart1
     route; it avoids the #7199 range and keeps drm/asahi, with no coexistence parameters needed. It is
     the coordinator's call, since local builds are their area.
5. **Private paired userspace: not built.** It is needed only if the drm/asahi path itself proves to be
   the problem. It would mean:
   - drm_aurora bound (a `guarded` variant without the drm_aurora words);
   - the Mesa 27.0.0 aurora-agx build released with that kernel, installed in a private prefix and used
     only by the trial session through loader environment variables (no system package change);
   - the compositor started against it.

   It keeps every safety property of the one-shot trial, but it changes what the desktop session runs,
   and Hyprland would need that environment too. It does not avoid #7199 if the cause turns out to be
   outside drm/asahi.
