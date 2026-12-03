#!/bin/bash
# SPDX-License-Identifier: MIT
# Aura 1.0.0b19 Stage 1 for the SSD install (native/storage/j716c-ssd-install-plan.md, step 6).
# This build has no device connection.
#   1. The lab Stage 1 profile of Aura's docs/boot-options.md: RELEASE=1 CHAINLOADING=1
#      BUILTIN_LOGO=aurora, plus LAB_PROXY=1 (no payload or a refused Stage 2 falls back to the
#      USB proxy) and DEBUGUSB_PROXY=1 (the M1's debug reboot opens the proxy window). It has no
#      display row: Stage 1 leaves the panel to iBoot and the Stage 2 it loads takes it over, as in
#      the USB1 kits.
#   2. Aura's own tools/macho_boot_object.py --execute-window wraps it in a boot object padded for
#      this chip's CTXR execute window, the padding aurora-installer applies, for
#      `kmutil configure-boot --compress`.
# Its configuration block stays empty here. The EFI partition's ID is filled in privately before
# the Recovery visit (tools/ssd-stage1/prepare.py).
set -euo pipefail
source_tree=$1 work=$2 out=$3 job=$4
export AURA_VERSION_TAG=1.0.0b19  # the release the tree is, as a tagged checkout reports it
cp -a "$source_tree" "$work/stage1"
(cd "$work/stage1" && make -j6 USE_CLANG=1 BUILDSTD=1 OBJCOPY=objcopy RELEASE=1 CHAINLOADING=1 \
    BUILTIN_LOGO=aurora LAB_PROXY=1 DEBUGUSB_PROXY=1 \
    'CARGO_FLAGS=-Z build-std=alloc,core --locked --offline --features chainload' all) \
    > "$out/ssd-stage1-build.log" 2>&1
cp "$work/stage1/build/aura.bin" "$out/ssd-stage1.bin"
(cd "$work/stage1" && python3 -I -B tools/macho_boot_object.py --execute-window \
    "$out/ssd-stage1.bin" "$out/ssd-stage1.macho") > "$out/ssd-stage1-macho.log" 2>&1
grep -E '^CFG|LAB_PROXY|DEBUGUSB_PROXY|RELEASE' "$work/stage1/build/build_cfg.h" > "$out/build-cfg.txt" 2>/dev/null || true
python3 -I -B - "$out" <<'PY'
import hashlib
import json
from pathlib import Path
import struct
import sys

out = Path(sys.argv[1])
raw = (out / "ssd-stage1.bin").read_bytes()
boot = (out / "ssd-stage1.macho").read_bytes()
MAGIC = b"AURORA-S1-CFG01\0"
EMPTY = struct.pack("<I", 1) + bytes(4 + 40 + 192 + 4)  # version 1, then window, ID, path, CRC
IMAGE_OFFSET = 0x10000  # macho_boot_object.py: the fileset header, then the member's header


def digest(data):
    return hashlib.sha256(data).hexdigest()


magic, version, flags, footprint, run_base = struct.unpack_from("<8sIIQQ", raw, 0x808)
assert (magic, version, run_base) == (b"AURALOAD", 1, 0) and flags & 1, (magic, version, flags, run_base)
assert raw.endswith(b"STACKBOT"), "raw image does not end at STACKBOT"
assert raw.count(MAGIC) == 1 and boot.count(MAGIC) == 1, "config block not found exactly once"
at = raw.index(MAGIC)
assert raw[at + len(MAGIC):at + len(MAGIC) + len(EMPTY)] == EMPTY, "config block is not empty"
assert b"chosen.asahi,m1n1-stage1-version=1.0.0b19\0" in raw
assert boot[IMAGE_OFFSET:IMAGE_OFFSET + len(raw)] == raw, "boot object does not carry the raw image at 0x10000"
assert boot.index(MAGIC) == IMAGE_OFFSET + at
# Padded for the execute window: Aura's slot, alignment slack and the 128 MiB window.
assert len(boot) >= (16 << 20) + (2 << 20) - 0x4000 + (128 << 20), len(boot)
report = {
    "schema": "ilinux-ssd-stage1-v1", "aura": "1.0.0b19", "revision": "b226aae1", "native_tested": False,
    "flags": "RELEASE=1 CHAINLOADING=1 BUILTIN_LOGO=aurora LAB_PROXY=1 DEBUGUSB_PROXY=1",
    "raw": {"bytes": len(raw), "sha256": digest(raw), "header_flags": flags, "footprint": footprint},
    "boot_object": {"bytes": len(boot), "sha256": digest(boot), "image_offset": IMAGE_OFFSET},
    "config": {"offset_in_boot_object": IMAGE_OFFSET + at, "fields_offset": IMAGE_OFFSET + at + len(MAGIC) + 4,
               "fields_bytes": len(EMPTY) - 4, "empty": True},
}
(out / "candidate.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report))
PY
