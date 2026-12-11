#!/bin/bash
# SPDX-License-Identifier: MIT
# Check the repair start (tools/usb1-omarchy/ssd/repair-modules/) in the network-isolated ARM64
# build VM, as the repair initramfs runs it: repair.sh sourced, the kit v9 root as repair_root, the
# root's own tools through its own loader, the image's /restore as the copy, the VM's second disk
# (FAT, 4 KiB sectors) as the EFI partition, and the VM's own journal (several starts) bound in.
#   1. the M5 now: v9's folder gone and .old empty. v9's folder must come back identical to the
#      kit's, the cleanup service masked and unlinked, and the log on the EFI partition, blanked;
#   2. the same again: nothing changes, a second log;
# and the repair initramfs: v9's entries unchanged but init, plus repair.sh and /restore, which must
# be the kit's -51 folder.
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
ESP=/dev/vdb
test "$(findmnt -n -o SOURCE /)" != "$ESP"
test -b "$ESP"
test "$(blockdev --getsize64 "$ESP")" = 536870912
test -z "$(blkid -p "$ESP" || true)"
W=$(mktemp -d /run/j716c-repair.XXXXXX)
mount -t tmpfs -o size=30G,mode=0700 tmpfs "$W"
R=$W/root
mkdir -p "$R" "$W/pristine" "$W/image" "$W/espmnt"
bsdtar -xf "$B/omarchy-v9.cpio.zst" -C "$R" --no-xattrs --exclude='dev/*'
cp -a "$R/usr/lib/modules/7.3.0-1-51-ARCH" "$W/pristine/"
# The root's mkfs.vfat and fsck.fat run in a chroot, which needs the VM's /dev for the disk.
mkdir -p "$R/proc" "$R/sys" "$R/dev"
mount -t proc proc "$R/proc"
mount --rbind /sys "$R/sys"
mount --rbind /dev "$R/dev"
chroot "$R" /usr/bin/mkfs.vfat -F 32 -S 4096 -n EFI "$ESP" > "$O/mkfs.txt"
mkdir -p "$R/var/log/journal"
mount --bind /var/log/journal "$R/var/log/journal"
status=0
check() { if eval "$2"; then echo "PASS $1" >> "$O/summary.txt"; else echo "FAIL $1" >> "$O/summary.txt"; status=1; fi; }

# The repair initramfs: unpack it, then compare.
python3 -I -B - "$J/v9-initramfs.cpio.gz" "$J/repair-initramfs.cpio.gz" "$W/image" <<'PY' >> "$O/summary.txt"
import gzip, os, stat, sys
from pathlib import Path
def parse(data):
    out, at = {}, 0
    while True:
        f = [int(data[at+6+8*i:at+14+8*i], 16) for i in range(13)]
        name = data[at+110:at+110+f[11]-1].decode(); at = (at+110+f[11]+3) & ~3
        if name == "TRAILER!!!": return out
        out[name] = (f[1], data[at:at+f[6]], f[9], f[10]); at = (at+f[6]+3) & ~3
v9 = parse(gzip.decompress(Path(sys.argv[1]).read_bytes()))
new = parse(gzip.decompress(Path(sys.argv[2]).read_bytes()))
changed = sorted(n for n in new if not n.startswith("restore") and v9.get(n) != new[n])
print(("PASS" if changed == ["init", "repair.sh"] and set(v9) <= set(new) else "FAIL") + " only init and repair.sh differ from v9's, besides /restore: " + " ".join(changed))
init = new["init"][1].decode().splitlines()
i = init.index("exec switch_root /new_root /usr/lib/systemd/systemd")
print(("PASS" if init[i-1] == ". /repair.sh" and init[i-2].startswith("mount -t btrfs") else "FAIL") + " init sources repair.sh between the root mount and switch_root")
out = Path(sys.argv[3])
(out / "init").write_text("\n".join(init) + "\n")
(out / "repair.sh").write_bytes(new["repair.sh"][1])
for name, (mode, data, _, _) in sorted(new.items()):
    path = out / "initrd" / name
    if stat.S_ISDIR(mode):
        path.mkdir(parents=True, exist_ok=True)
        os.chmod(path, stat.S_IMODE(mode))
    elif stat.S_ISLNK(mode):
        path.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(data.decode(), path)
    elif stat.S_ISREG(mode):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.chmod(path, stat.S_IMODE(mode))
PY
check "the image's init passes bash -n" 'bash -n "$W/image/init"'
check "the image carries this repair.sh" 'cmp -s "$W/image/repair.sh" "$J/repair.sh"'
check "the image's /restore is the kit's -51 folder" 'diff -r "$W/pristine/7.3.0-1-51-ARCH" "$W/image/initrd/restore/7.3.0-1-51-ARCH" > "$O/restore-diff.txt"'

