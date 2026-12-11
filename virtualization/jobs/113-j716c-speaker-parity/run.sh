#!/bin/bash
# SPDX-License-Identifier: MIT
# Check ilinux-speaker-parity (tools/usb1-omarchy/speaker/parity/) in the network-isolated ARM64
# build VM: the kit v9 root unpacked into a tmpfs, a chroot, the desktop account; the tool starts
# its own isolated PipeWire 1.6.11 with no device. parity_check.py does the work.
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

W=$(mktemp -d /run/j716c-parity.XXXXXX)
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

V=$R/tmp/pt
install -d -m 0755 -o 1000 -g 1000 "$V" "$V/parity" "$V/voicing"
install -m 0644 -o 1000 -g 1000 "$J/parity_check.py" "$V/parity_check.py"
for f in ilinux-speaker-parity parity_signals.py; do
    install -m 0755 -o 1000 -g 1000 "$J/$f" "$V/parity/$f"
done
install -m 0644 -o 1000 -g 1000 "$J/make_voicing_profile.py" "$V/voicing/make_voicing_profile.py"
chroot "$R" /usr/bin/pipewire --version > "$O/pipewire-version.txt" 2>&1 || true
status=0
chroot --userspec=omarchy:omarchy "$R" /usr/bin/env -i PATH=/usr/bin HOME=/tmp/pt/home LC_ALL=C \
    /usr/bin/python3 -I -B /tmp/pt/parity_check.py > "$O/check.txt" 2>&1 || status=$?
cp -r "$V/out/." "$O/" 2>/dev/null || true
cp "$V"/home/ilinux-speaker-parity-*/manifest.json "$O/" 2>/dev/null || true
exit "$status"
