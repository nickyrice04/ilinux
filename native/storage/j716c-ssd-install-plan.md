# Omarchy on the internal SSD: install plan, December 3, 2026

**Status, December 3.** Steps 1–3 are done: the backup was confirmed and the partitions exist
(see "Space made"). Step 4's offline pieces are built: the install kit (it passes its VM test),
the sender mode for a first SSD boot over USB1 (step 5b), the Stage 1 boot object with its
Recovery script, and an SSD benchmark against macOS. Nothing in the boot policy or Recovery has
changed. Every step
marked **Owner approval** waits for the owner's explicit yes at that step. macOS stays the
default startup disk throughout.

**Owner's decisions, December 3:**
- 1.5 TB for Linux;
- btrfs, no encryption for the first install;
- Stage 1 on the Lab volume;
- direct boot.

**Docker cleanup, December 3 (owner's choice).** Docker Desktop's containers, images and build
cache were deleted; its 7 volumes (2.2 GB) were kept. That freed 44.7 GB: Docker's disk image
went from 49 GiB to 6.9 GiB on disk.

The goal is a persistent Omarchy on the internal SSD that boots without the M1:
- kernels, device trees and Aura's Stage 2 are updated from Linux itself;
- the USB1 path stays available as a fallback and for risky experiments.

## Why a partition

The owner asked whether a partition is the best way for Linux to use the SSD. It is, here:

- **Linux cannot live inside APFS.** It has no reliable read-write APFS driver. Every internal
  APFS volume on this Mac is also encrypted with keys the Secure Enclave holds
  ([space note](internal-ssd-space-2026-12-02.md)). A Linux root in a disk image or loop file
  on the macOS side would depend on exactly that, so it is ruled out.
- **The boot chain needs a partition anyway.** Aura's Stage 1 loads Stage 2 from an EFI system
  partition (FAT32), and Stage 2 loads the kernel, device tree and initramfs from the same
  partition.
- **A partition gives Linux the SSD as it is:** native NVMe speed, its own filesystem features
  (permissions, snapshots), and no dependency on macOS's volumes.
- **An external drive** could hold the root, but it adds a cable and a drive to every boot, and
  Stage 1 would still live on the internal SSD. It suits a test, not a daily system.

The cost of partitions is fixed sizes. The plan keeps that cost low: Linux goes directly
after the APFS container, on btrfs (which can shrink and grow while mounted), and the shared
partition is left for later. Moving space back to macOS still means removing or rebuilding the
Linux partitions (see Undo).

## The disk today (measured December 3, read-only)

| Partition | Offset | Size | Holds |
| --- | ---: | ---: | --- |
| disk0s1, Apple_APFS_ISC | 24,576 B | 576.7 MB | boot support (Apple) |
| disk0s2, Apple_APFS (container disk3) | 576,741,376 B | 1,995.2 GB | Macintosh HD, its Data volume, Preboot, Recovery volume, the iLinux Boot Lab (system and data) |
| disk0s3, Apple_APFS_Recovery | 1,995,742,478,336 B | 5.4 GB | Apple's recovery system |

- The container used 480.4 GB, with 1,514.8 GB not allocated; the Data volume held 387.3 GB and
  the Lab volumes 42.0 GB. After the Docker cleanup it uses **435.7 GB** (1,559.4 GB not
  allocated).
- The container ends exactly where the Recovery partition begins, so there is no free space
  outside it yet.
- The SSD uses 4,096-byte blocks.
- Today's Linux kits turn the SSD controller off in the device tree and refuse its driver, on
  purpose.

Shrinking the container opens a gap between its new end and the Recovery partition. The Linux
partitions go into that gap, and the Recovery partition stays where it is.

## Space made, December 3 (step 3 done, with the owner's approval)

The owner confirmed the external backup, a purgeable Time Machine snapshot on the Lab's data
volume was deleted (it had pinned the container's minimum size at 1.58 TB), and macOS's own
tool then shrank the container while macOS ran:

```text
diskutil apfs resizeContainer disk0s2 493017997312 <EFI system type> ESP 2147483648 <Linux filesystem type> Linux 0
```

It took about 50 minutes, mostly moving data down below the new end. It checked the container
first ("appears to be OK"; it reported and skipped a few minor deferred repairs of file flags).

| Partition | Offset | Size | Contents |
| --- | ---: | ---: | --- |
| disk0s1, Apple_APFS_ISC | 24,576 B | 576.7 MB | unchanged |
| disk0s2, Apple_APFS | 576,741,376 B | 493,017,997,312 B | macOS and the Lab: 427.9 GB in use (86.8%) |
| disk0s7, EFI system partition | 493,594,738,688 B | 2,147,483,648 B (2 GiB) | an unnamed FAT32 file system that diskutil wrote when it made the partition; macOS has not mounted it |
| disk0s4, Linux filesystem | 495,742,222,336 B | 1,499,866,038,272 B | no file system |
| free space | 1,995,608,260,608 B | 134,217,728 B (128 MiB) | was an empty booter that diskutil adds after a large unrecognized partition; removed with the owner's approval (`diskutil eraseVolume "Free Space" dummy disk0s5`); the Linux partition can grow into it |
| disk0s3, Apple_APFS_Recovery | 1,995,742,478,336 B | 5.4 GB | unchanged |

The partitions' identifiers are not recorded here. The install tool reads them from the disk.

**Alignment.** diskutil put both new partitions directly after the container. They start on
128 KiB boundaries, 640 KiB past a 1 MiB boundary, so not on the 1 MiB boundaries the target
layout below asked for (corrected December 3; an earlier version of this note said 1 MiB).
This SSD's logical block is 4 KiB, and btrfs aligns its own blocks and nodes from the start
of the partition, so every write stays aligned. Nothing needs to move.

**What macOS shows (checked December 3).**
- Storage settings now lists a 494 GB drive, because macOS counts only the APFS space it
  manages. Macintosh HD and the iLinux Boot Lab share the 493.02 GB container. The Lab takes
  37.3 GB: 13.8 GB for its system volume and 23.5 GB for its data volume.
- The EFI and Linux partitions never appear in Storage settings, and they won't after the
  install either: macOS doesn't mount EFI partitions, and it cannot read btrfs. `diskutil list`,
  or Disk Utility with View > Show All Devices, shows the whole 2.0 TB disk.
- Storage settings counts purgeable files as free, so it shows about 98 GB free.
  `diskutil apfs list` shows 64.4 GB not allocated.

**Space the Lab doesn't use.** The Lab's data volume holds two leftovers from November 30:
- 11 GB of Apple Intelligence models that its macOS downloaded
  (`/System/Library/AssetsV2/com_apple_MobileAsset_UAF_FM_GenerativeModels`);
- a 2 GiB `sleepimage` in `/private/var/vm`.

The Lab only starts Stage 1 now, so neither is used. SIP marks the models folder `restricted`,
which means macOS can't delete it. Step 6's Recovery visit can, if the owner approves; that gives
macOS about 13 GB back.

## Target layout (recommended)

| Partition | Size | Format | Use |
| --- | ---: | --- | --- |
| disk0s1 | unchanged | APFS | Apple boot support |
| disk0s2 | about 493 GB (from 1,995 GB) | APFS | macOS and the Lab: 435.7 GB in use after the Docker cleanup (about 88% full) |
| new: EFI system partition | 2 GiB | FAT32 | Aura Stage 2, kernels, device trees, initramfs images |
| new: Linux root | 1.5 TB (1,500,000,000,000 B) | btrfs | Omarchy: subvolumes for the root, home and snapshots; compressed |
| disk0s3 | unchanged | APFS | Apple recovery |

Each new partition was to start on a 1 MiB boundary; see Alignment above for where they landed.

**Split.** The owner chose 1.5 TB for Linux. That leaves macOS a container of about 493 GB.
After the Docker cleanup it is about 88% full (about 57 GB free). That is a little under the 15%
headroom the space note asks for, which the owner accepts.

**Swap.** zram rather than a swap partition. Suspend is not qualified yet, so nothing needs
disk swap.

## How it boots

1. **iBoot** starts the boot volume chosen at startup, as now.
2. **Stage 1** (Aura, installed once from Recovery, as the Lab's is today) reads its embedded
   configuration, which names the EFI partition, and loads Stage 2 from it.
3. **Stage 2** (our Aura 1.0.0b19 build with this board's display row, built with `ESP_STAGE2=1`,
   as kits v8 and v9 already are) carries a `boot=` line. That line names the kernel, device
   tree and initramfs files on the EFI partition, and `chosen.bootargs` names the Linux root.
4. **Linux** mounts the btrfs root from the SSD.

Changing kernel work after the install:

- **A new kernel, device tree or initramfs:** copy the files to the EFI partition from Linux and
  reboot. Aura's install guide: updating ESP Stage 2 or kernel files does not require 1TR.
  The last good files stay beside the new ones.
- **A new Stage 2:** also a file on the EFI partition, replaced from Linux.
- **Stage 1** changes only with a Recovery visit, which this design rarely needs.
- **The USB path stays,** in three ways:
  - **On request.** An `aura-proxy` file at the root of the EFI partition, created from Linux,
    makes Stage 1 wait 15 s for the M1 on the next boot; deleting it turns that off.
  - **A broken Stage 2.** A Stage 1 built with `LAB_PROXY=1` falls back to the M1 when no
    payload starts (a missing or refused Stage 2). It also opens a 10 s window after a boot that
    stopped before an OS.
  - **A hung kernel.** With `DEBUGUSB_PROXY=1` (kits v8 and v9 build Stage 2 with it), the M1 can
    reboot the Mac with `macvdmtool reboot debugusb` while it reads the debug console. Stage 1
    and Stage 2 then open the 15 s window without the file or NVRAM.
- **A boot menu can come later:** Aura can start U-Boot instead, followed by systemd-boot, to
  pick between kernels at each boot.
- **Native builds:** kernels and modules can be built on the M5 itself.

Sources: `docs/j700-install.md` and `docs/boot-options.md` in Aura 1.0.0b19 (`b226aae1`), the
version kits v8 and v9 use.

## Linux side

- **SSD access.** The install kit and the installed system turn the SSD controller on
  (`nvme@45dcc0000`) and allow its driver. The community tree already describes the controller,
  and the community kernel drives it; kits v8 and v9 disable both on purpose.
- **macOS stays out of reach.** Linux can see every partition, so:
  - a udev rule hides the Apple partitions from the desktop, so nothing offers to mount them;
  - no fstab entry or tool in the image touches them, and the image has no APFS driver;
  - their contents are encrypted with keys Linux never has.
  The real risk is a partitioning mistake, so only the steps below write the partition table,
  and each refuses to touch anything it did not identify exactly.
- **The SMC clock** stays disabled, as in every kit, so Linux never rewrites the clock offset
  macOS shares.
- **Persistence changes.**
  - The installer writes a new machine ID, so the first SSD boot is not a systemd "first boot".
    No presets run, and every unit stays as it was in the tested RAM session. The base root's
    presets would otherwise enable systemd's own network and DNS services beside
    NetworkManager. The speaker units stay masked in the base root either way.
  - The account gets a real password, for login and the lock screen. The throwaway password and
    its seed file go. sudo stays password-free, as in the RAM session: the session tools call
    `sudo -n`, which cannot ask. Among them is the speaker test's lock-up path, which has to work
    whenever it runs. Narrower per-tool rules can replace this later.
  - The package guard keeps the kernel, loader, Mesa and Hyprland pinned.
  - Snapshots: the root carries snapper with a `root` configuration, and `/.snapshots` is its
    own subvolume (`@snapshots`). Nothing takes them automatically yet, because the root has no
    pacman hook for it. Until one is added, take one by hand before a package change:
    `sudo snapper -c root create -d before-<change>`.
  - Suspend stays off until it is qualified.
- **The root's contents** are the current base root (kit v9's, with the speaker kit), unpacked
  onto btrfs, plus the add-on files the kits apply today.

## Install kit (step 4), built December 3

**Confirmed in source:**
- Aura 1.0.0b19's Stage 1 reads the EFI partition on this chip: its SSD driver adopts the live
  controller between stages "as T6050 does".
- The kernel's `nvme_apple` has a T6050 entry ("M5 family … on bare metal") and adopts the
  controller session it inherits.
- The SSD driver, `apple_sart` and btrfs are modules in this kernel, so the installed system boots
  with a small initramfs.
- The base root has no initramfs generator, but it has every piece of one: bash, kmod, mount,
  switch_root, blkid and cpio.
- Aura's own install notes give the ESP Stage 2's form: newline-terminated `boot=` and
  `chosen.bootargs=` lines after the binary, and no zero terminator, because Stage 1 appends its
  own lines and then the terminator.

- **The install kit** (`build_kit.py --ssd`; private build `build/usb1-omarchy-kit-v9-ssd`,
  69,632,093 B, `c0cfbf9d…7eb3`; sender profile `ssd-install-v9`) is kit v9 with:
  - v9's device tree with the SSD controller turned on (its only change);
  - a modprobe file that no longer refuses `nvme_apple`;
  - a udev rule that hides the three Apple partitions from the desktop's disk tools;
  - the hardware report's SSD row turned around (the RAM kits expect no SSD; this kit and the
    system it installs expect it);
  - `ilinux-ssd-bench` (see SSD benchmark below);
  - the install tool and the files the EFI partition will hold: the hardware-tested v9 Stage 2
    (an `ESP_STAGE2=1` build), the kernel as `Image.gz`, the SSD device tree and their manifest.
  Regular kits carry none of this.
- **`ilinux-ssd-install`** runs in the install kit's RAM session, as root. Before it writes
  anything, it checks:
  - that the kit is the install kit and runs the kernel it carries;
  - that the speakers are locked as shipped: all ten units masked, both lock files present, no
    speaker test prepared (the copy keeps `/etc`, so lifted masks would carry over);
  - that exactly one disk holds the partition table recorded above, every partition's type,
    offset and size included (in bytes, so the sector size does not matter);
  - that both targets are as macOS left them (or `--reinstall`): no file system on the Linux
    partition, and on the EFI partition at most the empty FAT32 that diskutil wrote (it mounts it
    read-only to check).
  The dry run (no options) also builds the initramfs from the running system. The tool writes
  only with `--write`, the new password asked twice, and a typed confirmation. Writing means:
  - format the EFI partition (FAT32) and the Linux root (btrfs with `@`, `@home`, `@snapshots`;
    zstd compression);
  - copy the running root onto `@`, without its runtime state, its pacman keyring and SSH host
    keys (the installed system makes its own), or the kit's own files;
  - write `fstab` by partition ID, a new machine ID and the owner's password, and drop the
    throwaway password's seed file (sudo stays password-free; see "Linux side");
  - build the initramfs from the installed root: bash, kmod, mount, blkid and switch_root with
    their libraries, the SSD and btrfs modules with their dependencies, and an `/init` that
    finds the root by partition ID, mounts `@` and starts systemd (a failure stays on screen);
  - write the EFI partition: `aurora/stage2.bin` with its `boot=` and `chosen.bootargs=` lines
    naming the two partitions by the IDs it reads from the disk, and `aurora/v9/` with the
    kernel, tree and initramfs;
  - keep a private copy of that Stage 2 file in `~/ilinux-ssd-<time>/` for the M1's USB route
    (step 5b). It names this Mac's partitions, so it is never committed.
  It never writes the partition table. It reads the first and last MiB of each Apple partition
  before and after, and the partition table too; any difference is reported as a failure.
- **The USB route for step 5b** (sender profile `ssd-boot-v9`): the sender sends that private
  Stage 2 file as one plain image. Before arming, it checks that the file is kit v9's pinned
  Stage 2 followed by exactly its two lines. It uses the same pinned upstream sender with only
  two edits: the header rule the RAM kits already use, and a full readback of the staged image
  before the vector. The rendered digest is `dcb30832…e4fe`, for M1 review.
- **Stage 1** (step 6): built December 3 in the offline VM by
  `kernel/experiments/j716c-inline-candidate/run.py --ssd-stage1`.
  - It is Aura 1.0.0b19's lab Stage 1 (`RELEASE=1 CHAINLOADING=1 BUILTIN_LOGO=aurora LAB_PROXY=1
    DEBUGUSB_PROXY=1`). It has no display row, so the panel stays iBoot's until Stage 2 takes it,
    as in the USB1 kits.
  - Aura's `macho_boot_object.py --execute-window` wraps it with the padding aurora-installer
    applies: a 16 MiB slot, 2 MiB of alignment and the 128 MiB window.
  - The boot object is 153,190,400 B (`33ae6470…b4d1`), exactly the size of the Lab's current
    USB1 object. 151,552,000 B of it are a hole.
  - `tools/ssd-stage1/prepare.py fill` runs on macOS. It reads the EFI partition's ID with
    diskutil: the one EFI partition at the planned offset and size. It fills that ID and
    `aurora/stage2.bin` into the empty configuration block, using Aura's format in our own code,
    and writes the private object.
  - `sudo … prepare.py stage` puts the object on the Lab's data volume as
    `iLinux-SSD/ssd-stage1.macho`, owned by root (folder 0700, file 0600).
  - `tools/ssd-stage1/enroll_recovery.sh` runs in the Lab's Recovery:
    - It reuses the USB1 re-enrollment's checks byte for byte: volumes and groups, Macintosh HD
      Full, the Lab Permissive and paired, and the Kernel CTRR read.
    - It requires Kernel CTRR Disabled and never changes the policy.
    - It proves the staged object is the pinned build with only its 240 configuration bytes
      changed: zeroed again, it hashes to the pin. Those bytes must name this disk's EFI
      partition and the ESP Stage 2 path.
    - It then runs the same `kmutil configure-boot --custom-boot-object … --compress` as the
      USB1 enrollment and reads the policy back.
    - Its one-paste line, `tools/ssd-stage1/recovery-command.txt`, downloads it from commit
      `df06a5ee` and checks its SHA-256 (`73389463…bc24`) before it runs.
  - Rollback: the USB1 re-enrollment (`tools/usb1-ctrr`) puts the USB1 Stage 1 back, as long as
    its staged object (`iLinux-USB1/usb1.macho`) is still on the Lab's data volume.
    `prepare.py` doesn't touch it.
- **SSD benchmark** (`ilinux-ssd-bench`, in the install kit and the installed system):
  - It runs `benchmarks/storage_parity.py`'s matched set with storbench (built static by
    `virtualization/jobs/105-ssd-bench-build`), on a NOCOW file under `/var/tmp`, at the full CPU
    ceiling.
  - It compares the result with macOS on this Mac (`benchmarks/results/macos-2026-12-03-storage`):

    | Test | macOS |
    | --- | --- |
    | Sequential write | 8.44 GB/s |
    | Sequential read, 4 threads | 13.3 GB/s |
    | 4 KiB random read | 14.2K IOPS (1 thread), 247K (32 threads) |
    | 4 KiB write with flush, 1 thread | 7.5K IOPS |
- **VM test** (`tools/usb1-omarchy/ssd/vm_install_check.py`; result in this note's VM section
  below):
  - a sparse 2.0 TB image with this disk's partition table (512-byte sectors, the same byte
    offsets), 54 random marker blocks in the three Apple partitions and nothing else, attached
    to the VM as its NVMe drive;
  - phase 1 boots the install kit on its own kernel and root, gives the EFI partition the empty
    FAT32 macOS left, checks the refusals (an EFI partition with files, an unmasked speaker
    unit, a short password), runs the dry run and the install, and checks the result from
    inside;
  - the host then checks that data lies only in the two Linux partitions (the partition table
    and every marker unchanged), and compares the EFI partition's files byte for byte: Stage 2
    with its two lines, the kernel, the tree and the initramfs;
  - phase 2 boots the installed system from the image with that initramfs and command line, as
    Stage 2 would on the Mac (the VM's own NVMe drive stands in for Apple's), and checks the
    mounts, the account, sudo, the speaker lock, and that the first boot enabled no unit.

**VM result, December 3: PASS** (runs `j716c-ssd-install-vm-5`, `-6` and `-7`, the last on the
final kit `c0cfbf9d…7eb3`; private logs under `build/`; the kit is in the M1 hand-over folder
`build/usb1-omarchy-m1-v9`).
- The install took 26 s. The root holds 8.1 GB, which takes 4.9 GiB on disk with compression.
- The EFI partition holds Stage 2 with its two lines (3,899,697 B), the kernel (13.6 MB), the
  tree and an 8.3 MB initramfs, all byte for byte as expected.
- The host found data only in the two Linux partitions. The partition table and all 54 markers
  were unchanged after the install and again after the boot.
- The installed system booted from the image through its own initramfs, with no failed unit.
  Its first boot enabled no unit (29 at install, the same 29 after).
- Run 7 also showed the boot copy for step 5b, which matches the EFI partition's Stage 2 file.
  The account's `sudo -n` works for the session tools. `ilinux-ssd-bench` ran end to end in the
  installed system: 17 rows compared with macOS, and no test file left behind. The VM's own disk
  numbers mean nothing: each of its flushes takes about 5 ms.
- The VM cannot show the Apple-specific parts: the SSD driver's adoption of the controller,
  Stage 2 reading the EFI partition, and this Mac's devices. Steps 5b and 7 cover those.
## Steps

1. **Review.** The owner settles the decisions below and the M1 reviews this plan. No change.
2. **Owner action:** confirm that the external backup of macOS is current.
3. **Owner approval: make the space** (done December 3). From macOS:
   - shrink the container with macOS's own tool (`diskutil apfs resizeContainer disk0s2 <size>`,
     run live);
   - create the EFI partition in the gap, and leave the rest unformatted for Linux.
   Reversible: see Undo. Afterwards, `diskutil list` is recorded and both new partitions'
   identifiers are noted privately.
4. **Offline, no change** (built December 3, with the step 5b sender mode and the SSD benchmark):
   build three pieces and test them in the project VM against a virtual disk laid out like this
   one:
   - an install kit: a USB1 RAM session with SSD access and an install tool;
   - the ESP Stage 2;
   - the Stage 1 image, Aura 1.0.0b19 with `RELEASE=1 CHAINLOADING=1 LAB_PROXY=1
     DEBUGUSB_PROXY=1`, configured with the EFI partition's identifier.
5. **Owner approval: install.** Boot the install kit over USB1 (sender profile
   `ssd-install-v9`) and run `sudo ilinux-ssd-install`, first without options, then with
   `--write`. It checks every partition's type, offset and size against the record from step 3
   and refuses anything it did not expect. It then:
   - formats the EFI partition (FAT32) and the Linux root (btrfs);
   - unpacks the root;
   - writes Stage 2, the kernel, the device tree and the initramfs to the EFI partition;
   - leaves a private copy of that Stage 2 file in `~/ilinux-ssd-<time>/`. The M1 copies the
     folder off with the other results.
5b. **Owner approval: first SSD boot over USB1, before the Recovery visit.**
   - The Lab's current Stage 1 accepts any Stage 2 the M1 sends. The M1 puts the private copy at
     `build/usb1-omarchy-m1/ssd-boot-v9.PRIVATE.bin` and sends it with the `ssd-boot-v9` profile.
   - Stage 2 starts the SSD itself and boots the installed system from the EFI partition.
   - That proves the installed system on this Mac before anything about the Lab changes. Step 7
     then has only Stage 1's own reading of the EFI partition left to show.
6. **Owner approval: Recovery visit.**
   - Install the new Stage 1 on the Lab volume (option A below), keeping its reduced-security
     policy and CTRR setting.
   - Before the visit, from macOS: `prepare.py fill`, then `sudo … prepare.py stage`.
     December 4: the private build matched its pins and `fill` ran, after a fix to the order of
     `diskutil`'s arguments; the filled object is in `build/ssd-stage1-20261204/`. Staging is one
     `sudo` command for the owner, which first checks the USB1 rollback object (`69f90c75…`).
   - In the Lab's Recovery: the one-paste line in `tools/ssd-stage1/recovery-command.txt`.
   - The current Stage 1 image is kept for a rollback. Optional, if the owner approves at the visit: delete the Lab's unused
   models and sleep image (see "Space the Lab doesn't use"), about 13 GB back to macOS.
7. **Owner approval: first SSD boot.** Choose the Lab at startup. Then check the hardware
   report, persistence across a reboot, and the `aura-proxy` USB fallback with the M1.

## Test sitting (proposed order)

One sitting, with each risky piece shown working before the next one depends on it. The M1
handoff spells out the review and every step: [26b131-v9-ssd-m1-handoff.md](../boot/26b131-v9-ssd-m1-handoff.md).

1. **Boot `ssd-install-v9` over USB1** (about 90 minutes).
   - In the fresh session, first run `sudo ilinux-ssd-install` (the dry run), then
     `sudo ilinux-ssd-install --write`. The install has to come before any speaker test.
   - Then run kit v9's session list (`native/boot/26b131-usb1-omarchy-kit-v9.md`, "What to do in
     the session"). Stop the speaker test after `ladder` and `off`.
   - Copy the result folders off, `~/ilinux-ssd-<time>/` included.
2. **Boot the installed system from the SSD over USB1 (step 5b)** (about 30 minutes).
   - The M1 sends `ssd-boot-v9`. Log in with the new password.
   - Check `findmnt /` (btrfs `@` on the SSD), `ilinux-hw-report` and `ilinux-ssd-bench`.
   - Make a file and reboot the same way; the file should still be there.
2b. **Added December 4: the v9.1 update, over USB1** (about 20 minutes). Steps 1 and 2 passed
   on December 3 ([result](../boot/26b131-v9-ssd-m1-2026-12-03-result.md)). The same sitting
   found v9's display driver and USB not starting, no keyboard-light keys and the speaker guard
   missing its control. [v9.1](../boot/26b131-v9.1-update.md) fixes them with one pasted line in
   the installed system. Reboot the same way and check before step 3. Step 3 then boots v9.1,
   because Stage 1 reads the same EFI partition.
3. **Only if step 2 passed: the Recovery visit and the first boot without the M1** (steps 6 and
   7, about 40 minutes).
   - Back in macOS: `prepare.py fill` and `stage`.
   - In the Lab's Recovery: the one-paste line in `tools/ssd-stage1/recovery-command.txt`.
   - Choose the Lab at startup and check the hardware report.
   - Check that the M1 can still reach the USB proxy: an `aura-proxy` file on the EFI partition,
     or its debug reboot.

## Undo

- **Remove Linux completely.** From macOS:
  - delete the EFI and Linux partitions;
  - grow the container back with `diskutil apfs resizeContainer disk0s2 0`;
  - if wanted, put the Lab's current Stage 1 back from Recovery.
  macOS's data is never touched.
- **Give macOS more room but keep Linux.** APFS grows only into free space directly after it,
  where the Linux partitions sit. So: either copy Linux off and rebuild its partitions smaller,
  or shrink btrfs and move it, which is slower and riskier.
- **The USB1 RAM path** works throughout, whatever state the SSD install is in.

## Risks

| Risk | Mitigation |
| --- | --- |
| A partition-table mistake damages macOS | macOS's own tool shrinks the container; the Linux install tool formats only partitions it identified exactly; a current backup first |
| Linux tooling offers to mount or format an Apple partition | the udev rule hides them; the image has no APFS driver and no such fstab entry |
| The new Stage 1 behaves differently from the Lab's current one, including the M1's USB sender | the M1 re-qualifies its sender against the new Stage 1 before step 6; `LAB_PROXY=1` keeps the USB fallback; the old Stage 1 image stays for a Recovery rollback |
| A bad kernel or Stage 2 on the EFI partition | the last good files stay beside new ones; the `LAB_PROXY` fallback (a Stage 2 that does not start) or the M1's debug reboot (a hung kernel) brings in a USB kit; the RAM path still works |
| The installed system keeps password-free sudo | the account's password guards login and the lock screen; the session tools, the speaker test's lock-up path among them, use `sudo -n`; narrower per-tool rules can replace it |
| Mistakes now persist, unlike RAM sessions | a snapper snapshot before each package change (by hand until a pacman hook is added); the package guard blocks kernel, loader, Mesa, Vulkan and Hyprland changes; the USB1 RAM path still boots |
| The macOS update staged on Macintosh HD changes firmware the Lab depends on | checked December 3, and it doesn't. The update is macOS 26.7.3 (25G342), and automatic installation is on. Its iBoot (18000.161.10.702.4) is older than the system firmware (20457.41.3, the Lab's 26B131), so it changes neither the system firmware nor the Lab's own. It touches no partition. macOS 27.2.1, also offered, is the Lab's own build. Compare any later update's iBoot with 20457.41.3 the same way |

## Decisions for the owner

Decided December 3: the recommendations below, except the split, where the owner chose 1.5 TB
for Linux.

| Decision | Recommended | Alternatives |
| --- | --- | --- |
| Split | Linux about 1.4 TB, macOS about 595 GB (**decided: 1.5 TB for Linux**) | 1.5 TB for Linux after freeing about 55 GB more on macOS; 1.0 TB each |
| Linux filesystem | btrfs with compression, subvolumes and snapshots | ext4 (simpler; shrinks only offline, no snapshots) |
| Linux encryption | none for the first install, revisited once SSD boots are routine | LUKS2 now: a passphrase at every boot, and the internal keyboard must work in the initramfs; adding it later means reinstalling |
| Shared exFAT partition | not now; it can be added later at the end of the Linux space | 32–64 GB now |
| Where Stage 1 lives | A: the Lab volume, re-enrolled with an EFI-configured lab Stage 1 (same firmware, policy and CTRR setting; one Recovery visit) | B: a new stub macOS volume, leaving the Lab untouched (another macOS install inside the container, its own boot policy, more Recovery steps) |
| Boot style | direct: Stage 2 boots the kernel files | U-Boot then systemd-boot, for a menu of kernels |
