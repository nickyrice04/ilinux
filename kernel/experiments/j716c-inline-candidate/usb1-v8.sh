#!/bin/bash
# SPDX-License-Identifier: MIT
# Aura 1.0.0b19 Stage 2 for the USB1 RAM-root kit v8. This build has no device connection.
#   1. The community's release build of the same tree (the December 3 trio kit's flags), as a
#      toolchain comparison with their published binary.
#   2. The kit's accelerated Stage 2: this board's 26B131 display image added
#      (add_j716c_dcp_row.py), the panel log kept visible (no RELEASE) and the USB proxy built
#      in, as in v7.
#   3. The kit's framebuffer Stage 2: the same flags without the display row, so Aura leaves the
#      panel to iBoot. It differs from 2 only by that row.
set -euo pipefail
source_tree=$1 work=$2 out=$3 job=$4
export AURA_VERSION_TAG=1.0.0b19  # the release the tree is, as a tagged checkout reports it
build() {  # build NAME TREE [make variables...]
    local name=$1 tree=$2
    shift 2
    (cd "$tree" && make -j6 USE_CLANG=1 BUILDSTD=1 OBJCOPY=objcopy "$@" \
        'CARGO_FLAGS=-Z build-std=alloc,core --locked --offline --features chainload' all) \
        > "$out/$name.log" 2>&1
}
cp -a "$source_tree" "$work/community"
build community "$work/community" RELEASE=1 CHAINLOADING=1 ESP_STAGE2=1
cp -a "$source_tree" "$work/v8"
python3 -I -B "$job/add_j716c_dcp_row.py" "$work/v8/src/kboot_display_handoff.c" \
    /mnt/inputs/fork-kboot_display_handoff.c > "$out/dcp-row.json"
build v8 "$work/v8" CHAINLOADING=1 ESP_STAGE2=1 DEBUGUSB_PROXY=1
cp -a "$source_tree" "$work/framebuffer"
build framebuffer "$work/framebuffer" CHAINLOADING=1 ESP_STAGE2=1 DEBUGUSB_PROXY=1
python3 -I -B - "$work" "$out" /mnt/inputs/aura-1.0.0b19-b226aae1-clang.bin <<'PY'
import hashlib
import json
from pathlib import Path
import struct
import sys

work, out, published = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])


def digest(data):
    return hashlib.sha256(data).hexdigest()


report = {"schema": "ilinux-usb1-v8-stage2-v1", "aura": "1.0.0b19", "revision": "b226aae1",
          "native_tested": False}
for name in ("community", "v8", "framebuffer"):
    stage = (work / name / "build/aura.bin").read_bytes()
    # Aura 1.0.0b19's header: RUN_BASE (1) with LIVE_DCP (2) and LIVE_RTKIT (4); the footprint is the
    # whole file and the run base is left for the sender to fill.
    header = struct.unpack_from("<8sIIQQ", stage, 0x808)
    assert header == (b"AURALOAD", 1, 7, len(stage), 0), header
    assert b"chosen.asahi,m1n1-stage1-version=1.0.0b19\0" in stage
    target = out / f"usb1-v8-{name}-stage2.bin"
    target.write_bytes(stage)
    report[name] = {"bytes": len(stage), "sha256": digest(stage), "header_flags": header[2]}
row = json.loads((out / "dcp-row.json").read_text())["image"].encode()  # read from the pinned fork
assert row in (out / "usb1-v8-v8-stage2.bin").read_bytes()
assert row not in (out / "usb1-v8-community-stage2.bin").read_bytes()
assert row not in (out / "usb1-v8-framebuffer-stage2.bin").read_bytes()
theirs = published.read_bytes()
report["published"] = {"bytes": len(theirs), "sha256": digest(theirs),
                       "community_build_identical": theirs == (out / "usb1-v8-community-stage2.bin").read_bytes()}
report["dcp_row"] = json.loads((out / "dcp-row.json").read_text())
(out / "candidate.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report))
PY