# Case 1: the M5 now.
rm -rf "$R/usr/lib/modules/7.3.0-1-51-ARCH" "$R/usr/lib/modules/.old"
mkdir -p "$R/usr/lib/modules/.old"
check "the root has the service's enable link" '[ -L "$R/etc/systemd/system/basic.target.wants/linux-modules-cleanup.service" ]'
# The repair runs inside the unpacked image, as on the Mac: its own bash, mount and blkid, the root
# at /new_root, nothing from the VM's system (the root's tools come through the root's loader).
I=$W/image/initrd
mkdir -p "$I/new_root" "$I/proc" "$I/sys" "$I/dev"
mount --rbind "$R" "$I/new_root"   # recursive: the journal bound into R comes along
mount -t proc proc "$I/proc"
mount --rbind /sys "$I/sys"
mount --rbind /dev "$I/dev"
repair() {
    chroot "$I" /usr/bin/bash -c 'export PATH=/usr/bin; repair_esp_device=$1; say() { echo "SAY: $1"; }; . /repair.sh' _ "$ESP" > "$O/$1.txt" 2>&1
    echo "exit $?" >> "$O/$1.txt"
}
repair case1
check "case 1 returns 0" 'grep -qx "exit 0" "$O/case1.txt"'
check "case 1 restores v9's folder identical to the kit's" 'diff -r "$W/pristine/7.3.0-1-51-ARCH" "$R/usr/lib/modules/7.3.0-1-51-ARCH" > "$O/restored-diff.txt"'
check "case 1 keeps the modes" '[ -z "$(find "$R/usr/lib/modules/7.3.0-1-51-ARCH" \( -type f ! -perm 644 \) -o \( -type d ! -perm 755 \))" ]'
check "case 1 leaves no temporary folder" '! ls -d "$R/usr/lib/modules/".restoring-* 2>/dev/null'
check "case 1 says how many files it restored" 'grep -q "7.3.0-1-51-ARCH restored from the repair image: 2020 files" "$O/case1.txt"'
check "case 1 masks the service" '[ "$(readlink "$R/etc/systemd/system/linux-modules-cleanup.service")" = /dev/null ]'
check "case 1 drops the enable link" '[ ! -e "$R/etc/systemd/system/basic.target.wants/linux-modules-cleanup.service" ] && [ ! -L "$R/etc/systemd/system/basic.target.wants/linux-modules-cleanup.service" ]'
check "case 1 reports the log folder" 'grep -q "SAY: repair: log: EFI partition ilinux-logs/[0-9]\{8\}-[0-9]\{6\}-repair" "$O/case1.txt"'
mount -t vfat -o ro "$ESP" "$W/espmnt"
D=$(ls -d "$W"/espmnt/ilinux-logs/*-repair | head -n 1)
(cd "$D" && ls | sort) > "$O/log-files.txt"
check "the log has every file" '[ "$(wc -l < "$O/log-files.txt")" = 21 ] && grep -qx repair.txt "$O/log-files.txt" && grep -qx starts.txt "$O/log-files.txt" && grep -qx start-5-journal.log.gz "$O/log-files.txt" && grep -qx pacman-log.txt "$O/log-files.txt"'
check "the log says what the repair did" 'grep -q "restored from the repair image" "$D/repair.txt" && grep -q "linux-modules-cleanup.service masked" "$D/repair.txt"'
check "the log holds the journal" 'grep -q "Linux version" "$D/start-0-kernel.log" && [ "$(gzip -dc "$D/start-0-journal.log.gz" | wc -l)" -gt 100 ]'
if (cd "$D" && { cat *.txt *.log; for f in *.gz; do gzip -dc "$f"; done; } | grep -n -E \
    '[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}|([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}|(^|[^0-9a-f])[0-9a-f]{32}([^0-9a-f]|$)' > "$O/unblanked.txt"); then
    echo "FAIL the log is blanked" >> "$O/summary.txt"; status=1
else
    echo "PASS the log is blanked" >> "$O/summary.txt"
fi
cp "$D/repair.txt" "$D/starts.txt" "$O/"
umount "$W/espmnt"
# Case 2: the same again.
repair case2
check "case 2 returns 0" 'grep -qx "exit 0" "$O/case2.txt"'
check "case 2 finds v9 in place" 'grep -q "7.3.0-1-51-ARCH in place" "$O/case2.txt"'
check "case 2 leaves v9's folder as it was" 'diff -r "$W/pristine/7.3.0-1-51-ARCH" "$R/usr/lib/modules/7.3.0-1-51-ARCH" > /dev/null'
check "the FAT checks clean" 'chroot "$R" /usr/bin/fsck.fat -n "$ESP" > "$O/fsck.txt" 2>&1'
cp "$R/var/log/ilinux-repair.log" "$O/ilinux-repair.log"
grep -q '^FAIL' "$O/summary.txt" && status=1
exit "$status"
