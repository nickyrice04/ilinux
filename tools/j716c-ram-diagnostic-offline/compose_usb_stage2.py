#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compose Cooper's RAM Stage 2 with the retained diagnostic for offline replay."""
import argparse
import json
import os
from pathlib import Path
import runpy
import struct
import tempfile


ROOT = Path(__file__).resolve().parents[2]
CANDIDATE = ROOT / "kernel/experiments/j716c-inline-candidate/assemble.py"
STAGE2 = ROOT / "build/j716c-community-graphics/build-v1/job/out/aura/graphics-stage2/aura.bin"
STAGE2_SHA256 = "1d78b7a4679e72c427e5ea0b0b8f460884fe6f732d7afb80d25ce045b914a92b"
INPUTS = ROOT / "build/j716c-inline-candidate-ram2-v2/inputs"


def compose():
    recipe = runpy.run_path(str(CANDIDATE))
    inline = recipe["load_extender"]().inline
    inline.BOOTARGS = recipe["BOOTARGS"]

    def read(path, limit, expected):
        data = inline.read_regular(path, limit)
        inline.require(inline.digest(data) == expected, "Input digest mismatch: " + path.name)
        return data

    stage = read(STAGE2, inline.SLOT, STAGE2_SHA256)
    magic, version, flags, extent, run_base = struct.unpack_from("<8sIIQQ", stage, 0x808)
    inline.require((magic, version, flags, extent, run_base) == (b"AURALOAD", 1, 1, len(stage), 0),
                   "Expected unmodified raw Stage 2")
    kernel = read(INPUTS / "Image", inline.MAX_IMAGE, recipe["IMAGE_SHA256"])
    dt = read(INPUTS / "t6050-j716c-diagnostic.PRIVATE.dtb", 4 * inline.MIB, recipe["DT_SHA256"])
    root = read(INPUTS / "initramfs-j716c-ram1.cpio.gz", inline.MAX_INITRD, recipe["INITRD_SHA256"])
    package = stage + inline.make_payload(kernel, dt, root)
    receipt = inline.verify_payload(package[extent:], kernel, dt, root)
    return package, dict(scope="OFFLINE_PACKAGE_BYTES", native_ready=False,
                         stage2_bytes=extent, stage2_sha256=STAGE2_SHA256,
                         package_bytes=len(package), package_sha256=inline.digest(package),
                         payload=receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="New private file under the workspace build directory")
    output = parser.parse_args().output
    if output is not None:
        output = output.resolve()
        if (ROOT / "build") not in output.parents:
            parser.error("Output must be inside the workspace build directory")
    package, receipt = compose()
    if output is not None:
        with tempfile.NamedTemporaryFile(dir=output.parent) as stream:
            stream.write(package)
            stream.seek(0)
            if stream.read() != package:
                raise OSError("Package readback mismatch")
            os.link(stream.name, output)
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
