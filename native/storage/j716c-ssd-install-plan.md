# Omarchy on the internal SSD: install plan, December 3, 2026

**Plan only.** Nothing on the disk, in the boot policy or in Recovery has changed. Every step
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

## Target layout (recommended)

| Partition | Size | Format | Use |
| --- | ---: | --- | --- |
| disk0s1 | unchanged | APFS | Apple boot support |
| disk0s2 | about 493 GB (from 1,995 GB) | APFS | macOS and the Lab: 435.7 GB in use after the Docker cleanup (about 88% full) |
| new: EFI system partition | 2 GiB | FAT32 | Aura Stage 2, kernels, device trees, initramfs images |
| new: Linux root | 1.5 TB (1,500,000,000,000 B) | btrfs | Omarchy: subvolumes for the root, home and snapshots; compressed |
| disk0s3 | unchanged | APFS | Apple recovery |

Each new partition starts on a 1 MiB boundary.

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
  - The machine ID is created once and kept, so systemd presets run only on the first boot. The
    speaker units stay masked in the base root either way.
  - The package guard keeps the kernel, loader, Mesa and Hyprland pinned.
  - btrfs snapshots are taken before each kernel or package change.
  - Suspend stays off until it is qualified.
- **The root's contents** are the current base root (kit v9's, with the speaker kit), unpacked
  onto btrfs, plus the add-on files the kits apply today.

## Steps

1. **Review.** The owner settles the decisions below and the M1 reviews this plan. No change.
2. **Owner action:** confirm that the external backup of macOS is current.
3. **Owner approval: make the space.** From macOS:
   - shrink the container with macOS's own tool (`diskutil apfs resizeContainer disk0s2 <size>`,
     run live);
   - create the EFI partition in the gap, and leave the rest unformatted for Linux.
   Reversible: see Undo. Afterwards, `diskutil list` is recorded and both new partitions'
   identifiers are noted privately.
4. **Offline, no change:** build three pieces and test them in the project VM against a virtual
   disk laid out like this one:
   - an install kit: a USB1 RAM session with SSD access and an install tool;
   - the ESP Stage 2;
   - the Stage 1 image, Aura 1.0.0b19 with `RELEASE=1 CHAINLOADING=1 LAB_PROXY=1
     DEBUGUSB_PROXY=1`, configured with the EFI partition's identifier.
5. **Owner approval: install.** Boot the install kit over USB1 and run the install tool. It
   checks each target partition's type, size and identifier against the record from step 3, and
   refuses anything APFS or anything it did not expect. It then:
   - formats the EFI partition (FAT32) and the Linux root (btrfs);
   - unpacks the root;
   - writes Stage 2, the kernel, the device tree and the initramfs to the EFI partition.
6. **Owner approval: Recovery visit.** Install the new Stage 1 on the Lab volume (option A
   below), keeping its reduced-security policy and CTRR setting. The current Stage 1 image is
   kept for a rollback.
7. **Owner approval: first SSD boot.** Choose the Lab at startup. Then check the hardware
   report, persistence across a reboot, and the `aura-proxy` USB fallback with the M1.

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
| Mistakes now persist, unlike RAM sessions | btrfs snapshots before every kernel or package change |
| The macOS update staged on Macintosh HD changes firmware the Lab depends on | check it against the Lab's 26B131 pin before installing it, as already noted |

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
