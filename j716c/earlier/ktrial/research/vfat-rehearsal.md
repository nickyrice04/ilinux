# Real Linux vfat rehearsal of ktrial's marker publication (design, predictions, results)

Status 2026-12-21 07:45 EST: **run once, in the coordinator's slot** (07:10 to 07:48 EST, msg_4150497d0bc3),
07:10:12 to 07:10:37, exit 0. P1 to P10 all confirmed; nothing refuted. Results are in section 8. The
coordinator replayed every exported state through Aura's real reader (section 8.4). That replay corrected one
conclusion of mine: an inconsistent marker is not "unreadable", Aura acts on its bytes. The corrections in
section 9 are implemented and tested in the private copy `work/next` (merge pending; msg_9e58a254fad6).

Code: `summit/kernel/work/vfat/` (`init.c` guest PID 1, `rehearse.py` harness, `wlog.py` write-log replay,
`fatcheck.py` checker, `scenarios.py` disks and jobs, `fatwriter.py` = `tests/fatwriter.py` byte-identical,
sha256 `a4d674b5…`). Shared `ktrial/` is not touched; the harness imports `fat.py` and `bootchain.py` from the
private copy `work/next/ktrial` (its `fat.py` is byte-identical to shared, sha256 `d7b0f6ef…`).

## 1. Question

`ktrial arm` publishes Aura's marker `aura-try` on the ESP (vfat, `/dev/nvme0n1p3` on `/boot/efi`, 4 KiB
logical blocks and 4 KiB clusters, `errors=remount-ro`) with `Volume.write_atomic` (`ktrial/volume.py`):

1. `open(aura-try.ktrial-tmp, O_WRONLY|O_CREAT|O_EXCL)`, write, `fsync(fd)`, close;
2. `rename(tmp, aura-try)`;
3. `fsync` of `aura-try` (open O_RDONLY);
4. `fsync` of the directory;
5. read back.

Arm runs `remove(tmp)` if a temporary exists, then `os.sync()` and `blockdev --flushbufs`, then the steps above,
then sync and flush again. Disarm and rollback (`_restore_marker`) also start by removing a leftover temporary.
The earlier report left one risk open: what real vfat does at each step when the power is cut, and whether
ktrial's next step makes a bad state worse. This rehearsal answers that with the real driver and logged writes.

## 2. What the live kernel's vfat does (source of build 58, the running kernel)

Source: `summit/sleep/upstream/src58/linux-84734bd09c79…` (aurora-silicon/linux `84734bd09c79`). The guest runs
build 79's kernel (the pinned package in `upstream/pkg-79`). No `fs/fat`, `fs/buffer.c`, `fs/fs-writeback.c`,
`fs/sync.c`, `mm/page-writeback.c` or `block/` file is in the recorded 71→84 file list
(`upstream/delta-work/files-71-84.txt`, 832 files), and no FAT or writeback subject is in the 58→71 commit list
(`fp-58-71-raw.txt`, 1,590 commits). The vfat behaviour of 79 is therefore taken to be 58's (not byte-verified:
the history clones lack trees).

