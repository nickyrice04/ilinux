# bridge79/io: storage and connectivity check, build 58 and guarded build 79 (J716c)

## Decision

**Keep 58 as the default.** On storage and connectivity, 79 may join the next *supervised* 79 session. It is not ready for promotion.

What the evidence shows:

* **No storage or connectivity regression was seen on 79.** The one 79 boot so far (`logs/boot79-uffh_o_h/settled.json`, 205 s) showed the same Wi-Fi, Bluetooth, Type-C and sound devices as the 58 boots before and after it. Its journal had no storage faults (`logs/trial79-HdlAwfhy/journal-summary.json`).
* **That boot exercised almost nothing.** It ran no USB device, SD card, Wi-Fi roaming, Bluetooth connection, sustained write or suspend.
* **79 rewrites code that runs every day:**
  * NVMe interrupt, completion, timeout and submission paths (`drivers/nvme/host/apple.c`, `nvme.h`);
  * the btrfs data path (bio, direct I/O, ordered extents, tree log);
  * the Bluetooth receive path (`btcentauri_t6050.c`);
  * xHCI packaging.

  No probe has observed any of these under load. `evidence/source-delta.txt` lists every I/O path that changed.

So the transition gate is: 79 earns default status only after it passes the promotion checks below on 79, against 58 numbers taken the same day. A single `exit 1` from `probe.py` on 79 sends the machine back to 58.

### Evidence behind the decision (all under `evidence/`)

| question | 58 | 79 | source |
|---|---|---|---|
| devices after boot | Wi-Fi 1, BT 1, Type-C 4, sound 2 | same at 205 s | `logs/boot79-uffh_o_h/settled.json` |
| storage faults in the kernel log | 0 on boots -3, -2 and 0 | 0 on boot -1 | `journal-io.json`, trial `journal-summary.json` |
| NVMe, btrfs, SD, BT, Type-C, PCIe kernel messages | baseline | **no message seen only on 79**. NVMe and btrfs mount lines are identical: ssd, async discard, zstd | `journal-io.json` `differences` |
| messages on every 58 boot but missing on 79 | Wi-Fi connect "host power state / TX defaults" | demoted to `dev_dbg` in 79 (`t6050/centauri_wifi.c:2826,2842`), so their absence says nothing; Wi-Fi association on 79 is **unobserved** | `journal-io.json`, source |
| | MTP firmware syslog (keyboard and touch bring-up) | different MTP boot sequence; dockchannel reported the keyboard and multi-touch interfaces ready | `journal-io.json` |
| | `apple_sep` firmware loads | SEP is blacklisted on trial boots | `screening.TRIAL_FLAGS` |
| I/O driver modules | 27 packaged modules (build-ids pinned in `probe.py`) | all 27 rebuilt, with the same firmware names and parameters except that `dwc3_apple` gains `t6050_sleep_keep`; `xhci_hcd` and `xhci_pci` change from built in to module (29 pinned) | `expect.json` `module_delta` |
| kernel config (I/O and security) | | `USB_XHCI_HCD`/`USB_XHCI_PCI` y→m; `MD_AUTODETECT` removed (no md here); `DM_INLINECRYPT=m`; IMA=y; LSM list now `landlock,lockdown,yama,selinux,apparmor,ipe,bpf` | `expect.json` `config_delta` |
| device tree, I/O nodes (47 each) | | identical except the three PCIe-tunnel PIO DMA nodes. They move from `/soc` (disabled) to `/pcie-tunnel-N` (okay), which is new USB4 PCIe tunnelling and untested. The SD reader node is unchanged in the shipped j716c DTB | `expect.json` `dt` |
| live check today | frozen `probe.py` pass, 27/27 checks, journal `clean`, 24 ms (104 ms wall); before the freeze 14 ms (75 ms wall) | not run (needs a 79 boot) | `probe-58-frozen.json`, `probe-58-live.json` |
| packaging and source, offline | xHCI tree 8/8, FUA source 5/5 | xHCI tree and staged initramfs 11/11, FUA source 5/5 | `offline-checks.json` |
| perf gates today | `perf.py plan` would run, no refusals; not executed | refuses without `--supervised-79` | `perf-plan-58-live.json` |

