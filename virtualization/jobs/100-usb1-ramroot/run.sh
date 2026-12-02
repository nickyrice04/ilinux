#!/bin/bash
# SPDX-License-Identifier: MIT
# Guest-only: unit tests and the full-script rehearsal of the RAM-root sender. No network.
set -euo pipefail
umask 077
J=/mnt/job
O=$J/out
mkdir -p "$O"
exec > "$O/test.log" 2>&1
trap 'printf "%s\n" "$?" > "$O/exit.txt"' EXIT
test "$(uname -sm)" = 'Linux aarch64'
test "$(ls /sys/class/net)" = lo
mkdir -p /mnt/source
mount -t virtiofs source /mnt/source -o ro
sha256sum -c "$J/inputs.sha256" > "$O/inputs-verified.txt"
W=$(mktemp -d /run/usb1-ramroot.XXXXXXXX)
mount -t tmpfs -o size=1G,nodev,nosuid tmpfs "$W"
tar -xzf /mnt/source/aura-9da61857f9d9262bd64c023fbc1b18315b12d0af.tar.gz --strip-components=1 -C "$W" \
    --no-same-owner --no-same-permissions
cd "$J"
python3 -IB test_usb1_ramroot.py > "$O/unit.log" 2>&1
python3 -IB - "$W" <<'PY'
import hashlib, importlib.util, os, struct, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("usb1_ramroot", "usb1_ramroot.py")
ramroot = importlib.util.module_from_spec(spec); spec.loader.exec_module(ramroot)
stage2 = bytearray(os.urandom(3 * 0x4000))
struct.pack_into("<8sIIQQ", stage2, 0x808, b"AURALOAD", 1, 1, len(stage2), 0)
tree = struct.pack(">II", 0xd00dfeed, 40 + 200) + os.urandom(232)
image = bytearray(os.urandom(300000)); image[56:60] = b"ARM\x64"
name = b"TRAILER!!!\0"
cpio = b"070701" + b"".join(b"%08x" % v for v in (0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0)) + name
cpio += bytes(-len(cpio) % 4)
base = os.urandom(3 * (1 << 20) + 700001)   # not a multiple of four: exercises the padding
Path("/run/rehearsal-base").write_bytes(base)
kit = ramroot.compose_kit(bytes(stage2), tree, bytes(image), len(base), cpio, "rdinit=/init rw rehearsal")
Path("/run/rehearsal-kit").write_bytes(kit)
print("synthetic kit", len(kit), "base", len(base))
PY
python3 -IB rehearse_ramroot.py "$W" /run/rehearsal-kit /run/rehearsal-base > "$O/replay.json"
cd /
umount "$W"
