# ktrial: one-shot kernel trials for the J716c, with rollback

`ktrial` stages a candidate kernel next to the committed build 58 and arms Aura's one-shot `aura-try`
marker. Each arm runs the trial **at most once**. Aura Stage 1 spends the marker (writes `spent` over it and
flushes it) before it loads the trial, so any restart, crash, panic or power cut after that start returns to the
default build 58. `ktrial` never changes `aurora/stage2.bin`, the v10 payload, the v9 macOS fallback, services,
modules of other releases, NVRAM or boot-args.

That the trial is the **next** start, and that nothing stays pending after it, holds only when all of these
are true:

1. `arm` finished: the marker was written, fsynced and read back, and the raw ESP check passed.
2. The ESP is consistent: no broken, shared or truncated FAT chain (the raw check is clean).
3. At that start, Stage 1 can write and flush `spent` over the marker and load the trial's files.

Otherwise Aura can **defer** the armed request instead of dropping it. In the coordinator's Rust probes of Aura's
own Stage 1 (`summit/logs/reproof-PvhSVjzw.txt`, `summit/bootlab/aura/probe.py`, three starts each), the request
was deferred whenever that start could not make the spend durable. This happened in rows `changed` (the marker
block changed before the write), `write` (the write failed), `flush` (the flush failed) and `lost` (the write was
lost). Each of those started the default first, then the trial at the next start, then the default. Rows `verify`
and `wrong` (spend durable, readback failed or differed) started the default every time: the request is gone.
Row `later-stage` (armed after that start's Stage 1 had run) started the trial at the next start. According to
the same probes, a broken FAT chain can also defer the request. Stage 1 reads a marker's bytes even from a
cluster the FAT marks free (`research/vfat-rehearsal.md` 8.4).

A deferred request stays armed across default starts until it runs once or is disarmed. After any failed or
interrupted start, run `status` and `raw-esp`. If the trial is no longer wanted, run `disarm` or `rollback`.
On a damaged ESP these refuse until `fsck.fat` has repaired it (runbook below). A cut during `arm` itself leaves
the previous marker or the new one, so the next start is the default or the planned trial.

Everything here is offline and unprivileged. Nothing was installed, armed or written outside
`summit/kernel/`. Live use is for a supervised session only, run by the owner with `sudo`.

Status on 2026-12-21:

| Candidate | Bundle | State |
|---|---|---|
| build 71 | `bundles/eye71` | Previous worker's `kernel/trial-71`, re-verified and wrapped. Plain loader is byte-identical to the reviewed `6aef2349…`. |
| build 79 | `bundles/eye79` | New. Built from the signed package. Recommended next trial (`research/kernel-delta-71-84.md` §6). |
| build 84 | private only (`work/next/bundles/eye84`, tmpfs) | **Experimental, on HOLD** (upstream #7199). It can be trialled only with `guarded-legacy`, which keeps today's drm/asahi and Mesa and withholds drm_aurora. It must be planned with `--experimental` and armed with `--experimental`. The real-world dry run passes. See `research/kernel-84-legacy.md`. |
| build 58 dart1 | `bundles/eye58d` | The coordinator's lettered local build (see "Local builds"). |

eye71 and eye79 have a `plain` and a `guarded` loader, eye58d too. eye84 has only `guarded-legacy`. Every
bundle passes the real-world dry run.

Tool digest (sha256 over the names and contents of `ktrial/*.py`, as `tool_sha256` in plans): `d6e7c4ad830d…`
since the merge of 2026-12-21 (vfat write order, raw ESP guard, experimental build 84 path;
`evidence/merge-d6e7c4ad830d.json`). The previous tool `01c6c0a72306…` is kept read-only, with its tests and
README, in `archive/ktrial-01c6c0a72306/`, so plans and evidence made with it stay reproducible. Live actions
need a plan made by the exact tool that runs them: plans made before the merge must be made again.

The five current plans for this tool are validated copies in
`summit/bootlab/validated/d6e7c4ad830dbdc7939eaec54feee7e560b4eba6b817e6b1028159def535dc9f/plans/`, with their
evidence and `report.json` (type `offline-only`). They were checked with
`python3 -IB summit/bootlab/rehearse.py --verify`; a rerun on 2026-12-21 at 09:11 EST found all five with matching ids:

| Bundle | Policy | Plan | id |
|---|---|---|---|
| eye58d | guarded | `2223f5a24ae3-guarded.json` | `6bafcc0ae75b…` |
| eye71 | guarded | `361387157589-guarded.json` | `cfb4f8d14342…` |
| eye71 | plain | `862e1e2b7711-plain.json` | `73af63a6609f…` |
| eye79 | guarded | `c82817b6f0e1-guarded.json` | `adcef525220a…` |
| eye79 | plain | `888edc110deb-plain.json` | `f56f263c8234…` |

Each passed the coordinator's offline rehearsal: module verification, the v10 handoff, guarded rollback,
virtual boots and the Aura Stage 1 probes (`summit/logs/reproof-PvhSVjzw.txt`). These results are offline only:
no live boot, no real FAT volume and no hardware were tested. Build 84 stays on HOLD and has no plan in this set.
Its experimental plan stays private (`work/next/plans/eye84-guarded-legacy-shared-d6e7c4ad830d.json`).

## Contents

```
ktrial.py            launcher (python3 -I -B ktrial.py --help)
ktrial/bootchain.py  Stage 2 file format, aura-try grammar, Aura limits, command-line policies (pure)
ktrial/aura.py       executable model of Aura b19 Stage 1 / b20 Stage 2 at power-on (from Aura's source)
ktrial/volume.py     durable file operations in the order rehearsed on real vfat (research/vfat-rehearsal.md),
                     with a fault injector at every durability point
ktrial/engine.py     plan, assess, gates, install, arm, disarm, rollback, verify-boot
ktrial/services.py   kernel-pinned services: predictions per policy, static gates, package constraints
ktrial/bundle.py     immutable hash-manifested bundles; provenance (upstream-signed / local-build)
ktrial/payload.py    builds a bundle from a signed package, a module overlay or a local kernel
                     (adapted from kernel/prepare.py, same pinned v10 tools)
ktrial/candidate.py  offline candidate checks (Aura's loader rules, CTXR window, configs, vermagic,
                     module signatures, initramfs, b20 /chosen names)
ktrial/fat.py        read-only FAT12/16/32 reader of the raw ESP partition (stricter than Aura's), and the
                     fail-closed hazards() check run before ktrial changes the ESP
ktrial/system.py     live probe (read-only /proc, /sys, systemctl show) and sandbox probe
ktrial/fixture.py    sandbox worlds: "real" (byte copies of the measured boot files) and "synthetic"
ktrial/cli.py        commands and live gating
tests/test_ktrial.py unit tests; test_board58.py (the coordinator's build 58 tree checks); test_esp_guard.py
                     (raw ESP guard, damaged FAT images, vfat syscall order); 73 tests in all
tests/fatwriter.py   test-only FAT16/32 writer on mkfs.fat images (the tool itself never writes FAT)
tests/crash_matrix.py exhaustive power-cut matrix
bundles/  plans/  evidence/  research/  upstream/  rehearsal/tmp/
archive/ktrial-01c6c0a72306/  the tool, tests and README before the 2026-12-21 merge (read-only)
work/next/            the private copy the merge came from, its evidence and tools/ (merge, replay)
```

## The boot chain this relies on

Read from `/usr/local/lib/ilinux/apply-v10`, the live device tree, the boot measurements and Aura's
source (`research/aura-trial-semantics.md`, which cites b19 `b226aae1`, b20 `faaeed17` and b23 `11f47bfd`).

- **Stage 1 (Aura 1.0.0b19, enrolled).** Reads the FAT ESP (`/dev/nvme0n1p3`, PARTUUID
  `781b7480-…`).
  - If the root file `aura-try` (matched ignoring case, 8 to 4096 bytes) starts with exactly
    `armed\n` followed by a valid path line, Stage 1 rewrites bytes 0 to 5 to `spent\n` in place.
    It flushes and reads back that block **before** it reads the trial image.
  - It then loads that Stage 2 once.
  - A missing, empty or oversized trial file falls back to `aurora/stage2.bin` on the same start.
  - Any other marker is left alone.
- **Stage 2 (Aura 1.0.0b20, 3,899,392 bytes)** is followed by two config lines:
  - `boot=<PARTUUID>;<slot>/Image.gz;<slot>/t6050-j716c-j716s.dtb;<slot>/initramfs.cpio.gz`
  - `chosen.bootargs=…`

  Each value is limited to 1024 bytes, and a bad line loses every later line. Aura appends
  ` idle=nop arm64.nowfxt`.
- **Trial watchdog.** On a trial, Aura arms a fresh 178 s watchdog before Stage 2 and again before
  the kernel. Linux's built-in `apple-watchdog` must adopt it. On a plain start, Stage 2 disarms it.
- **Kernel requirements.** The kernel must fit the 128 MiB CTXR execute window
  (`/chosen/aurora,ctxr-exec-window`). The Image.gz must be a single gzip member with nothing
  after it.
- **What Linux sees.** A trial shows `/proc/device-tree/chosen/aurora,trial` = the Stage 2 path.
  `/sys/firmware/aurora/boot_security/measurements` hashes the Stage 2 file and the three payload
  files.

## Safety design

1. **Bundles.** A bundle is an immutable copy of everything a trial writes, with every file's sha256
   in `bundle.json`. Consumers re-hash on read. Provenance is mandatory:
   - **`upstream-signed`.** Package digest pinned to the release asset, and `gpgv` VALIDSIG from the
     pinned publisher `A33623FB…B20F7` (key `parity/dist/aurora/aurora.key`, sha `61958de6…`). Every
     module must carry a signature trailer.
   - **`local-build`.** See "Local builds".
2. **Plans.** `ktrial plan` writes `plans/<tag>-<policy>.json`. The plan records the bundle hash, every
   target path and hash, the marker bytes, the expected measurements and command line, and the
   expected unit states. Its id is the sha256 of its content. Live commands need
   `--confirm <first 12 hex of the id>`, so only the reviewed plan runs.
3. **Gates.** They run before install and again before arm, and every one must pass:
   - running the default 58 with measurements equal to the v10 record, and the record is `committed`;
   - J716c with Aura b19/b20;
   - `linux-modules-cleanup` masked with no wants link, and `/usr/lib/modules/.old` empty (the
     Dec 11 incident);
   - modules of 58 and 51 present;
   - no pacman transaction (`db.lck`);
   - no second Stage 2 trial manager (alarm-aurora `update-aura`, `aurora-stage2-guard`, `-commit`);
   - default Stage 2 and v10 payload byte-identical;
   - no trial queued, and exactly one marker spelling;
   - no `aura-proxy` file (blocks arm);
   - targets are not protected paths and have no case collisions;
   - enough free space;
   - the on-disk state allows the step.

   Warnings: `stage2.bin.v9` body (macOS fallback); analyzed service scripts changed; kernel
   provenance is a local build.
4. **Order and durability.** Nothing written before the marker is referenced by any loader.
   - **Modules.** Written into `.ktrial-<tag>-partial`, verified, then renamed to
     `/usr/lib/modules/<release>`.
   - **Payload, Stage 2 and marker** (the order rehearsed on Linux vfat with every power-cut state,
     `research/vfat-rehearsal.md`):
     1. write the temporary;
     2. fsync the directory (the new clusters' FAT entries before any entry points at them);
     3. fsync the temporary;
     4. hold the replaced file open;
     5. rename;
     6. fsync the directory, then fsync the target;
     7. release the replaced file;
     8. fsync again;
     9. read back.

     The held file keeps vfat from freeing the old clusters until the new entry is on disk. Removing a file or
     folder holds it the same way across unlink/rmdir. The previous order left cross-linked and free-cluster
     states that ktrial's next step turned into a read-only ESP.
   - **Before arming.** Global sync, then `blockdev --flushbufs` on the ESP (as upstream `update-aura`
     does). Neither sends a cache flush on vfat, so they are not durability barriers: each ESP write is
     fsynced by itself. Every target is re-read with the page cache dropped. The marker and the default
     are re-checked as unchanged. Then the marker is written the same durable way and read back.
   - **Raw ESP guard (live).** `install`, `arm`, `disarm` and `rollback` first read the raw partition and run
     `fat.hazards` over every path the plan touches: the marker, the payload, the trial Stage 2, their
     temporaries and the slot. If anything is ambiguous, broken, truncated, shared with another file,
     folder or the root directory, or unreadable or changing while read, the operation refuses **before
     changing anything**. Each later free is checked again right before it. A marker that cannot be
     verified is treated as **possibly armed**, never as disarmed: Aura reads a marker's bytes even from a
     cluster the FAT marks free (the coordinator's replay of 884 rehearsal states through Aura's reader).
   - **Final check.** The Aura model must resolve the next start to exactly the planned trial
     measurements.
   - **Raw ESP check (live).** After the marker is written and the ESP flushed, `ktrial/fat.py` reads
     `/dev/nvme0n1p3` itself, bypassing vfat, the way Aura's Stage 1 does. It needs exactly one root
     entry named `aura-try` (long or short name, any case) holding the planned armed bytes, whose first
     cluster starts on a 4 KiB block of the partition (Stage 1 rewrites that block, and logs `not block
     aligned` and boots the default otherwise). It also needs the trial Stage 2 and every payload file
     byte-identical and the default Stage 2 unchanged, and the hazards check clean. If anything differs
     or can't be read, `arm` restores the previous marker and refuses. If the restore itself cannot be
     done safely, `arm` stops and says the marker may still be armed. `raw-esp` runs the same read-only
     check on demand.
5. **Rollback.** Rollback works from whatever state is on disk:
   - it restores the marker to its pre-arm bytes (journaled);
   - it removes the Stage 2 file, then the payload, then the slot;
   - it renames the module folder to `.ktrial-<tag>-removing` and deletes it.

   It refuses while the trial is running and refuses to touch anything it didn't write. Every step is
   idempotent; re-running an interrupted command finishes it.
6. **Live gating.** Live use needs all of these:
   - `--live`, root, `python3 -I`;
   - a root-owned copy of the tool that nobody else can write, whose source digest equals the
     plan's `tool_sha256`;
   - `/boot/efi` is `/dev/nvme0n1p3` vfat and is the PARTUUID that Aura published this start;
   - an exclusive lock;
   - for an experimental plan (`guarded-legacy`), `--experimental` on `install` and `arm` (never needed to
     disarm or roll back).

   Sandbox runs refuse root.

## Command-line policies

| Policy | Words added to the trial's Stage 2 (this start only) | Why |
|---|---|---|
| `plain` | none (only the three payload paths change) | the reviewed 71 loader, byte for byte |
| `guarded` (recommended) | `panic=10` (replaces `panic=0`) | a panic reboots into the default |
| | `watchdog.open_timeout=900` | auto-return: the kernel feeds Aura's trial watchdog only until userspace opens `/dev/watchdog` or 900 s pass, so a hang anywhere returns to the default in about 15 to 18 min (upstream's guard reboots after 12 min) |
| | `systemd.crash_action=reboot` | a crashed PID 1 reboots |
| | `systemd.mask=eyelinux-cpu.service` | accepts only build 58; would fail 4 times |
| | `module_blacklist=apple_sep` + masks of `aurora-sep-host-state-repair`, `ilinux-touchid-load`, `aurora-touchid-boot` | keeps an unqualified SEP driver from rewriting SEP host state, xART or the keybag Touch ID on 58 relies on (Touch ID unavailable in the trial) |

`guarded-legacy` (experimental, build 84's signed package `2285c4bd…` only, on HOLD for upstream #7199) adds
every `guarded` word. It replaces the SEP word with `module_blacklist=apple_sep,drm_aurora` and adds
`aurora.g15_plus_support=1`, `drm_aurora.g15_plus_support=0` and `modprobe.blacklist=drm_aurora`, so
drm/asahi keeps the GPU with today's Mesa. The bundle carries no other loader. The policy is never a normal
trial: `plan --experimental` is required, the plan records `"experimental": true`, `show` and the gates say so,
and live `install` and `arm` need `--experimental` again (`research/kernel-84-legacy.md` section 8).

`ktrial keep` hands the watchdog to systemd (`RuntimeWatchdogUSec=60s`) to stay in a good guarded
trial. Don't run `wdctl` or anything else that opens `/dev/watchdog` before that.

## Supervised use (the owner runs these; nothing below has been run live)

Preparation, as the normal user:

```
cd ~/Projects/eyelinux/summit/kernel
python3 -I -B -m unittest discover -s tests -p 'test_*.py'
python3 -I -B ktrial.py verify-bundle bundles/eye79
python3 -I -B ktrial.py plan bundles/eye79 --policy guarded      # prints the plan id
python3 -I -B ktrial.py show plans/<tag>-guarded.json             # review every path, hash and word
python3 -I -B ktrial.py dry-run plans/<tag>-guarded.json --world real
```

Root-owned copy, in RAM. Repeat after every restart:

```
sudo install -d -m 0755 -o root -g root /run/ktrial /run/ktrial/ktrial
sudo install -m 0644 -o root -g root ktrial/*.py /run/ktrial/ktrial/
sudo install -m 0644 -o root -g root ktrial.py /run/ktrial/
K="sudo python3 -I -B /run/ktrial/ktrial.py"; P=plans/<tag>-guarded.json; C="--live --confirm <id12>"
$K raw-esp $P $C                     # read-only: the raw FAT reader against the real ESP; all rows OK
$K status $P $C --gates install      # every row OK (WARN rows reviewed)
$K install $P $C                     # stages modules and EFI files; the next start is still the default
$K status $P $C --gates arm
$K arm $P $C                         # writes aura-try; prints "next start: trial via aurora/stage2-eye79.bin"
$K raw-esp $P $C                     # optional second look: state armed, marker on a 4 KiB block
```

Run `raw-esp` first of all. It is the first time the FAT reader sees the real ESP, which is root-only
and was never read offline. Any failing row means stop: `arm` would refuse anyway, but find out why.

Restart. The trial starts once. If that start shows the default instead, Stage 1 could not make the spend durable and the request is still armed (see the top of this file): run `status`, then `disarm` or restart again. Inside the trial, without sudo:

```
python3 -I -B ktrial.py verify-boot plans/<tag>-guarded.json --save
```

- **PLANNED** means this is the planned start.
- **CHECK** means review the WARN rows.
- **BACK** means this is not the planned start; restart and roll back.

Run verify-boot again after 3 minutes: surviving 178 s proves Linux adopted Aura's watchdog (or none
was armed).

To stay more than about 15 minutes in a guarded trial, re-create `/run/ktrial` and run
`$K keep $P $C`. Then work through the qualification checklist in
`research/kernel-delta-71-84.md` §6.3: display and backlight, GPU driver and renderer, sleep cycles
with no SD card mounted, Wi-Fi, BT, USB-C, thermals and fans, audio. Touch ID is withheld in guarded.

Restart: the default build 58 starts. Then:

```
$K status $P $C          # state: consumed
$K rollback $P $C        # state: clean; the ESP and /usr/lib/modules are as before
```

Disarm instead of restarting: `$K disarm $P $C` restores the previous marker.

**If power is lost (or the Mac resets) during `install`, `arm`, `disarm` or `rollback`:**

1. Whatever starts next, do not let anything else write to the ESP first. That means no kernel or Aura
   updates, no `mkinitcpio`, no copying to `/boot/efi`, and no `rm` of `aura-try` or `*.ktrial-tmp`.
2. Re-create `/run/ktrial` and run `$K raw-esp $P $C`, then `$K status $P $C`.
3. If every row is OK, re-run the interrupted command, or `rollback`.
4. If the raw check reports a broken, truncated or shared chain, every ktrial step refuses. Treat
   `aura-try` as possibly armed: the next start may be the planned trial, which is safe.
5. Repair before anything else writes to the ESP:
   1. `sudo umount /boot/efi`;
   2. keep a copy of the partition (`sudo dd if=/dev/nvme0n1p3 of=<file on the root fs> bs=4M`, read only
      from the ESP);
   3. `sudo fsck.fat -a /dev/nvme0n1p3`;
   4. `sudo mount /boot/efi`;
   5. run `raw-esp` and `status` again, then re-run the command or `rollback`.

   In the rehearsal, `fsck.fat -a` kept `aura-try` and truncated the temporary.
6. Why the hurry: while an entry points at a free cluster, any writer can reuse that cluster. Freeing the stale
   entry afterwards would silently cut the new owner's chain. If that file is a boot file, a later default start
   can fail (`research/vfat-rehearsal.md` 8.5).

Promotion (making a candidate the default) is deliberately not implemented. It needs re-qualification
of the kernel-pinned services first: eyelinux-cpu, thermald drop-in, speakerguardd-v2 records, Touch ID
and the user tools pinned to 58.

## Recovery paths

| What happens | What returns the Mac to 58 |
|---|---|
| Trial Stage 2 or payload unreadable | Aura falls back to `aurora/stage2.bin` on the same start, or waits 15 s and restarts; the marker is already spent |
| Kernel hangs before `apple-watchdog` adopts the watchdog | Aura's 178 s trial watchdog resets; next start default |
| Kernel panic | guarded: `panic=10` reboots. plain: the hardware watchdog is no longer fed, so a reset; otherwise the power button |
| Userspace hang or dark desktop | guarded: auto-return after about 15 to 18 min. plain: hold the power button; the next start is the default |
| Trial works | restart; the next start is the default |
| Marker still armed after a restart (macOS start, spend failed, file rejected) | `status` says so (boot-id note); `disarm` |
| Interrupted install, arm, disarm or rollback | re-run the same command, or `rollback` (crash matrix) |
| Power cut left a broken, truncated or shared FAT chain on the ESP | every ktrial step refuses before changing anything; the next start is the default or the planned trial; repair with `fsck.fat` before any other ESP writer (runbook above) |
| Anything `ktrial` didn't write in its paths | refused; inspect by hand |
| Linux does not start at all (not caused by ktrial, which never touches the default) | macOS `stage-from-macos --fallback` goes to v9 (build 51), not 58 |

## Local builds (for summit/dart and similar)

Two forms, both labelled `LOCAL` everywhere. Both need a lettered slot (`aurora/eye79d`), and plans
need `--allow-local`. A local bundle can never share a slot, a bundle or a module folder state with a
signed one: install refuses if the folder exists.

- **Module overlay on a signed kernel** (fits an `apple_avd` change: `CONFIG_VIDEO_APPLE_AVD=m`,
  while `APPLE_DART=y`):

  ```
  ktrial.py bundle-overlay 79 OVERLAY_DIR --slot aurora/eye79d --provenance local.json
  ```

  `OVERLAY_DIR` mirrors the module tree, for example `kernel/drivers/media/platform/apple/avd/apple-avd.ko`
  built against `7.3.0-1-79-ARCH`.
  - The signed package is digest-pinned and `gpgv`-checked.
  - The kernel image and every other file keep the signed bytes.
  - `kernel_image_sha256` and each replaced file's local and upstream hash are recorded.
  - `depmod` runs only in the private copy.
  - Unsigned modules must be exactly the replaced ones. They load with a taint: `sig_enforce` is N
    and lockdown is none.
- **Full local kernel:**

  ```
  ktrial.py bundle-local ROOT/usr/lib/modules/RELEASE --slot aurora/eye79d --provenance local.json
  ```

  This needs a tagged release such as `CONFIG_LOCALVERSION=-dart1-ARCH`, which gives
  `7.3.0-1-79-dart1-ARCH`, so `uname` and the module folder differ from any signed build.

  The tree is the build's installed module folder, holding `vmlinuz` (the raw arm64 Image), `config`,
  `dtb-abi`, `dtbs/` and the `modules.*` indexes from `depmod`. No symbolic links are accepted. For
  the planned DART/AVD build of 58:

  ```
  ktrial.py bundle-local ROOT/usr/lib/modules/7.3.0-1-58-dart1-ARCH --slot aurora/eye58d --provenance local.json
  ktrial.py plan bundles/eye58d --policy guarded --allow-local
  ```

`local.json` (every key is required; `config_sha256` for full builds; overlays also record the replaced
modules and the signed kernel image hash themselves):

```json
{"kind": "local-build", "variant": "full",
 "base_release": "7.3.0-1-58-ARCH", "base_package_sha256": "<sha256 of the signed package the source matches>",
 "source": "<repository or path>", "source_commit": "<commit>",
 "patches": [{"file": "0001-....patch", "sha256": "<sha256>"}],
 "config_sha256": "<sha256 of the .config>", "builder": "<toolchain and host>",
 "signed_by_upstream": false}
```

The bundle builder then runs the same offline candidate checks as for a signed package. These are the
execute window, Image.gz, configs, vermagic, the DTB, the initramfs and coverage of the 130 drivers loaded
on 58. The bundle, the plan and `show` all carry the `LOCAL` label, and `status --gates` warns.

Neither form has been exercised with a real local build yet.

## Evidence (all reproducible from this folder)

| File | What it shows | Reproduce |
|---|---|---|
| `evidence/crash-matrix-synthetic.json` | Every durability point of install, arm, disarm and rollback cut in a fresh sandbox with each fault (crash, torn data, rename not durable, both names, ENOSPC, bit flip at readback). Then: the next start is exactly default or exactly the armed trial; after a trial the default; protected files never change; re-run or rollback restores the ESP byte for byte. Final code: 367 cases, 0 failures. | `nice python3 -I -B tests/crash_matrix.py --world synthetic --tmp /dev/shm --out …` (under 1 min on tmpfs; ~4 min on disk) |
| `evidence/crash-matrix-real-strata.json` | The same with the real eye71 bundle (2173 module files) and byte copies of the measured boot files. Every point outside the staged module tree is cut (EFI payload, Stage 2, marker, journal, the tree's folder and renames), and each point kind inside the tree at its first, middle and last path. The summary records `complete`, the sampling, the scratch filesystem and the run's own storage writes. | `nice python3 -I -B tests/crash_matrix.py --world real --strata --tmp /dev/shm --out …` |
| `evidence/dry-run-<tag>-<policy>-real.json` | The whole supervised sequence in a sandbox built from byte copies of the measured boot files, for eye71 and eye79, plain and guarded: gates, install (twice), default start, arm, trial start, verify-boot PLANNED, default start, rollback, ESP and root restored exactly | `ktrial.py dry-run PLAN --world real` |
| `evidence/candidate-71-bundle.json`, `candidate-79-package.json`, `candidate-84-package.json` | Offline candidate checks | `ktrial.py check-candidate ROOT [--payload DIR] --base-tree /usr/lib/modules/7.3.0-1-58-ARCH --out …` |
| `evidence/vfat-rehearsal-20261221/` | Real Linux vfat (build 79 kernel in QEMU TCG, 4 KiB-sector ESP images on tmpfs) under every power-cut state the write log allows, the old and the new order, plus ktrial's next step on 16 hazardous states (all made the ESP read-only) | `work/vfat/rehearse.py all` (`research/vfat-rehearsal.md` section 7) |
| `work/next/evidence/*-final2.json` (the merged code, before the merge; private tool `d3acfef6fe42…`, which differs from the shared one only in the `PRIVATE-COPY` path lines; `*-final.json` is the same set for `05e625787ef3…`, before sandbox volumes stopped calling the host's `sync()`) | 73 unit tests; synthetic power-cut matrix 367 cases, 0 failures, 0 bytes of the run's own storage writes (`crash-matrix-synthetic-guarded-final2.json`); eye84 guarded-legacy plan and real-world dry run | `sh work/next/tools/final_checks.sh LABEL` (one niced job, scratch on `/dev/shm`) |
| `work/next/evidence/replay-guard-884-final2.json` | The 884 power-loss states of the vfat rehearsal export (the set the coordinator ran through Aura's own Stage 1 reader, `bootlab/aura/cuts-ehb4ij56/result.json`), rebuilt independently and checked with `fat.hazards`: the same states, marker bytes and strict-view flags as the Aura replay; every state where ktrial's strict read and Aura's one-cluster read can differ is refused | `nice python3 -I -B work/next/tools/replay_guard.py --out …` |
| `evidence/merge-d6e7c4ad830d.json` | The merge: old and new tool digests, every installed file's hash, the shared files it replaced (archived in `archive/ktrial-01c6c0a72306/`) | `work/next/tools/merge_into_shared.py` (check only by default) |
| unit tests | Grammar, model, gates, refusals, provenance, candidate parsers, and the raw FAT reader. The reader is cross-checked with `fsck.fat -n -l` (dosfstools 4.2, an independent implementation) on FAT32 images with 4096- and 512-byte sectors and on FAT16: identical file listings, long and short names, NT lower-case flags, deleted entries, a root grown past one cluster. Damaged images are refused, not misread: cycles, wild FAT entries, ambiguous names, wrong long-name checksums, truncated partitions. The engine's raw check is run on a sandbox ESP copied into a 4 KiB-sector FAT32 image after arming (all rows OK). It flags a byte changed on the medium in the marker or a payload file, and a marker cluster placed off a 4 KiB block. A refused arm restores the previous marker. | `python3 -I -B -m unittest discover -s tests -p 'test_*.py'` (about 15 s; needs `mkfs.fat`, `fsck.fat`) |

Candidate check results:

- **All three (71, 79, 84):** Image.gz single member; arm64 LE 16K; required configs (16K pages,
  CTXR_EXECMEM, APPLE_WATCHDOG=y, WATCHDOG_HANDLE_BOOT_ENABLED=y, initrd gzip, devtmpfs); every module's
  vermagic; all 130 drivers loaded on 58 present; they read both `asahi,*` and `aurora,*` /chosen names.
- **Execute window:** fits 128 MiB at 36.5 MiB (71), 36.8 MiB (79), 36.8 MiB (84).
- **eye71 and eye79 bundles:** the j716s tree is generated by the pinned v10 `make_tree.py` and checked
  for SD wiring, GPU tables and CPU operating points. eye79 has no energy model. The initramfs holds the
  5 root modules, byte-identical to the tree.
- **Warnings:**
  - prores firmware names for other SoCs (all three);
  - 84 adds `drm_aurora`, `apple_dptx_aux` and `dptx_aux_core`, and the firmware name
    `apple/display/adcl.bin`.

## Research

- `research/aura-trial-semantics.md`: Aura b19/b20/b23 trial marker, watchdog, Stage 2 parsing,
  kernel checks, b21 to b23 changes, and an installer checklist.
- `research/kernel-delta-71-84.md`: two branches (rtb-1 71 to 79, main 80 to 84). It covers:
  - the energy model only in 71/73;
  - SME visibility flips;
  - 80+ switches the GPU driver and changes ASPM, PMGR clocks and initcall order;
  - 80 has known display regressions.

  Its ranking is 79, then 71, then 84 (with matching Mesa), then 82/83; never 80.
- `research/config-71.txt`, `config-58.txt`: embedded configs. `research/loaded-modules-58.txt`.
- `upstream/`:
  - release listings and PKGBUILDs;
  - alarm-aurora `packages/update-aura` at `d4b83f44` (MIT, "Copyright (c) 2021 The Asahi Linux
    contributors");
  - Aura clones at b19, b20 and b23 (MIT);
  - the 79 and 84 packages with signatures in `upstream/pkg-79`, `pkg-84`. Digests equal the release
    metadata on every tag that carried them; VALIDSIG is `A33623FB…`.

`ktrial/fat.py` and `tests/fatwriter.py` were written from the FAT on-disk format (BPB, FAT12/16/32
entries, 8.3 and VFAT long-name entries with their checksum). No code was copied. Name matching follows
Aura's fatfs fork (`eq_name`: long or short name, ignoring case).

Ideas taken from upstream, re-implemented here:

- flushing the ESP with `blockdev --flushbufs` before arming;
- re-checking the default and the marker immediately before arming;
- refusing unrecognized markers;
- the trial auto-return (upstream's 12-minute guard timer, here as `watchdog.open_timeout`);
- the /chosen legacy-name list (Aura `kboot_legacy.c`).

`ktrial/payload.py` adapts the board and initramfs steps of this project's `kernel/prepare.py`.

## Boundaries kept

- No sudo or privilege escalation. No writes outside `summit/kernel/`.
- No EFI access: the ESP is root-only, and offline work uses the readback copies
  `kernel/loaders-58-71` and `kernel/trial-71/fallback`, whose hashes equal the live measurements.
- No service, module or boot changes. No `/dev/watchdog`. No UI.
- Network: GitHub release listings and 2 packages with signatures (pinned by digest), plus the two
  research clones under `upstream/`. Nothing published.
- Load: single-core `nice` Python. Heavy runs kept outside the coordinated quiet windows (01:30 to
  01:55, and 04:12 to 06:20 EST). On AC.
- Storage: crash matrices run in a private tmpfs folder (`--tmp /dev/shm`, mode 0700, deleted
  afterwards). An earlier real-world run on the btrfs home copied the whole module tree with fsync for
  every case. It wrote about 72 GB, by its I/O counter, before I stopped it; about 88 GB with the
  run stopped before it. That is why `--strata` and `--tmp` exist.

## Outstanding risks and unknowns

1. **Trial watchdog on this Mac (Likely, unconfirmed).** Aura arms it through WD2 on T6050. If arming
   fails, a hung trial needs the power button, and guarded's auto-return does nothing. The Stage 1
   log (`/chosen/aurora,stage1-log`, in RAM) would show `WDT: boot watchdog armed`.
2. **Watchdog adoption.** Whether Linux's `apple-watchdog` adopts the running WD2 timer is unproven.
   If not, a healthy trial resets at about 178 s. That is safe, and verify-boot's uptime row shows it.
3. **Auto-return drill.** Validate it once: leave a guarded trial idle for 16 minutes without `keep`.
   It should restart into 58 by itself.
4. **Boot-args room.** The iBoot boot-args room for ` aura-trial` is unknown. Without room the trial
   silently becomes a default start: safe, and verify-boot says BACK.
5. **Real vfat driver: rehearsed in QEMU, not on this ESP.**
   - The new write order has no hazardous state in any prefix or reorder cut (`research/vfat-rehearsal.md`).
   - Folder removal uses the same hold but was not rehearsed.
   - The raw reader and the guard have not yet read the real ESP; `raw-esp` is the first supervised step.
   - The guard fails closed: existing damage anywhere on the ESP blocks ktrial until `fsck.fat` repairs it.
   - It cannot stop other ESP writers (runbook above). The earlier owner
   trial of `stage2-focus2.bin` did spend its marker on this ESP, and the ESP sits on a 4096-byte-LBA
   NVMe at a 4 KiB-aligned start (sysfs, read-only).
6. **Service effects in the trial.**
   - speakerguardd-v2 may write self-check records for the new release.
   - Touch ID is off in guarded.
   - eyelinux-status/vulkan/boost/auto, DSH and `ilinux-touchid` are pinned to 58 and refuse.
   - `eyelinux-thermal-light` falls back to the vendor thermald.
7. **Package constraints are not enforced:** kernels are unpacked, not pacman-installed.
   `avd-fw>=0.1.aurora4`, `aurora-stage2-trial` and `aurora-userpages` are not installed. The gates
   report them.
8. **No J716c or M5 Max qualification upstream for any candidate.** 79 still carries the whole
   58-to-71 delta (4835 commits) and hides SME. The default 84 graphics path needs matching
   Mesa. The [private 84 rehearsal](research/kernel-84-legacy.md) instead uses only
   `guarded-legacy` with the existing Mesa. That experimental bundle is on tmpfs and will
   disappear at reboot. It is on hold and is excluded from the five validated plans.
9. **Supply chain.** Builds 56, 57, 58 and 61 were published twice under one name with different
   digests. Always pin by digest. 79 and 84 are consistent.
10. **v9 fallback not checked offline.** `stage2.bin.v9` can't be checked offline (ESP is root-only).
    The live gate checks its body and warns.
11. **Firmware.** Don't update macOS firmware during this work: 27.2.1 needs Aura b21's display pins.
    b20 knows 27.2.

## Provenance of this work

Previous state used: `STATUS.md`, `kernel/` (`prepare.py`, `trial-71` pinned manifest
`5ad95089…`, `loaders-58-71`), `~/ilinux` tools at the apply-v10 pins, `/etc/ilinux/update-v10.json`
(`6aaeb500…`). Research subagents produced the two reports under `research/` from public sources
(1 and 12 GitHub API requests).
