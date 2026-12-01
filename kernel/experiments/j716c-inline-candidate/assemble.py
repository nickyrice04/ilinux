#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Wrap the just-built Aura and exact Linux inputs in offline VM scratch."""
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
WRAPPER_SHA256 = "3e8fff2c09179fc34f89e6ef453e29f0b3bd7b488be296e9afce2257b67642d0"
MARKER = b"J716C-26B131-RAM1"
IMAGE_SHA256 = "623256d6cb8eeaf9c718a382a2bce59de7ab0b3ffb7c2d399cffc4a979292eae"
INITRD_SHA256 = "2a1cd272132bfb0a4506d5efada5b26015603712360aa5069b8e26b667b7ef58"
DT_SHA256 = "541e7e9c0933c3ca8b7e1df2e992bba86444bb5fb6b8a0a5ad43b62739a547bb"
BOOTARGS = "console=tty0 earlycon keep_bootcon rdinit=/init ro loglevel=4 panic=0"


def load_extender():
    path = HERE.parent / "direct31ai/transport/extend_exec.py"
    spec = importlib.util.spec_from_file_location("j716c_ram1_extender", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def placements(inline, runtime, payload, image, initrd):
    top = 0x10A000000
    count = overlaps = 0
    for offset in range(0, inline.ALIGN, inline.PAGE):
        base = 0x100000000 + offset
        model = inline.layout_model(base, runtime, runtime + len(payload), top, base, top,
                                    image, len(initrd), (top + inline.MIB, inline.PAGE))
        if not model["retained_initrd_outside_pool"]:
            raise ValueError("Retained initrd overlapped executable window")
        count += 1
        overlaps += model["raw_input_overlaps_future_pool"]
    return {"modeled_alignment_cases": count, "temporary_overlap_cases": overlaps,
            "native_placement_measured": False}


def main(aura, inputs, out, work):
    extender = load_extender()
    inline = extender.inline
    pins = json.loads((inputs / "artifact-pins.json").read_text())

    def read_pinned(name, max_size):
        data = inline.read_regular(inputs / name, max_size)
        inline.require(inline.digest(data) == pins[name], "staged input hash mismatch")
        return data

    image = read_pinned("Image", inline.MAX_IMAGE)
    inline.require(inline.digest(image) == IMAGE_SHA256, "unexpected matched Linux Image")
    dtb = read_pinned("t6050-j716c-diagnostic.PRIVATE.dtb", 4 * inline.MIB)
    initrd = read_pinned("initramfs-j716c-ram1.cpio.gz", inline.MAX_INITRD)
    inline.require(inline.digest(dtb) == DT_SHA256 and inline.digest(initrd) == INITRD_SHA256,
                   "unexpected diagnostic DT or collector")
    init_info = inline.initrd_info(initrd)
    plain, _ = inline.gunzip_member(initrd, inline.MAX_CPIO)
    inline.require(MARKER in plain, "collector build marker missing")
    loader = inline.read_regular(out / "aura.bin", inline.SLOT)
    inline.require(loader[0x808:0x810] == b"AURALOAD", "invalid Aura load header")
    runtime = struct.unpack_from("<Q", loader, 0x818)[0]
    inline.require(runtime == len(loader) and runtime % inline.PAGE == 0, "non-exact Aura runtime extent")
    markers = (b"AURA ENTRY", b"OBSERVED OS LOADER", b"OS LOADER MISMATCH", b"FINAL DT REJECTED")
    inline.require(all(MARKER + b"  " + phase in loader for phase in markers),
                   "compiled stage markers missing")
    # Set the new profile on this private import of the frozen formatter.
    inline.BASELINE_SHA256 = inline.digest(loader)
    inline.BOOTARGS = BOOTARGS
    payload = inline.make_payload(image, dtb, initrd)
    raw = loader + payload
    model = placements(inline, runtime, payload, inline.image_info(image), initrd)
    raw_path = work / "inline.raw"
    bare_path = work / "inline.bare"
    raw_path.write_bytes(raw)
    wrapper = aura / "tools/macho_boot_object.py"
    inline.require(hashlib.sha256(wrapper.read_bytes()).hexdigest() == WRAPPER_SHA256, "wrapper pin mismatch")
    subprocess.run([sys.executable, "-I", "-B", str(wrapper), str(raw_path), str(bare_path)],
                   check=True, timeout=60)
    bare = inline.read_regular(bare_path, 40 * inline.MIB)
    candidate = out / "aura-J716C-26B131-RAM1.PRIVATE.macho"
    result = extender.write_output(bare, raw, image, dtb, initrd, candidate)
    full = inline.read_regular(candidate, extender.pad.MAX_OUTPUT)
    # Both UUIDs and prelink identity must still cover the appended raw input.
    extender.wrapper_identity(full, raw, extender.pad.inspect(full))
    result.update({
        "schema": "ilinux-j716c-ram1-offline-candidate-v1",
        "aura_commit": "9da61857f9d9262bd64c023fbc1b18315b12d0af",
        "kernel_commit": "a59e709c737777495c84541c6afb6c862bb79227",
        "marker": MARKER.decode(), "bootargs": BOOTARGS, "inputs": pins,
        "collector": init_info, "wrapper_sha256": WRAPPER_SHA256, "placement_model": model,
        "compiled_dt_gate_tested_in_vm": True, "candidate_file": candidate.name,
        "firmware_acceptance": "NOT_RUN", "native_smp": "NOT_RUN",
        "enrolled": False, "native_ready": False, "restart_ready": False,
    })
    (out / "candidate.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    if sys.platform != "linux" or len(sys.argv) != 5:
        raise SystemExit("Run in the isolated Linux build VM.")
    main(*map(Path, sys.argv[1:]))