| Fact (7.3 code, reworked against older kernels) | Where |
|---|---|
| `fsync` on a vfat file or directory = `simple_fsync_noflush` (data, then the inode's metadata), then every dirty FAT buffer, then **one** `blkdev_issue_flush`. | `fs/fat/file.c` L187-202, `fs/libfs.c` L1551-1586 |
| Writing an inode only updates its 32-byte entry in the directory block buffer and marks it dirty; the sync hook then writes that block and the inode's own buffer list. The root directory has no entry; its hook syncs its buffer list (the slots added or deleted in it). | `fs/fat/inode.c` L628-660, L891-950; hook called in `fs/fs-writeback.c` L1872-1884 |
| Rename over an existing name: the source's inode takes the target's slot position (`fat_attach(old_inode, new_i_pos)`), so the target's name bytes stay; the source's slots are marked deleted in a buffer listed on the directory; the target inode loses its link and, when the last reference goes, `fat_evict_inode` frees its chain. Nothing is written unless DIRSYNC. | `fs/fat/namei_vfat.c` L904-1010, `fs/fat/dir.c` L1069-1120, `fs/fat/inode.c` L688-700 |
| Freeing a chain that starts at a cluster FAT 1 already marks free is a filesystem error: `fat_free_clusters: deleting FAT entry beyond EOF`; with `errors=remount-ro` the volume becomes read-only. | `fs/fat/fatent.c` L559-580, `fs/fat/misc.c` L21-42 |
| `sync()`, `syncfs()` and `BLKFLSBUF` (`blockdev --flushbufs`) write vfat's dirty buffers but send **no cache flush**: vfat has no `->sync_fs`, and `sync_filesystem`, `ksys_sync` and `fs_bdev_sync` never call `blkdev_issue_flush`. | `fs/sync.c` L30-107, `fs/super.c` L1528-1545, `block/ioctl.c` L513-529 |

## 3. Predictions (to be confirmed or refuted by the run)

- **P1 (cross-link window).** If the temporary's slots and the marker's slot are in different 4 KiB directory
  blocks, a cut after step 3 and before step 4 leaves `aura-try` and `aura-try.ktrial-tmp` pointing at the same
  cluster. In one block, step 3's block write carries both changes and no such state exists at step boundaries.
- **P2 (ktrial makes P1 worse).** On that state ktrial's next step removes the temporary, which frees the shared
  cluster under the marker; the next rename over or removal of the marker frees it again, Linux reports
  `deleting FAT entry beyond EOF`, and the ESP goes read-only (`errors=remount-ro`).
- **P3 (inherent window inside one fsync).** The temporary's fsync writes its data, then its directory block,
  then FAT 1 and FAT 2, then flushes. A cut between the directory block and the FAT leaves the temporary
  pointing at a cluster the FAT marks free (a prefix state, no reordering needed). Removing that temporary
  later hits the same filesystem error. Userspace cannot reorder writes inside one fsync.
- **P4 (no barrier from sync).** `sync`, `flushbufs` and `syncfs` write the dirty blocks but send no cache
  flush: no FLUSH entry in the log and no change of the guest's flush counter (probe disk SP); only `fsync`
  flushes, and it does so even when nothing was dirty.
- **P5 (proposed order).** Keeping the old marker open across the rename, then `fsync(dir)`, then `fsync(marker)`,
  then closing the old marker and syncing again, leaves no cross-link and no reference to a free cluster in
  any cut after the temporary's fsync, for both layouts (scenarios G and H against B and D).
- **P6 (in-place).** Rewriting a same-size marker in place (`pwrite`, `fsync`; scenario I) writes the data block
  and the directory block only, never the FAT; every state is consistent, and Stage 1 reads old or new.
- **P7 (case).** Rename over an existing short-name-only `AURA-TRY` keeps that name on disk; Stage 1 (case-
  insensitive, `ktrial.fat` model) still finds the marker.
- **P8 (closing P3 from userspace).** Until the temporary's inode is written, its directory entry still says
  cluster 0 (`vfat_add_entry(..., 0, ...)`, `fat_add_cluster` only marks the inode dirty). An `fsync` of the
  directory after writing the temporary and before its own `fsync` therefore makes the FAT allocation durable
  first; the later entry write can then only point at an allocated cluster (scenarios J, K, L).
- **P9 (removal).** `unlink` + `fsync(dir)` writes the directory block, then the freed FAT entries, in one flush
  epoch, so a reordering device can keep the free without the deletion. Holding the file open across the unlink
  delays the free to the close (eviction); `fsync(dir)`, close, `fsync(dir)` then orders them (scenario L).
- **P10 (whole corrected sequence).** With P5, P8 and P9 together, no state of the whole arm (prefix, reorder or
  step boundary) has a cross-link or a reference to a free cluster (J, K, L against B, D, F).

## 4. Method

- **Machine.** QEMU 11.2.0 built in `summit/sleep/build/qemu-src` (used read-only), `virt` with GICv3, TCG only
  (`-accel tcg,tb-size=256`, `-cpu max,pauth-impdef=on,sve=off,sme=off`), 1 vCPU, 768 MiB, `-nodefaults`, no NIC,
  no display, serial on stdio. Kernel: build 79's `vmlinuz` (raw arm64 Image, 16K pages, sha256 `1f4e61a9…`),
  `earlycon console=ttyAMA0 rdinit=/init panic=-1 loglevel=3 printk.time=1 mitigations=off` (the console only
  carries emergencies, so kernel text cannot split the guest's result lines). 79's virtio-mmio is a
  module (`virtio_mmio.ko`, sha256 `f4b0beda…`, no dependencies); virtio-blk, vfat, cp437 and ascii are built in.
- **Guest.** A static C PID 1 (`init.c`) runs a job file line by line: mount with the live options
  (`noatime,fmask=0077,dmask=0077,codepage=437,iocharset=ascii,shortname=mixed,errors=remount-ro`), the exact
  syscalls of `write_atomic`, `_fsync_file`, `fsync_dir`, `remove`, `digest_uncached`, `sync`, `BLKFLSBUF`,
  reads, listings and `/proc/mounts`. After every job line it drains `/dev/kmsg` and prints each new kernel record
  as `KMSG <disk> <job line> <level> <text>`, so every FAT message is tied to the call that caused it. Every mark
  also prints the guest block layer's own counters (`/sys/block/vdX/stat` flush requests, `vdX1` write
  requests), which count the flushes the guest sent even where QEMU skips a flush with nothing new to write.
  Periodic writeback is off (`vm.dirty_writeback_centisecs=0`), so only what
  a step forces reaches the disk; arm's own steps take milliseconds against the live 30 s expiry, so this is the
  realistic order. The guest never syncs on its own and powers off without syncing.
- **Disks.** One virtio-blk disk per scenario (`logical_block_size=physical_block_size=4096`, `write-cache=on`
  so the guest sends flushes), each a sparse file on private tmpfs: MBR, partition 1 = 300 MiB FAT32 made by
  `mkfs.fat -F 32 -S 4096 -s 1` (76,8xx clusters, so FAT32 by cluster count as Aura's rust-fatfs decides),
  partition 2 = 1 MiB of step marks. Preconditions are written on the host by the ktrial test writer, so slot
  placement is exact.
- **Write log.** Every disk sits behind QEMU's `blklogwrites` filter (dm-log-writes format, 4 KiB log
  sectors, super block updated after every entry): each block write and each FLUSH, in order. A `mark NAME` job
  line writes one block to partition 2 with O_DIRECT, which places step boundaries in the same log.
- **Crash states.** From the log, `wlog.py` rebuilds, in memory, every state a power cut allows: a write is
  durable once a later FLUSH completed; of the writes since the last FLUSH the device kept either an in-order
  prefix (*prefix* states; *mark* states are the prefix at each step boundary) or any subset (*reorder* states,
  a volatile cache that reorders; exhaustive up to 10 writes per flush epoch, else 512 seeded samples).
- **Checks per state.** `fatcheck.py` (independent): cross-linked clusters, chains reaching free clusters,
  sizes, FAT 1 against FAT 2, lost clusters, structural errors. `ktrial.fat` + `bootchain.stage1_marker`: what
  Aura's Stage 1 reads (and what ktrial's raw check would refuse). A Linux-style read of the marker (first
  cluster from the entry, as vfat reads it). `fsck.fat -n` on every distinct step-boundary state and up to six
  hazardous representatives per disk (scratch copy on tmpfs, restored after each run), and `fsck.fat -a` on a
  private copy of up to four hazardous states per disk (what an automatic repair leaves for Stage 1 and Linux).