xHCI is the one packaging change on the I/O path, so it gets its own note. On 58, `xhci-plat-hcd` was already a module, and `softdep dwc3_apple pre: xhci_plat_hcd` loads it at boot (both builds ship that softdep). On 79, `xhci-plat-hcd.ko` gains a hard dependency on `xhci-hcd.ko` (`modules.dep`). USB host should therefore come up exactly as on 58. `usb.xhci` checks this at every boot without plugging anything in.

### 79 changes on the daily path that nothing has exercised yet

* **NVMe (`drivers/nvme/host/apple.c`, blob 28e264e0e283):**
  * interrupt, completion, submit and timeout handling are rewritten;
  * the core now takes namespace queue features from the transport (`core.c:4262`, `ctrl->ns_features`);
  * the M5 sleep shutdown waits up to 35 to 60 s (`apple-m5-policy.h:25`).

  Gate: `storage.*`, the journal rules (timeout, reset, refusing, quarantine) and `perf.py`.
* **btrfs:** bio, direct I/O, extent I/O, file-item, inode, ordered-data, tree-log and dev-replace all changed. These blobs are not in the local mirror and were not reviewed. Gate: `fs.btrfs_*`, `perf.py` (fsync latency, verify) and the promotion checks.
* **Bluetooth (`btcentauri_t6050.c:765`):** 79 patches the LE supported-states reply, so a second central can connect. This is a user-visible fix, and the controller also gets wake support (`:1003`).
* **SD (`sdhci.c:3730`, `sdhci-pci-gli.c:2032`):** 79 no longer frees the vectors of an IRQ armed for wake. It also stops leaving the host without a handler after a failed resume. On 58, wakeup for the reader is `disabled`, so 58 does not reach the wake path.
* **Resume paths:** radio deep-sleep restore (`pcie-apple-radio.c:965`) and dockchannel ring resynchronisation (`dockchannel-hid.c:2083`).

## The quick check

```
python3 -IB summit/bridge79/io/probe.py [--expect 58|79] [--links] [--pretty]
```

* Output: one JSON object (`schema eyelinux.bridge79.io.probe/1`).
* Exit codes: `0` pass, `1` regression, `2` unavailable. Unavailable covers an unknown board or kernel, the 1.8 s budget running out, an unreadable `/proc/uptime`, or an internal error (including a broken check contract, below).
* Cost: read-only, measured under 2 s, no interaction.
* It reads `/proc`, `/sys` and allowlisted udev `E:ID_INPUT*` keys, plus one `journalctl -k -b 0 -p notice -o json --output-fields=MESSAGE,PRIORITY` bounded at 0.9 s. Notice lines (boot banner, command line) only prove that the journal is readable. Rules match warning and above, and nothing from the journal is printed except reduced examples of matched rules.
* It never reads:
  * NVMe `serial`, `subsysnqn` or the controller `hwmon` (an admin command);
  * MAC or Bluetooth addresses, MMC `cid`, `serial` or `name`;
  * btrfs fsid names or labels;
  * mount sources or non-allowlisted mount points, `/proc/cmdline`.
* External input devices are counted by bus, never named.
* `--links` adds PCIe link speed and width. These are configuration-space reads, so they are opt-in.

It complements the existing lanes rather than repeating them:

* `ane/devices/readiness.py` only counts devices. The probe reuses its `Root`, `usb_report` and `onboard_report`.
* The power lane covers runtime PM, IRQs and wakeups.
* The cpu lane's `buildid.py` provides the GNU build-id reader the probe reuses.

