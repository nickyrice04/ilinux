#!/bin/bash
# SPDX-License-Identifier: MIT
# Check the J716 microphone graph and its installer (tools/usb1-omarchy/desktop/) in isolated
# PipeWire, in the network-isolated ARM64 build VM: the kit v9 root unpacked into a tmpfs, a chroot,
# the desktop account, PipeWire 1.6.11 and WirePlumber instances of their own with no sound card.
# mic_graph_check.py does the work and writes the results.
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

W=$(mktemp -d /run/j716c-mic.XXXXXX)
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

V=$R/tmp/mt
install -d -m 0755 -o 1000 -g 1000 "$V"
for f in mic_graph_check.py install-desktop ilinux-displays mic-j716.json 60-ilinux-j716-mic.conf; do
    install -m 0644 -o 1000 -g 1000 "$J/$f" "$V/$f"
done
chroot "$R" /usr/bin/pipewire --version > "$O/pipewire-version.txt" 2>&1 || true
status=0
chroot --userspec=omarchy:omarchy "$R" /usr/bin/env -i PATH=/usr/bin HOME=/tmp/mt/home LC_ALL=C \
    /usr/bin/dbus-run-session -- /usr/bin/python3 -I -B /tmp/mt/mic_graph_check.py > "$O/check.txt" 2>&1 || status=$?
chroot "$R" /usr/bin/wireplumber --version > "$O/wireplumber-version.txt" 2>&1 || true
cp -r "$V/out/." "$O/" 2>/dev/null || true
exit "$status"
