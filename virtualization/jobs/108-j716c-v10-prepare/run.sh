#!/bin/bash
# SPDX-License-Identifier: MIT
# Run apply-v10 (tools/usb1-omarchy/ssd/update-v10/) in the network-isolated ARM64 build VM, inside
# the kit v9 root, with a real FAT EFI partition: the VM's second disk, formatted like the Mac's
# (FAT32, 4 KiB sectors). harness.py runs prepare with the pinned kernel package and tools, checks
# everything it wrote (trees, Stage 2 files, the trial marker, the initramfs and its modules), then
# try, check, commit (refused), status, revert, logs and a second prepare. Afterwards the root may
# hold only the new kernel's folder and the update record, and the FAT must check clean.
set -euo pipefail
export LC_ALL=C
umask 022
J=/mnt/job
B=/mnt/v9root
O=$J/out
mkdir -p "$O"
exec > "$O/build.log" 2>&1
trap 'rc=$?; printf "%s\n" "$rc" > "$O/exit.txt"' EXIT
test "$(ls /sys/class/net)" = lo
mkdir -p "$B"
mountpoint -q "$B" || mount -t virtiofs v9root "$B" -o ro
findmnt -n -o OPTIONS -M "$B" | grep -Eq '(^|,)ro(,|$)'
sha256sum -c "$J/artifacts.sha256" > "$O/verified-inputs.txt"

# The EFI disk: the VM's second disk, blank and exactly 512 MiB, never the root.
ESP=/dev/vdb
test "$(findmnt -n -o SOURCE /)" != "$ESP"
test -b "$ESP"
test "$(blockdev --getsize64 "$ESP")" = 536870912
test -z "$(blkid -p "$ESP" || true)"

W=$(mktemp -d /run/j716c-v10.XXXXXX)
mount -t tmpfs -o size=30G,mode=0700 tmpfs "$W"
R=$W/root
mkdir -p "$R"
bsdtar -xf "$B/omarchy-v9.cpio.zst" -C "$R" --no-xattrs --exclude='dev/*'
mkdir -p "$R/proc" "$R/sys" "$R/dev" "$R/run" "$R/tmp" "$R/boot/efi"
mount -t proc proc "$R/proc"
mount --rbind /sys "$R/sys"
mount --rbind /dev "$R/dev"
mount -t tmpfs tmpfs "$R/run"
mount -t tmpfs tmpfs "$R/tmp"
chmod 0755 "$R"
chroot "$R" /usr/bin/mkfs.vfat -F 32 -S 4096 -n EFI "$ESP" > "$O/mkfs.txt"
mount -t vfat -o rw,noatime,umask=0077 "$ESP" "$R/boot/efi"

# What the SSD install and macOS's staging line leave on it: v9's Stage 2 with the installer's two
# lines (made-up partition IDs here) and the two b20 builds.
E=$R/boot/efi
mkdir -p "$E/aurora/staged" "$E/aurora/v9"
{ cat "$J/in/v9-stage2-base.bin"
  printf 'boot=0f0e0d0c-0000-4000-8000-00000000e5e5;aurora/v9/Image.gz;aurora/v9/t6050-j716c.dtb;aurora/v9/initramfs.cpio.gz\n'
  printf 'chosen.bootargs=console=tty0 earlycon keep_bootcon rdinit=/init rw loglevel=4 panic=0 arm64.nomte root=PARTUUID=0f0e0d0c-0000-4000-8000-000000000b7f rootflags=subvol=@,noatime,compress=zstd\n'
} > "$E/aurora/stage2.bin"
cp "$J/in/aura-b20-v10.bin" "$J/in/aura-b20-v10-log.bin" "$E/aurora/staged/"
mkdir -p "$R/etc/ilinux"
printf '{"installed": "2026-12-01T00:00:00Z", "kit": "v9", "kernel": "7.3.0-1-51-ARCH"}\n' > "$R/etc/ilinux/installed.json"
mkdir -p "$R/tmp/in" "$R/tmp/tools" "$R/tmp/out"
cp "$J/in/linux-aurora-7.3.0.aurora1-58-aarch64.pkg.tar.xz" "$R/tmp/in/"
cp "$J/apply-v10" "$J/harness.py" "$R/tmp/"
cp "$J/tools/"* "$R/tmp/tools/"
sync
touch "$R/tmp/stamp"
sleep 1

rc=0
timeout 1500 chroot "$R" /usr/bin/env -i PATH=/usr/bin:/usr/sbin LC_ALL=C /usr/bin/python3 -I -B /tmp/harness.py || rc=$?
cp "$R/tmp/out/summary.txt" "$R/tmp/out/runs.txt" "$O/" 2>/dev/null || true
echo "harness exit $rc"

# The root outside /tmp, /run and the mounts gains only the new kernel's folder, the record, ilinux-v10,
# the masked cleanup service (its basic.target link gone) and the display guard.
(cd "$R" && find . -xdev \( -path ./proc -o -path ./sys -o -path ./dev -o -path ./run -o -path ./tmp \) -prune \
    -o -newer "$R/tmp/stamp" -print | sort) > "$O/newer-after.txt"
grep -v -x -E '\./usr/lib/modules|\./usr/lib/modules/7\.3\.0-1-58-ARCH(/.*)?|\./etc/ilinux|\./etc/ilinux/update-v10\.json|\./usr/local/lib/ilinux|\./usr/local/lib/ilinux/(apply-v10|wait-for-display)|\./usr/local/bin|\./usr/local/bin/ilinux-v10|\./etc/systemd/system|\./etc/systemd/system/linux-modules-cleanup\.service|\./etc/systemd/system/basic\.target\.wants|\./etc/systemd/system/sddm\.service\.d(/ilinux-wait-for-display\.conf)?' \
    "$O/newer-after.txt" > "$O/unexpected.txt" || true
du -sh "$R/usr/lib/modules/7.3.0-1-58-ARCH" > "$O/kernel-folder-size.txt" || true
(cd "$E" && find . -type f -exec ls -l {} + | sed -e 's/^[^ ]* *[^ ]* *[^ ]* *[^ ]* *//' | sort -k5) > "$O/efi-files.txt" || true
df -h "$E" > "$O/efi-df.txt"
umount "$E"
fsck_rc=0
chroot "$R" /usr/bin/fsck.fat -n "$ESP" > "$O/fsck.txt" 2>&1 || fsck_rc=$?
echo "fsck.fat exit $fsck_rc"
test "$rc" = 0
test ! -s "$O/unexpected.txt"
test "$fsck_rc" = 0