| check | fails when (warns when) | daily regression it catches |
|---|---|---|
| `kernel.identity`, `kernel.io_modules` | kernel or any I/O driver module from another build, or one of 12 I/O drivers not loaded | a partial upgrade or a stale module tree |
| `storage.nvme_controller` | not `nvme-apple`/`apple-nvme`/`live` | ANS stuck in reset or rebinding after an error |
| `storage.nvme_namespaces` | not 3 namespaces, or n1 read-only, small or not 4 KiB blocks | namespace lost or forced read-only |
| `storage.nvme_queue` | not `write back`, `fua` ≠ 0, or no discard | fsync durability: ANS acknowledges FUA writes still in its volatile cache (`NVME_QUIRK_BROKEN_FUA`, both builds), so the block layer must flush |
| `storage.nvme_firmware` | (SSD firmware ≠ 241.40.4) | a macOS update changed the SSD firmware under both builds |
| `fs.root`, `fs.readonly_mounts` | `/`, `/home`, `/.snapshots` or `/boot/efi` read-only | btrfs aborted a transaction, or vfat hit `errors=remount-ro` |
| `fs.root_options`, `fs.efi` | (zstd, ssd, discard=async or space_cache=v2 missing; ESP not mounted) | fstab or mount-default drift; kernel updates not landing |
| `fs.btrfs_errors` | any write, read, flush, corruption or generation error counter, or a missing or read-only device | silent I/O errors that leave the system booting |
| `fs.btrfs_space` | no unallocated space and metadata > 90 % (under 8 GiB unallocated warns) | ENOSPC on the next metadata chunk |
| `fs.btrfs_commit` | (any commit > 5 s since mount) | transaction stalls (flush or tree-log changes) |
| `pcie.aer` | fatal or nonfatal AER since boot (corrected warns) | link errors on the Wi-Fi/BT or SD port |
| `pcie.endpoints` | Centauri control, Bluetooth or SD function missing or bound to another driver (the unbound `wifi@0,1` function becoming bound warns) | a radio or SD reader that did not come back |
| `wifi.driver`, `bluetooth.driver` | netdev or hci not driven by `apple_centauri_t6050`/`btcentauri_t6050` | firmware load or probe failure |
| `wifi.rfkill`, `bluetooth.rfkill` | hard-blocked or missing (soft block warns) | the driver reporting a block on a board with no switch |
| `sd.controller` | the GL9755 is not bound to `sdhci-pci` | a reader lost after resume |
| `typec.ports` | not 4 ports on `sn201202x`, each with 2 altmodes | TIPD probe or altmode registration failures |
| `usb.controllers` | an enabled dwc3/ACIO controller unbound, or a host partner with no bus | dead USB-C data |
| `usb.xhci` | 58: `xhci_hcd` built in and `xhci_plat_hcd` loaded; 79: both loaded as modules | USB host fails on the next attach (see the xHCI note above) |
| `input.keyboard`, `input.touchpad`, `input.lid_switch` | MTP keyboard, touchpad or SMC lid switch missing, or udev not tagging them `ID_INPUT_KEYBOARD`, `ID_INPUT_TOUCHPAD` + `internal`, or `ID_INPUT_SWITCH` | no palm rejection, no lid suspend, a dead keyboard after a dockchannel change |
| `journal.io_errors` | NVMe timeout, reset, refusal or quarantine; btrfs or FAT error; uncorrected AER (SD, Wi-Fi, BT, Type-C, input and radio-sleep messages warn) | errors that sysfs state does not show yet |

Wi-Fi association (`operstate`) is reported as context and never judged. A card in the SD reader is noted as present, never read.

### Output contract (frozen)

`probe.py` is frozen at sha256 `338c882de7f8aede603aa2ef0d39b3d058f648aa8f1666b699048dba1812c719`. The schema is unchanged (`eyelinux.bridge79.io.probe/1`); the changes below only add fields and tighten verdicts. `tools/contract.py` prints the whole contract from the probe's own constants into `evidence/contract.json`, and the tests fail if the two drift apart.