- **Recovery boot.** Up to 28 hazardous states (at most 2 per scenario with different flags, step boundaries first) plus a clean
  control are written out as new disks; a second boot runs what ktrial does next: remove a leftover temporary
  (`unlink` + `fsync(dir)`), then either publish the marker again (when it still reads as before the arm) or
  `_restore_marker` (publish the preimage, or remove the marker when there was none), then sync, flush, read,
  `/proc/mounts`, unmount. The serial log gives each call's errno and the kernel's FAT messages; the write log
  and checker give the resulting image.

## 5. Scenarios (cuts boot)

| Disk | Layout before arming | Sequence |
|---|---|---|
| SA | marker `aura-try` (`spent…`) in root block 1; temporary will land in block 1 | today's arm |
| SB | marker in root block 1, block 1 full, deleted slots at the start of block 2 (temporary lands there) | today's arm |
| SC | no marker, one block | today's arm (first marker) |
| SD | no marker; a 2-slot hole in block 1 (new `aura-try` lands there), temporary in block 2 | today's arm |
| SE | marker spelled `AURA-TRY` (short name only) | today's arm |
| SF | marker plus a stale `aura-try.ktrial-tmp` (`armed…rehearsal-0`) | today's arm, which removes it first |
| SG | as SB | proposed order (P5) |
| SH | as SD | proposed order, first marker |
| SI | as SA | proposed in-place rewrite (P6) |
| SJ | as SB | complete proposed order: P8 (directory fsync before the temporary's) + P5 |
| SK | as SD | complete proposed order, first marker |
| SL | as SF | complete proposed order, the stale temporary removed while held open (P9) |
| SP | no marker | P4 probe: before each of `sync`, `flushbufs`, `syncfs` and `fsync` a new 8 KiB file leaves dirty data and metadata; the guest's flush counter is read at every mark (no recovery boot) |

All names and contents are synthetic: `armed\naurora/rehearsal-a.bin\n`, `spent\naurora/rehearsal-0.bin\n`
(same length), `aurora/stage2.bin` and `aurora/rehearsal-a.bin` filler data, `F001…`/`G001…`/`pad1` fillers.

## 6. Bounds and safety

- Only in the assigned slot (`--not-before 07:10 --deadline 07:48`, America/New_York); a boot that cannot end
  before the deadline is refused, and a running one is killed at it.
- On AC only (`macsmc-ac/online`), SoC die below 80 °C to start (the lab's convention), killed at 85 °C on two
  readings in a row or if AC drops (polled every 0.5 s). `nice 19` for the harness, gcc, mkfs/fsck, zstd and QEMU; one QEMU at a time; 1 vCPU; 768 MiB.
- Work folder: a new private folder under `/dev/shm` (mode 0700, RAM only, no swap on this machine); the
  harness refuses anything else and stops above 150 MiB of tmpfs use. Disk writes: evidence only, capped at
  5 MiB in `summit/kernel/evidence/vfat-rehearsal-20261221/`.
- No privilege, KVM, host mounts, network, EFI variables, `/dev/watchdog` or live block device; nothing is
  written outside the tmpfs folder and `summit/kernel`. Shared `ktrial/` is not modified.

## 7. Reproduce

```
cd summit/kernel/work/vfat
W=$(mktemp -d /dev/shm/vfat-rehearsal.XXXXXX)
python3 -I -B rehearse.py plan --work "$W"                    # prints the scenarios; no side effects
python3 -I -B rehearse.py all --work "$W" --not-before 07:10 --deadline 07:48
# a rerun of build (or all) clears the folder's earlier cuts/recovery; recovery alone rebuilds only its own boot
# debugging a boot: rehearse.py boot --work "$W" --name cuts --append-extra loglevel=8
# re-analyse later from the exported logs and images (zstd -d) with: rehearse.py analyse --work ... --name cuts
```

## 8. Results

Run 2026-12-21 07:10:12 to 07:10:37 EST: `rehearse.py all --work /dev/shm/vfat-rehearsal.ugReUm --not-before
07:10 --deadline 07:48`, exit 0. AC on; SoC 66.1 °C at the start, peak 67.3 °C (cuts boot) and 67.8 °C
(recovery boot); each boot 5.0 s, guest finished, no panic; tmpfs use 21 MiB and 52 MiB. The only boot warning
is `pci-host-generic 4010000000.pcie: Memory resource size exceeds max for 32 bits` (the virt board's 64-bit
PCI window; unrelated). Every mount showed the live options. Evidence (1.6 MiB, zstd):
`evidence/vfat-rehearsal-20261221/`: both reports (`cuts-report.md`, `recovery-report.md`), analyses, serial logs,
jobs, QEMU command lines, every write log and every final image; `EXPORT.json` lists their hashes.
`rehearse.py analyse` rebuilds every state from those files.

Flags: *hazardous* = a cluster shared by two entries (`cross`), a chain that reaches a free cluster
(`free-ref`), a bad chain or a size mismatch: the states in which vfat's next free of that chain fails.
`lost` (allocated, unreferenced) and `fat-mirror` (FAT 2 differs from FAT 1) alone are benign: Stage 1 and
Linux read a consistent marker and `fsck.fat` reclaims or copies.

### 8.1 Cuts boot (13 disks)

| Disk | Sequence | Writes | Flushes | Distinct states | Hazardous: mark / prefix / reorder | Final image |
|---|---|---|---|---|---|---|
| SA | today, one block | 9 | 5 | 25 | 0 / 1 / 5 | ok, armed |
| SB | today, two blocks | 10 | 5 | 26 | **1** / 3 / 6 | ok, armed |
| SC | today, first marker | 7 | 5 | 19 | 0 / 2 / 2 | ok, armed |
| SD | today, first marker, two blocks | 8 | 5 | 20 | **1** / 2 / 2 | ok, armed |
| SE | today, `AURA-TRY` | 9 | 5 | 25 | 0 / 2 / 4 | ok, armed |
| SF | today, stale temporary | 13 | 6 | 40 | 0 / 2 / 8 | ok, armed |
| SG | P5 only | 10 | 6 | 23 | 0 / 2 / 2 | ok, armed |
| SH | P5 only, first marker | 9 | 5 | 22 | 0 / 2 / 2 | ok, armed |
| SI | in place (P6) | 3 | 3 | 5 | **0 / 0 / 0** | ok, armed |
| SJ | P8 + P5 | 11 | 7 | 18 | **0 / 0 / 0** | ok, armed |
| SK | P8 + P5, first marker | 10 | 6 | 17 | **0 / 0 / 0** | ok, armed |
| SL | P9 + P8 + P5, stale temporary | 15 | 9 | 24 | **0 / 0 / 0** | ok, armed |
| SP | probe (P4) | 25 | 2 | 532 | 0 / 10 / 175 | ok |

- **P1 confirmed.** SB at the step boundary `file-synced` (all writes flushed): `aura-try` and
  `aura-try.ktrial-tmp` both own cluster 12 (marker entry in root block 182, temporary's slots in block 191);
  Stage 1 and Linux read the new marker. SD the same with cluster 11. One-block layouts (SA, SC, SE, SF) have no
  such boundary state.
- **P3 confirmed.** Every today-order disk has the prefix state "after write 3": inside the temporary's
  `fsync` vfat wrote the data cluster, then the directory block, then FAT 1, then FAT 2, then FLUSH
  (`created → cluster 11 (aura-try) → cluster 2 (/) → FAT1 → FAT2 → FLUSH → tmp-synced`), so a cut after the
  directory block leaves the temporary pointing at a cluster the FAT marks free. In SA and SB, reorder states
  of the replace epoch add `aura-try → free 10` (the old marker's cluster freed, the new entry not yet
  durable); `ktrial.fat` refuses to read that marker, Linux reads the old one.
- **P4 confirmed** (SP, guest counters per step: ESP write requests / cache flushes): `sync` 6 / 0,
  `flushbufs` 5 / 0, `syncfs` 5 / 0, `fsync` 5 / **1**, a clean `fsync` with nothing dirty 1 / **1**. The flush
  counter stays 0 until the first `fsync`. The unmount wrote 2 blocks and sent no flush.
- **P5 confirmed, but alone it is not enough.** SG and SH have no cross-link at any boundary (their marks show
  only `lost`), but they keep P3's prefix and reorder states (4 hazardous each).
- **P6 confirmed.** SI's `pwrite` + `fsync` writes the data cluster, then the directory block (the entry's
  time; the size is unchanged), then one FLUSH (`written → cluster 10 (aura-try) → cluster 2 (/) → FLUSH →
  file-synced`); no FAT write; in every prefix and reorder state the marker reads old or new.
- **P7 confirmed.** SE keeps the short name `AURA-TRY` on disk (`LS SE / aurora:4096 AURA-TRY:29`); Stage 1
  (`ktrial.fat`) reads `armed` after `file-synced`.
- **P8, P9, P10 confirmed.** SJ, SK and SL have no hazardous state of any kind. SJ's order:
  `created → cluster 11 (/) → FAT2 → FAT1 → FLUSH → tmp-dir-synced → cluster 12 (data) → cluster 11 (/) → FLUSH
  → tmp-synced → renamed → cluster 11 (/) → FLUSH → dir-synced → cluster 2 (/) → FLUSH → file-synced → FAT2 →
  FAT1 → FLUSH → released`: the allocation is durable before any entry points at it, and the old marker's chain
  is freed only after the new entry is durable. Their remaining non-ok boundaries are `lost` only (a temporary
  entry with cluster 0, or the held old cluster), read old or new by Stage 1 and Linux.
- **Proposed raw check** (what `free_hazards` in `proposed/fat.py` decides, run on every distinct state):
  every hazardous state refused, no benign state refused, on all twelve arm disks (SA: 6 / 0 / 0 / 19 as
  hazardous refused / passed / benign refused / passed; SB 10 / 0 / 0 / 16; SC 4 / 0 / 0 / 15; SD 5 / 0 / 0 / 15;
  SE 6 / 0 / 0 / 19; SF 10 / 0 / 0 / 30; SG 4 / 0 / 0 / 19; SH 4 / 0 / 0 / 18). The drafted ktrial code and the
  harness's reference check disagree on 0 states.
- **fsck.fat.** `-n` returns 1 on every state, cut or clean, because the volume's dirty bit (boot sector byte
  65) differs from the backup boot sector while mounted; it names the cross-link (`/aura-try and
  /aura-try.ktrial-tmp share clusters. Truncating second to 0 bytes.`) and the free reference. `-a` on a
  private copy repairs every hazardous
  state it was given to `ok`: on SB's cross state it keeps `aura-try` (armed, new) and truncates the temporary
  to size 0; on P3 states it truncates the temporary and Stage 1 reads the old marker.

### 8.2 Recovery boot (17 disks: 16 hazardous states, 1 clean control)

What ktrial does next on each state (remove the leftover temporary, then re-arm, or `_restore_marker`):

- **P2 confirmed: 16 of 16 hazardous states.** The first free of a shared or already-free chain logs
  `FAT-fs (vdX1): error, fat_free_clusters: deleting FAT entry beyond EOF` and `Filesystem has been set
  read-only`. On 14 of them it is ktrial's `unlink` of the leftover temporary; on R08 (SD's cross state, restore
  by removal) the temporary's removal frees the shared cluster cleanly and the following `unlink aura-try` hits
  the error; on R04 (SB's cross state, restore of the preimage) it is the `rename` over the marker.
- 14 of 16 then fail the re-arm with `EROFS` on `create` and `rename`; the marker stays as before the arm.
- R04 and R08 report **no failed syscall**, so ktrial today would print success; the ESP is read-only for the
  rest of that boot. On R04 the restore still reached the disk (final image ok, marker reads `spent`), and the
  restore itself passed through a new cross-link (cluster 10) because it uses today's order.
- 6 final images keep `fat-mirror` (R02, R07, R11, R13, R15, R17: reorder sources whose FAT 2 differed).
- Control R03 (SA's clean `file-synced` state, restore of the preimage): no FAT message, read-write, final ok.
- Every disk logs `Volume was not properly unmounted` at mount, as after any power cut.
- The proposed raw check on R04's 26 states: hazardous refused 22, passed 0; benign refused 0.

### 8.3 What this means for a live arm

Each today-order hazardous state needs a power loss in a window of a few milliseconds during `ktrial arm`,
`disarm` or `rollback`, on a machine with a battery. The next start stays one of the two allowed ones (8.4):
the default, or the planned trial while our armed marker is on the disk. The real damage is ktrial's next
step. It turns a silent inconsistency into a read-only ESP in the middle of an operation, on two paths without
reporting an error. The corrections in section 9 close both.

### 8.4 What Aura really reads (the coordinator's replay, msg_284a5d3f72fb)

The coordinator replayed all 884 exported states through the exact Aura b19/b20 Rust reader and FAT code. The
states were the prefix, mark and reorder states of both boots. Each replay included a second start
(`summit/bootlab/aura/cuts.py`, result `summit/bootlab/aura/cuts-ehb4ij56/result.json`, 7.4 s):

- In **33 states** `ktrial.fat` refuses the marker (its chain reaches a cluster the FAT marks free), but
  Stage 1 reads real marker bytes from that cluster. Aura's reader, like Linux vfat, reads a one-cluster file
  from its first cluster without consulting the FAT.
- **25 of them were armed** (R04: 19, R08: 4, R03: 2). All 25 spent the marker and loaded the synthetic trial.
  They are all recovery-boot states, after ktrial's restore or temporary removal.
- **8 were spent** (SA, SB, SE, SF: 2 each). Aura started the configured image.
- **All 884 second starts chose the configured image.**

So I1 holds (a trial start only while our armed marker is on the disk). However, "ktrial.fat cannot read the
marker" never means "not armed". My earlier wording here, that Stage 1 treats such a marker as unreadable and
boots the configured image, held only for the strict model, not for Aura. R03 is the clean control: it shows
that today's restore order alone can create the armed-in-a-free-cluster state.

### 8.5 Delayed recovery: what happens while nobody repairs the ESP

This follows from the source and the replay. It was **not** rehearsed.
- **While the entry points at a free cluster:**
  - Linux and Aura read the marker's bytes. If they are armed, the next start runs the planned trial and Stage 1
    writes `spent` into that free cluster, which harms nothing.
  - Any ESP writer can allocate that cluster: a kernel or Aura update, `mkinitcpio` or update hooks, a user's
    copy, or ktrial itself creating a temporary.
- **Once a writer has allocated it:**
  - `aura-try` becomes a cross-link with that writer's file and reads that file's bytes. In practice it is then
    no longer armed: Stage 1 sees no `armed\n` line and starts the configured image.
  - A later free of `aura-try` (ktrial without the guard, `rm`, any tool) frees the other file's chain from
    that cluster on. vfat reports nothing, because the chain is valid.
  - The next allocation then overwrites that file's data. If the file is a boot file (`aurora/stage2.bin`, the
    v10 payload, a trial payload), a later default start can fail. That is worse than a read-only ESP.
- **Rule:** after any power loss during a ktrial ESP step, run the raw check before anything else writes to the
  ESP, and repair the ESP with `fsck.fat` while it is unmounted. Until then, treat the marker as possibly armed.
  The guard in section 9 refuses every ktrial step in this situation, but it cannot stop other writers.

## 9. Corrections for ktrial (confirmed by section 8)

Drafted at 05:39 as patches (`work/vfat/proposed/`, kept as the record of the first draft). At 07:30 they were
applied to the private copy `work/next` and hardened as the coordinator asked (msg_9e58a254fad6,
msg_284a5d3f72fb); see 9.1. Fault point names are unchanged, so `tests/crash_matrix.py` and the unit tests keep
working.

1. **Order of `Volume.write_atomic` and `Volume.remove`** (`volume-vfat-order.patch`, 108 lines; P5 + P8 + P9,
   proven by SJ, SK, SL): create and write the temporary, `fsync(dir)`, `fsync(tmp)`, close; open the existing
   target `O_RDONLY|O_NOFOLLOW` (regular files only) and hold it; rename; `fsync(dir)`; `fsync(target)`; close
   the held target; `fsync(target)` again. `remove`: hold, unlink, `fsync(dir)`, close, `fsync(dir)`. All
   userspace; on the root filesystem the extra `fsync` calls only cost time. Same-size in-place rewriting (P6)
   is also safe but only applies when old and new markers have the same length, so the general order is preferred.
2. **Raw check before freeing on the ESP** (`fat-free-hazards.patch`, 44 lines, and `engine-remove-tmp.patch`,
   118 lines): `fat.free_hazards(fat, path)` reports a broken chain or any cluster shared with another entry;
   `Engine._guard_free` (live only) flushes, reads the raw ESP and refuses with `fsck.fat` advice; `_remove_tmp`
   replaces all seven `if exists(tmp): remove(tmp)` sites, and the marker is checked before arm's
   `write_atomic` and before `_restore_marker` replaces or removes it. Validated above against every state (0
   hazardous passed, 0 benign refused, 0 disagreements).
3. **`os.sync()` and `blockdev --flushbufs` are not barriers on vfat** (P4). `Volume.sync_all` ("every
   filesystem's dirty data and metadata reach the disk") and `Engine.flush` / `system.flush_esp` (upstream's
   `flush_esp`, sync + `BLKFLSBUF`) put the ESP's blocks only in the device's volatile cache; a raw read-back
   after them proves content, not durability. Every ESP write in ktrial is already followed by its own
   `fsync`, so nothing is lost today, but the docstrings and runbook overstate it. Where a barrier is meant,
   add `fsync` of the ESP root directory after `flush_esp()`: vfat always sends one cache flush for it, even
   with nothing dirty (P4: clean `fsync` 1 / 1).
4. **The sandbox crash matrix cannot see these states.** Its actions (`crash`, `torn`, `crash-unrenamed`,
   `crash-both`) model files and names, not clusters, so I1 to I4 passing there says nothing about P1 and P3.
   This rehearsal is the evidence for the cluster layer; rerun it (section 7) after any change to `volume.py` or
   the arm sequence.

### 9.1 As implemented (private copy `work/next`, 2026-12-21 07:30 to 07:45 EST)

- **Order** (`volume.py`): as correction 1. `rmdir` also holds the folder open across the removal (the same
  eviction mechanism; not rehearsed). The unit tests `VfatOrderTests` record the exact syscalls of
  `write_atomic` (replace and new), `remove` and `rmdir`, and compare them with the order SJ, SK and SL
  rehearsed.
- **Check** (`fat.hazards`, `fat.free_hazards`): one fail-closed pass over the whole raw volume. Any of these
  is a reason to refuse:
  - a wanted path that matches more than one entry (ambiguous);
  - a wanted path missing when it must exist;
  - a chain that is broken (free, bad or out-of-range entry, loop, first cluster outside the data area) or
    shorter than its size;
  - a size without a cluster;
  - a cluster shared by two owners, among files, folders and the root directory's own chain;
  - a folder reached twice (a loop to an ancestor or the root, or an alias), a folder without a cluster, or
    nesting deeper than 32;
  - an I/O error or short read;
  - any byte that differs when every read is repeated.

  Entries are told apart by slot (directory and index), never by dataclass equality, so byte-identical
  duplicates are caught. `HazardTests` builds each case on `mkfs.fat` images (FAT32 and FAT16).
- **Guards** (`engine.py`):
  - `install`, `arm`, `disarm` and `rollback` start with a live preflight over every path the plan touches: the
    marker, the payload, the trial Stage 2, their temporaries and the slot folder. On any reason they refuse
    **before changing anything**, and the message says to treat the marker as possibly armed, to repair with
    `fsck.fat` before any other writer, and why.
  - Every free is guarded again right before it: removing a temporary or payload file, replacing or removing
    the marker, and removing the slot folder.
  - When `arm`'s raw verification fails and the marker cannot be freed safely, `arm` says the marker may still
    be armed, instead of claiming a restore.
  - An unreadable raw ESP refuses every operation. Before this change, `disarm` ignored it.
  - `raw-esp` (and `arm`'s verification) gained a row checking all the plan's paths. `EngineGuardTests` covers
    refusal before any change for every operation, an unreadable device, a full cycle with every guard on, and
    the arm path.
- **Tests on the combined code:** 72 unit tests passed (1 skipped: no eye71 bundle in the private copy). The
  synthetic power-cut matrix gave 367 cases, 0 failures (55 s on tmpfs). The eye84 guarded-legacy real-world
  dry run passed.
- **Final, merged** (2026-12-21 08:19 EST, shared tool `d6e7c4ad830d…`, `evidence/merge-d6e7c4ad830d.json`): 73
  unit tests in the shared tree, none skipped. Matrix 367 cases, 0 failures. Sandbox volumes no longer call the
  host's `sync()`, so a tmpfs matrix writes 0 bytes to storage. A guard replay of all 884 exported states
  (`work/next/tools/replay_guard.py`, `work/next/evidence/replay-guard-884-final2.json`) gave the same states,
  marker bytes and strict-view flags as the coordinator's Aura replay (8.4).
  - Every one of the 33 broken states is refused, including the 25 armed ones Aura would have started.
  - 282 states are refused in all; 249 of these refusals are for damage outside the marker (temporaries and probe
    files), as fail-closed requires.
  - Whenever the guard passes, ktrial and Aura read the same marker bytes.

Not tested: Aura on a cross-linked marker that an unrelated writer has reused (8.5). `fsck.fat -a` on the real
ESP. The guards against the real `/dev/nvme0n1p3` (root only; first supervised use: `raw-esp`).
