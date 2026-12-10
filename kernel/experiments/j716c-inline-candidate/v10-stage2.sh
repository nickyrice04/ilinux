#!/bin/bash
# SPDX-License-Identifier: MIT
# Aura 1.0.0b20 Stage 2 for iLinux v10 (native/boot/26b131-v10-catch-up-plan.md). This build has no
# device connection and no network.
#   1. community: the flags of Aurora's own package (RELEASE=1 CHAINLOADING=1 ESP_STAGE2=1, the
#      built-in Aurora logo), as a toolchain comparison with the packaged aura.bin.
#   2. v10: the same flags with this board's 26B131 display image added (add_j716c_dcp_row.py), so
#      the panel and the external engines are handed over. Quiet, as Aurora ships it. No USB proxy:
#      the standalone Stage 1 doesn't use one, and Aura's docs keep it out of T6050 Stage 2 builds.
#   3. v10-log: v10 without RELEASE, so Aura's log stays on the panel for a first diagnosis.
set -euo pipefail
source_tree=$1 work=$2 out=$3 job=$4
export AURA_VERSION_TAG=1.0.0b20  # the release the tree is, as a tagged checkout reports it
build() {  # build NAME TREE [make variables...]
    local name=$1 tree=$2
    shift 2
    (cd "$tree" && make -j6 USE_CLANG=1 BUILDSTD=1 OBJCOPY=objcopy "$@" \
        'CARGO_FLAGS=-Z build-std=alloc,core --locked --offline --features chainload' all) \
        > "$out/$name.log" 2>&1
}
cp -a "$source_tree" "$work/community"
build community "$work/community" RELEASE=1 CHAINLOADING=1 ESP_STAGE2=1
cp -a "$source_tree" "$work/v10"
python3 -I -B "$job/add_j716c_dcp_row.py" "$work/v10/src/kboot_display_handoff.c" \
    /mnt/inputs/fork-kboot_display_handoff.c > "$out/dcp-row.json"
cp -a "$work/v10" "$work/v10-log"
build v10 "$work/v10" RELEASE=1 CHAINLOADING=1 ESP_STAGE2=1
build v10-log "$work/v10-log" CHAINLOADING=1 ESP_STAGE2=1
python3 -I -B - "$work" "$out" /mnt/inputs/aura-1.0.0b20-package.bin <<'PY'
import hashlib
import json
from pathlib import Path
import struct
import sys

work, out, published = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])


def digest(data):
    return hashlib.sha256(data).hexdigest()


report = {"schema": "ilinux-v10-stage2-v1", "aura": "1.0.0b20", "revision": "faaeed17",
          "native_tested": False}
for name in ("community", "v10", "v10-log"):
    stage = (work / name / "build/aura.bin").read_bytes()
    magic, version, flags, footprint, run_base = struct.unpack_from("<8sIIQQ", stage, 0x808)
    assert magic == b"AURALOAD" and footprint == len(stage) and run_base == 0, (magic, footprint, run_base)
    assert b"1.0.0b20" in stage, "the build does not carry its release"
    target = out / f"v10-{name}-stage2.bin"
    target.write_bytes(stage)
    report[name] = {"bytes": len(stage), "sha256": digest(stage), "header_version": version, "header_flags": flags}
row = json.loads((out / "dcp-row.json").read_text())["image"].encode()  # read from the pinned fork
assert row in (out / "v10-v10-stage2.bin").read_bytes() and row in (out / "v10-v10-log-stage2.bin").read_bytes()
assert row not in (out / "v10-community-stage2.bin").read_bytes()
theirs = published.read_bytes()
report["published"] = {"bytes": len(theirs), "sha256": digest(theirs),
                       "community_build_identical": theirs == (out / "v10-community-stage2.bin").read_bytes(),
                       "header": list(struct.unpack_from("<8sIIQQ", theirs, 0x808)[1:3])}
report["dcp_row"] = {k: v for k, v in json.loads((out / "dcp-row.json").read_text()).items() if k != "image"}
(out / "candidate.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report))
PY