* **Check ids.** Unless the verdict is `unavailable`, `checks[]` holds exactly the 27 ids of `probe.CHECK_IDS`, in this order:
  `kernel.identity`, `kernel.io_modules`, `storage.nvme_controller`, `storage.nvme_firmware`, `storage.nvme_namespaces`, `storage.nvme_queue`, `fs.root`, `fs.root_options`, `fs.readonly_mounts`, `fs.efi`, `fs.btrfs_errors`, `fs.btrfs_space`, `fs.btrfs_commit`, `pcie.aer`, `pcie.endpoints`, `wifi.driver`, `bluetooth.driver`, `wifi.rfkill`, `bluetooth.rfkill`, `sd.controller`, `typec.ports`, `usb.controllers`, `usb.xhci`, `input.keyboard`, `input.touchpad`, `input.lid_switch`, `journal.io_errors`.
  Two optional checks are added in fixed places: `kernel.build` first with `--expect 58|79`, and `pcie.links` right after `pcie.endpoints` with `--links`. Early-exit paths (no NVMe controller, n1 gone, a non-btrfs root, no mounts) now emit `fail` or `skip` for the dependent checks instead of dropping them. `finish()` turns any deviation into `unavailable` with `internal error: check contract`.
* **Clean 58 and clean 79 are the same shape.** The verdict is `pass` with exit 0, all 27 checks `pass`, `counts.skip == 0` and `journal.state == "clean"`. Only two expectations differ by build: `kernel.identity` (build-id `ba9748c3…` on 58, `2389aa22…` on 79) and `usb.xhci` (58: `xhci_hcd` built in and `xhci_plat_hcd` a module; 79: both modules). A `skip` is never clean.
* **Module build-id notes.** For every loaded module that is pinned for the running build, `kernel.io_modules` now fails on:
  * `notes_missing`: no `/sys/module/<m>/notes/.note.gnu.build-id`;
  * `notes_unreadable`: the note can't be read, can't be parsed, or isn't a 40-hex GNU build-id;
  * `not_modular`: the module is built in (no `initstate`) where a module is pinned;
  * `different_build`: the id differs from the pin.

  A required module that is not loaded is `missing`. A pinned optional module that is not loaded (for example `mmc_block` with no card) is not judged. On 79 this covers `xhci_hcd`, `xhci_pci` and `xhci_plat_hcd` (29 pins, against 27 on 58).
* **Journal state.** `journal.io_errors` and the top-level `journal` object tell a clean log apart from a log that could not be read:

  | `journal.state` | meaning | `journal.io_errors` |
  |---|---|---|
  | `clean` | read; no rule matched | `pass` |
  | `findings` | read; rules matched | `warn` or `fail` |
  | `no_access` | journalctl ran but no kernel line of this boot was visible (permissions, no journal files, empty) | `skip` |
  | `failed` | journalctl missing or not runnable, non-zero exit, or no JSON output | `skip` |
  | `timeout` | over 0.9 s | `skip` |

  When the journal was not read, `entries` is 0, `boot_banner` is `null` and the note says which state applied. journalctl's stderr is classified and never printed, because it can name the machine id.
* **Uptime.** `kernel.uptime_s` comes from the first field of `/proc/uptime` (rounded to 0.01 s) on every successful probe. If it is unreadable, the verdict is `unavailable`.
* **New 58 input.** `evidence/probe-58-frozen.json` is a live run of the frozen probe on 58: exit 0, 27/27 pass, 24 ms in-process (104 ms wall), `uptime_s` 354.03, 25 pinned modules verified (`mmc_block` and `tps6598x` were not loaded), journal `clean` with 127 entries and the boot banner seen. A grep for MAC addresses, UUIDs, NQNs, serials, labels, PARTUUIDs and the user name found nothing; `/home` appears only as an allowlisted mount point.

## Manual performance candidate (never run here)

```
python3 -IB summit/bridge79/io/perf.py plan [--mib 256]
python3 -IB summit/bridge79/io/perf.py run --mib 256 --confirm-write-mib 256 [--supervised-79]
```

`plan` is read-only. `run` makes one guarded pass:

1. Write N MiB of `os.urandom` data (16 to 1024 MiB) into a private scratch directory in this folder, then fsync.
2. Drop the page cache for that file, read it back and compare SHA-256.
3. Take 64 samples of a 4 KiB write followed by fsync.
4. Delete everything and report the device's own write delta (`/sys/block/nvme0n1/stat`).

