#!/bin/bash
# SPDX-License-Identifier: MIT
# Run ilinux-boot-logs (tools/usb1-omarchy/ssd/diag/) in the network-isolated ARM64 build VM, inside
# the kit v9 root, with the VM's own journal (several starts) bound in and a real FAT EFI partition
# at /boot/efi (the VM's second disk). It must save every file for three starts, blank IDs, e-mail
# addresses and network names, copy the folder to the EFI partition, and change nothing else.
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
journalctl --list-boots --no-pager | tail -n 4 | sed -E 's/[0-9a-f]{32}/<id32>/' > "$O/vm-boots.txt"

W=$(mktemp -d /run/j716c-logs.XXXXXX)
mount -t tmpfs -o size=30G,mode=0700 tmpfs "$W"
R=$W/root
mkdir -p "$R"
bsdtar -xf "$B/omarchy-v9.cpio.zst" -C "$R" --no-xattrs --exclude='dev/*'
mkdir -p "$R/proc" "$R/sys" "$R/dev" "$R/run" "$R/tmp" "$R/boot/efi" "$R/var/log/journal"
mount -t proc proc "$R/proc"
mount --rbind /sys "$R/sys"
mount --rbind /dev "$R/dev"
mount -t tmpfs tmpfs "$R/run"
mount -t tmpfs tmpfs "$R/tmp"
mount --bind /var/log/journal "$R/var/log/journal"
[ -e "$R/etc/machine-id" ] || : > "$R/etc/machine-id"
mount --bind /etc/machine-id "$R/etc/machine-id"
chmod 0755 "$R"
chroot "$R" /usr/bin/mkfs.vfat -F 32 -S 4096 -n EFI "$ESP" > "$O/mkfs.txt"
mount -t vfat -o rw,noatime,umask=0077 "$ESP" "$R/boot/efi"
# A Claude app log with a graphics line, an e-mail address and an ID, to test the filter and blanks.
H=$R/home/omarchy
mkdir -p "$H/.config/Claude/logs"
printf '%s\n' 'info: GPU process exited unexpectedly: exit_code=139 user someone@example.com id 0123abcd-0000-4000-8000-0123456789ab' \
    'info: window shown' > "$H/.config/Claude/logs/main.log"
chroot "$R" chown -R omarchy: /home/omarchy/.config/Claude
install -m 0755 "$J/ilinux-boot-logs" "$R/tmp/ilinux-boot-logs"
sync
touch "$R/tmp/stamp"
sleep 1

rc=0
timeout 900 chroot "$R" /usr/bin/env -i PATH=/usr/bin:/usr/sbin LC_ALL=C /usr/bin/bash /tmp/ilinux-boot-logs 3 > "$O/run.txt" 2>&1 || rc=$?
echo "collector exit $rc"
status=0
[ "$rc" = 0 ] || status=1
D=$(ls -d "$R"/boot/efi/ilinux-logs/*-boots 2>/dev/null | head -n 1)
[ -n "$D" ] || { echo "no folder on the EFI partition"; status=1; }
(cd "$D" && ls | sort) > "$O/files.txt"
# The hardware report comes with the v9.1 update, so it is expected only where the root has its tool.
[ -x "$R/usr/local/bin/ilinux-hw-report" ] && echo hw-report.txt > "$O/optional.txt" || : > "$O/optional.txt"
{ cat "$O/optional.txt"; printf '%s\n' claude-app-graphics.txt gpu.txt load.txt packages.txt pacman-log.txt start0-journal.log.gz \
    start0-kernel.log start0-warnings.log start1-journal.log.gz start1-kernel.log start1-warnings.log start2-journal.log.gz \
    start2-kernel.log start2-warnings.log summary.txt timing.txt; } | grep -v -x -F -f "$O/files.txt" > "$O/missing.txt" || true
[ -s "$O/missing.txt" ] && { echo "missing files:"; cat "$O/missing.txt"; status=1; }
cp "$D/summary.txt" "$D/claude-app-graphics.txt" "$D/gpu.txt" "$O/" 2>/dev/null || true
grep -c 'Linux version' "$D/summary.txt" > "$O/starts-with-kernel.txt" || true
[ "$(cat "$O/starts-with-kernel.txt")" = 3 ] || { echo "summary lacks three kernel lines"; status=1; }
# Nothing left unblanked: no UUIDs, MAC addresses, e-mail addresses or 32-hex IDs in any saved file.
if (cd "$D" && { cat *.txt *.log; for f in *.gz; do gzip -dc "$f"; done; } | grep -n -E \
    '[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}|([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|(^|[^0-9a-f])[0-9a-f]{32}([^0-9a-f]|$)' > "$O/unblanked.txt"); then
    echo "unblanked IDs:"; head -n 5 "$O/unblanked.txt"; status=1
fi
grep -q '<email>' "$D/claude-app-graphics.txt" || { echo "the Claude app line was not blanked"; status=1; }
# The root outside /tmp, /run and the mounts gains only the home copy.
(cd "$R" && find . -xdev \( -path ./proc -o -path ./sys -o -path ./dev -o -path ./run -o -path ./tmp \) -prune \
    -o -newer "$R/tmp/stamp" -print | sort) > "$O/newer-after.txt"
grep -v -x -E '\./home/omarchy|\./home/omarchy/ilinux-boot-logs-[0-9]{8}-[0-9]{6}(/.*)?' "$O/newer-after.txt" > "$O/unexpected.txt" || true
[ -s "$O/unexpected.txt" ] && { echo "unexpected changes:"; head "$O/unexpected.txt"; status=1; }
umount "$R/boot/efi"
chroot "$R" /usr/bin/fsck.fat -n "$ESP" > "$O/fsck.txt" 2>&1 || { echo "fsck.fat failed"; status=1; }
exit "$status"
