#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build a read-only exact-RAM1 specimen classifier from pinned original code."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CANDIDATE_BYTES = 153_190_400
CANDIDATE_SHA256 = "5a8f3d059a89392c7baad2d56bc53be4b017468df4370a7406daa5148337b578"
PINS = {
    "tools/boot-object31aj-native/core.c":
        "2e9882eae113e24ba2023fa2843fe8447f3da4ec7e022591d5ca46d987bfcdd8",
    "tools/boot-object31aj-native/reader.h":
        "bfa3bfe2af667e4b54db1913c80a35d9da4e343cddbc182464d08be674fcbf99",
    "tools/codec31av/buffer_proposal.c":
        "a64b78a2dccfa3ee986d8a9d421d799d7c8aec48c727a965090b4bd145ec312a",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(output, sanitize=False):
    output = Path(output).absolute()
    if ((ROOT / "build") not in output.parents or output.exists() or ".." in output.parts
            or output.is_symlink() or any(part.is_symlink() for part in output.parents)):
        raise ValueError("Choose a new output directory under the workspace build directory")
    sources = {}
    for name, expected in PINS.items():
        data = (ROOT / name).read_bytes()
        if sha(data) != expected:
            raise ValueError(f"Pinned classifier dependency changed: {name}")
        sources[Path(name).name] = data
    sources["classify.c"] = (HERE / "classify.c").read_bytes()
    output.mkdir(mode=0o700, parents=True)
    src = output / "source"
    src.mkdir(mode=0o700)
    for name, data in sources.items():
        (src / name).write_bytes(data)
    binary = output / "ram1-classify"
    flags = [
        "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-deprecated-declarations",
        "-arch", "arm64", "-mmacosx-version-min=13.0", "-Wl,-dead_strip",
        "-DWORKSPACE_ROOT=" + json.dumps(str(ROOT)),
        f"-DCANDIDATE_BYTES={CANDIDATE_BYTES}",
        "-DCANDIDATE_SHA256=" + json.dumps(CANDIDATE_SHA256),
    ]
    if sanitize:
        flags.extend(("-fsanitize=address,undefined", "-fno-omit-frame-pointer"))
    subprocess.run(["/usr/bin/xcrun", "clang", *flags, str(src / "classify.c"),
                    "-lcompression", "-o", str(binary)], check=True, timeout=60)
    receipt = {
        "schema": "ilinux-ram1-candidate-classifier-build-v1",
        "sources": {name: sha(data) for name, data in sources.items()},
        "candidate_bytes": CANDIDATE_BYTES,
        "candidate_sha256": CANDIDATE_SHA256,
        "binary_sha256": sha(binary.read_bytes()),
        "sanitized": sanitize,
        "settings_changed": False,
        "native_ready": False,
    }
    (output / "build-result.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.sanitize), sort_keys=True))