It stops, cleans up and reports `aborted` when:

* the NVMe write counter grows by more than 2·N MiB + 128 MiB;
* the die passes 85 °C;
* 120 s pass.

It refuses to start when:

* it is run as root, the io probe is not clean, the build is unknown, or this is a trial boot (trial flags on the command line);
* the build is 79 without `--supervised-79`, or the system is inside the 240 s settle window;
* the machine is not on AC, the battery is below 30 %, or the die is at 70 °C or above;
* I/O pressure is above 5 %, or btrfs has under 8 GiB unallocated (or under 4·N), or metadata above 95 % with under 16 GiB unallocated;
* the scratch directory is not on the internal btrfs, the device write counter is unreadable, or a scratch directory is left over;
* a fixture `--root` is in use, or the confirmation is missing.

To detect a trial boot, it checks `/proc/cmdline` for the trial flags and keeps only whether they are present. Nothing from the command line is printed.

Exit codes: `0` verified, `1` data mismatch or I/O error, `2` refused or aborted.

Changes in this round (code only; `perf.py run` was never executed):

* `plan` and `run` refuse with gate `probe` when the probe passes but any check was skipped (`probe_skipped`), for example an unreadable journal.
* The thermal guard reads only the `macsmc_soc_die` hwmon (`die_reading`) instead of sweeping every SMC sensor every 32 MiB. A reader timeout now aborts as `thermal: die read failed (TimeoutError)`; before, it was misreported as an I/O error, because `TimeoutError` is an `OSError`.

Resource risks to weigh before anyone runs it (reported to the coordinator, not mitigated in code):

1. An fsync stuck in D state is not interrupted by the 120 s limit, since the check only runs between writes. Scratch files and the lock would then stay until the process returns.
2. Up to N MiB of dirty page cache (1 GiB at the maximum) plus btrfs zstd compression in unniced kworkers. Use `nice -n 19 taskset -c 0` and keep the 256 MiB default.
3. The device write cap counts every writer on `nvme0n1`, so heavy background writes can cause a false `aborted` (safe, but wasted).

## Offline regression checks: xHCI packaging and NVMe FUA

Both tools are offline, read-only and CPU only. They need no boot, device access or network. They print JSON, exit `0` pass, `1` regression or `2` unavailable, never print input paths, and identify inputs by sha256 or git blob id.

```
python3 -IB summit/bridge79/io/tools/xhci_packaging.py --build 58|79 /usr/lib/modules/<release> [--initramfs IMAGE]
python3 -IB summit/bridge79/io/tools/fua_source.py [--build 58|79] SRC_DIR
```

**`tools/xhci_packaging.py`** checks a module tree, and optionally an initramfs, before anyone boots it. It is the pre-boot counterpart of `usb.xhci`.

| check | passes when |
|---|---|
| `xhci.release` | the tree is the build's release |
| `xhci.config` | `USB_XHCI_HCD` and `USB_XHCI_PCI` are `y` on 58 and `m` on 79; `USB_XHCI_PLATFORM`, `USB_DWC3` and `USB_DWC3_APPLE` are `m` |
| `xhci.packaging` | `modules.builtin`/`modules.dep` agree; for `xhci_hcd` and `xhci_plat_hcd` this is `probe.XHCI_EXPECT` (a test pins the agreement) |
| `xhci.dep` | `xhci-plat-hcd.ko` (and `xhci-pci.ko`) depend on `xhci-hcd.ko` exactly when it is a module |
| `xhci.softdep` | `softdep dwc3_apple pre: xhci_plat_hcd` is present |
| `xhci.alias` | `alias platform:xhci-hcd xhci_plat_hcd` is present (dwc3 registers that platform device) |
| `xhci.closure` | everything `dwc3_apple` pulls in (deps and softdeps) is a module file, including `xhci_plat_hcd`, and `xhci_hcd` on 79 |
| `xhci.build_ids` | the ELF GNU build-ids of those files and of the modular xhci drivers equal `probe.MODULE_IDS` |
| `initramfs.release` | the image holds exactly the build's module tree |
| `initramfs.xhci` | the image either lacks `dwc3_apple`, or carries its whole closure with the same packaging, `modules.dep` line, softdep and alias |
| `initramfs.build_ids` | every pinned module in the image carries its pinned build-id (a stale image fails) |

