#!/bin/bash
# SPDX-License-Identifier: MIT
# Check ilinux-speakers (tools/usb1-omarchy/speaker/) with the real systemctl on the kit v9 root's
# own unit files, in the network-isolated ARM64 build VM: the root unpacked into a tmpfs, a chroot,
# as root. speakers_check.py does the work and writes the results.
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

W=$(mktemp -d /run/j716c-speakers.XXXXXX)
mount -t tmpfs -o size=30G,mode=0700 tmpfs "$W"
R=$W/root
mkdir -p "$R"
bsdtar -xf "$B/omarchy-v9.cpio.zst" -C "$R" --no-xattrs --exclude='dev/*'
mkdir -p "$R/proc" "$R/sys" "$R/dev" "$R/run" "$R/tmp"
mount -t proc proc "$R/proc"
mount --rbind /dev "$R/dev"
mount -t tmpfs tmpfs "$R/run"
mount -t tmpfs tmpfs "$R/tmp"
chmod 0755 "$R"

V=$R/tmp/sd
install -d -m 0700 "$V"
for f in speakers_check.py ilinux-speakers; do
    install -m 0700 "$J/$f" "$V/$f"
done
chroot "$R" /usr/bin/pipewire --version > "$O/pipewire-version.txt" 2>&1 || true
status=0
chroot "$R" /usr/bin/env -i PATH=/usr/bin:/usr/sbin HOME=/root LC_ALL=C \
    /usr/bin/python3 -I -B /tmp/sd/speakers_check.py > "$O/check.txt" 2>&1 || status=$?
cp -r "$V/out/." "$O/" 2>/dev/null || true
exit "$status"