Images can be newc cpio files, raw or compressed with gzip (one or more members), zstd or xz. `.ko`, `.ko.zst`, `.ko.xz` and `.ko.gz` members are read in memory. Nothing is extracted, and member names are only used as dictionary keys. Decompression is capped at 512 MiB.

**`tools/fua_source.py`** checks the driver source for the quirk that `storage.nvme_queue` relies on at runtime:

| check | passes when |
|---|---|
| `fua.quirk_bit` | `NVME_QUIRK_BROKEN_FUA` is defined once in `nvme.h`, on its own bit |
| `fua.apple_init` | every `nvme_init_ctrl()` call in `apple*.c/h` ORs the quirk in unconditionally: a top-level `\|` term, no `?:`, `&&`, `\|\|` or masks, outside any `#if` |
| `fua.quirk_kept` | `nvme_init_ctrl()` in `core.c` stores `ctrl->quirks = quirks` without rewriting `quirks`; there is no `~NVME_QUIRK_BROKEN_FUA` anywhere; ctrl quirks change only by `\|=` or `&= ~<other quirks>` |
| `fua.core_gate` | every `core.c` function that sets `BLK_FEAT_FUA`, directly, through a macro or in an initializer, clears it at function level after its last set, under `if (<ctrl>->quirks & NVME_QUIRK_BROKEN_FUA)`, on the same limits struct |
| `fua.apple_features` | `apple*.c/h` never set `BLK_FEAT_FUA`, so 79's `ctrl->ns_features` cannot carry it |

Comments, string literals and `#if 0` regions are blanked before matching.

Results on the real inputs (`evidence/offline-checks.json`, all exit 0, 62 to 136 ms each):

* **xHCI, 58** (`/usr/lib/modules/7.3.0-1-58-ARCH`): 8/8 pass. `xhci_hcd` and `xhci_pci` are built in, and `xhci_plat_hcd` has no dependency. The closure is dwc3, dwc3_apple, phy_apple_atc, phy_apple_t6040_usb2, typec, udc_core and xhci_plat_hcd. Five pinned build-ids are verified.
* **xHCI, 79** (`/usr/lib/modules/7.3.0-1-79-ARCH`, byte-identical to the `eye79` bundle copies of the config, `modules.*` and the xhci/dwc3 `.ko` files): 11/11 pass. `xhci-plat-hcd.ko` and `xhci-pci.ko` depend on `xhci-hcd.ko`, and the closure adds `xhci_hcd`. Seven pinned build-ids are verified, including `xhci_hcd` `b91c5729…`.
* **79 initramfs** (`kernel/bundles/eye79/.../initramfs.cpio.gz`, sha256 `3ccc7b5a…`, the same as in `bundle.json`): this is a minimal hand-written image. It holds 5 modules (`apple_sart`, `btrfs`, `nvme_apple`, `raid6_pq`, `xor`), no `modules.*` metadata, and no USB driver. Its init has no xhci, dwc3 or usb reference. So `dwc3_apple` and the xHCI stack load after `switch_root` from the root tree checked above. `nvme_apple`, `apple_sart` and `btrfs` in the image carry the exact 79 pins.
* **FUA, 58** (`sleep/upstream/src58/...`): 5/5 pass. Quirk bit 24; `apple.c:3437`; gate `core.c:2480` after the set at 2477 in `nvme_update_ns_info_block`.
* **FUA, 79** (the 24 `drivers/nvme/host` `*.c/*.h` blobs of eaa4888, read from the local mirror into a temporary directory that was then deleted): 5/5 pass. Blobs `apple.c` `28e264e0e283`, `core.c` `a3ab2e6bedd5` and `nvme.h` `6a733db60a4a`; `apple.c:3815`; the same gate. The new `ctrl->ns_features` route only carries `BLK_FEAT_INLINE_CRYPT_WRITES`.

`tests/test_offline.py` covers both tools with synthetic fixtures: module trees for 58 and 79 with minimal ELF modules (plain and compressed), newc images in every format, and NVMe sources modelled on both builds. That includes 25 xHCI tree regressions, 10 image regressions, malformed and oversized images, and 43 FUA source regressions, each run on both builds, plus 6 accepted variants. `tests/mutation_check.py` mutates the probe and both tools in memory; all 32 mutants are caught.

## Promotion checks for the supervised 79 session

Run them in this order on 79, and then the same day on 58 for the numbers:

1. `probe.py --expect 79` after the 240 s settle, and again after an hour of normal use. Both must exit 0.
2. `perf.py run --mib 256 --confirm-write-mib 256 --supervised-79` after a fresh backup. It must report `verified`. fsync p99 and write amplification must be no worse than 2× and +0.2 respectively against the 58 run.
3. Attach one known USB device. A USB bus must appear and `usb.controllers` must pass.
4. Read a spare SD card, mounted read-only. Never suspend with a card mounted.
5. Wi-Fi: re-associate once. Bluetooth: reconnect one paired device. On 79, a second central should now be able to connect (see the Bluetooth item above).
6. One s2idle cycle, with `probe.py` before and after. NVMe, SD, radio and dockchannel resume all changed in 79.

Any failure keeps 58 as the default. File the matching upstream report below.

## Upstream (aurora-silicon/linux 84734bd → eaa4888)

The blobs were compared offline with `git ls-tree` and read from the local mirror through the power lane's private alternate (`GIT_NO_LAZY_FETCH=1`). Nothing was fetched.

1. **btrfs provenance and fstests (79 blocker).**
   * Between the two build bases, eaa4888 changes the btrfs bio, direct-I/O, ordered-extent and tree-log code. The merge at the head is a SEP/DART backport (PR #6949).
   * Ask which upstream stable commits these are, or why they are vendor-specific.
   * Ask for `fstests -g quick` (generic and btrfs) on T6050 before 79 is promoted.
   * Until that answer exists, only `perf.py run --supervised-79`, after a backup, writes on 79 beyond normal use.
2. **Lock the NVMe flush semantics in a test.**
   * Both builds pass `NVME_QUIRK_BROKEN_FUA` (`apple.c:3817` at eaa4888) because ANS acknowledges FUA writes that are still in its cache.
   * 79 adds a new route for namespace queue features (`ns_features`).
   * Ask for an `apple-kunit.c` case asserting that T6050 namespaces register a write-back cache without FUA. Locally, `storage.nvme_queue` enforces `fua=0` and `write back` on every boot.
3. **xHCI packaging.** Keep `CONFIG_USB_XHCI_HCD=y` for Apple configs, or make sure the image tooling copies `xhci_hcd` and `xhci_plat_hcd` whenever it copies `dwc3_apple`. Otherwise a `dwc3_apple` loaded early can miss its softdep. `usb.xhci` fails on 79 if either module is absent after boot. Before boot, `tools/xhci_packaging.py --initramfs` fails `initramfs.xhci` for such an image. The staged `eye79` image does not carry `dwc3_apple` at all, so it is not affected today.
4. **Backport to the 58 line while 58 stays default.** Both changes are self-contained:
   * the sdhci `irq_requested` and GL9755 resume fix (`sdhci.c`, `sdhci.h`, `sdhci-pci-gli.c` at eaa4888);
   * the `btcentauri_t6050` LE-states fixup. Its eaa4888 comment says a second BLE central cannot connect without it, and 58 lacks it.
5. **Observability.** 79 turned the Wi-Fi connect-path messages into `dev_dbg`. Keep one privacy-safe `dev_info` per connect (rc and status only, no BSSID), or a counter in sysfs. That way an unprivileged check can tell "connect ran" apart from "never connected".

Citations: `https://github.com/aurora-silicon/linux/blob/<sha>/<path>`, where `<sha>` is `84734bd09c79f298a478c7483a1ba611621d6964` (58) or `eaa4888ea110be7d054c0d8c04de44b90971fc0d` (79). Line numbers refer to eaa4888.

## Files

| path | role |
|---|---|
| `probe.py` | quick check (exit 0/1/2) |
| `perf.py` | manual performance candidate (plan is read-only; run is never automatic) |
| `tests/test_probe.py` | fixture tests: regressions, privacy, an audit hook (no writes, no /dev, no sockets), budget, perf refusals; the check contract, module-note refusals, journal states, uptime and early-exit paths |
| `tests/test_offline.py` | fixture tests for the two offline tools (same audit hook; real installed trees and the 58 source tree read when present) |
| `tests/mutation_check.py` | in-memory mutants of `probe.py`, `tools/fua_source.py` and `tools/xhci_packaging.py`; each must fail its suite |
| `tools/contract.py` | prints the probe output contract from `probe.py` constants (`evidence/contract.json`) |
| `tools/xhci_packaging.py` | offline xHCI packaging check of a module tree and an initramfs |
| `tools/fua_source.py` | offline `NVME_QUIRK_BROKEN_FUA` source check |
| `tools/expect.py` | static expectations: I/O module packaging, build-ids, firmware and parameters; config delta; DT delta |
| `tools/journal_io.py` | privacy-reduced kernel message templates per boot (58, 79, 58) |
| `evidence/` | `contract.json`, `probe-58-frozen.json` (the new 58 input), `offline-checks.json`, `expect.json`, `journal-io.json` (boots -3..0; -1 is 79), `source-delta.txt` (293 I/O paths), `probe-58-live.json` (before the freeze), `perf-plan-58-live.json`, `tests.txt` |

## Reproduce

```
cd ~/Projects/eyelinux
nice -n 19 taskset -c 0 python3 -IB summit/bridge79/io/tests/test_probe.py -v
nice -n 19 taskset -c 0 python3 -IB summit/bridge79/io/tests/test_offline.py -v
nice -n 19 taskset -c 0 python3 -IB summit/bridge79/io/tests/mutation_check.py
python3 -IB summit/bridge79/io/tools/contract.py | diff - summit/bridge79/io/evidence/contract.json
python3 -IB summit/bridge79/io/probe.py --pretty
nice -n 19 python3 -IB summit/bridge79/io/tools/xhci_packaging.py --build 79 /usr/lib/modules/7.3.0-1-79-ARCH \
    --initramfs summit/kernel/bundles/eye79/efi/aurora/eye79/initramfs.cpio.gz
nice -n 19 python3 -IB summit/bridge79/io/tools/fua_source.py --build 58 \
    summit/sleep/upstream/src58/linux-84734bd09c79f298a478c7483a1ba611621d6964
nice -n 19 python3 -IB summit/bridge79/io/tools/expect.py | diff - summit/bridge79/io/evidence/expect.json
nice -n 19 python3 -IB summit/bridge79/io/tools/journal_io.py -3 -2 -1 0 | less
```

## Lane contract (for `check.py` / `screening.py`, not wired in from here)

* Lane name `io`, schema `eyelinux.bridge79.io.probe/1`.
* Top-level `exit` (0/1/2) equals the process exit code, and `verdict` is `pass`, `regression` or `unavailable`.
* `checks[]` holds `{id, status, value?, expect?, note?}`, where `status` is `pass`, `fail`, `warn` or `skip`.
* `counts` gives per-status totals. `kernel.build` is `58` or `79`, `kernel.uptime_s` is seconds since boot, and `untested[]` lists the 79-only paths not yet exercised.
* The check ids and their order are fixed by `probe.CHECK_IDS` and enforced in `finish()`; `evidence/contract.json` is the machine-readable copy. `--expect 79` adds a failing `kernel.build` if the wrong build is running.
* Treat `journal.state` other than `clean` or `findings` as "not evaluated", never as clean.
* Measured at 24 ms in-process and 104 ms wall on 58 after the freeze (`evidence/probe-58-frozen.json`), well inside the 79 `LAST_START` window.
