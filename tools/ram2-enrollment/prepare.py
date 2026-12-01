#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render the previously tested Lab-only tools for one exact RAM2 image, inside build/."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "tools/ram1-enrollment"
RAM1 = "5a8f3d059a89392c7baad2d56bc53be4b017468df4370a7406daa5148337b578"
RAM2 = "1b1b0f5b2f3910fa95a988dc580451e670047a6b322953a4d652fc2a3331bbb0"
OLD_HELPER = "a304532f62aedd21780e77a96ab1194a9ba4837aa19ef9ee7a902b21fc47066a"
M5_HELPER = "8adec0708ee49edbaeb701249cd3b358d7d9a2f3c39b43f56dc69419e5a39bb8"
PINS = {
    "stage_candidate.py": "5204597832f5e3f74d694ab5831922c7abd1d65b988bbe9e2a08e49b90d03117",
    "verify_selected.py": "945cea253e132dc18d7891fca2b8a1fc36b96bd3443ce769f45d16394aae901a",
    "build_classifier.py": "fbefd0ebbcb5c2653f33f9b16bcca804a85b61b1df5f0223dfec8d28b4bf1e16",
    "classify.c": "dee4d05554512a2e5c05531c2bef9eafbb6892a6b9dceb57834e7af9f7944597",
    "enroll_recovery_v3.sh": "dce9528147770567e11af7d179d6189692cb072cf9436acab13608c08284e3b3",
}


def render(name):
    data = (BASE / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != PINS[name]:
        raise ValueError(f"Historical source mismatch: {name}")
    source = data.decode()
    # The old C/Python/Recovery files intentionally remain usable with their historical pins.
    if name == "stage_candidate.py":
        source = source.replace("j716c-inline-candidate-v4/", "j716c-inline-candidate-ram2-v2/")
    source = source.replace("ram1", "ram2").replace("RAM1", "RAM2")
    return source.replace(RAM1, RAM2).replace(OLD_HELPER, M5_HELPER).encode()


def prepare(name):
    if not re.fullmatch(r"ram2-enrollment-[a-z0-9-]{1,40}", name):
        raise ValueError("Use a fresh ram2-enrollment-* directory name")
    build = ROOT / "build"
    if build.resolve() != build:
        raise ValueError("Expected the regular workspace build directory")
    build.mkdir(mode=0o700, exist_ok=True)
    public = json.loads((ROOT / "native/boot/26b131-ram2-offline.json").read_text())
    if public["image"] != {"bytes": 153190400, "sha256": RAM2}:
        raise ValueError("Candidate and offline build receipt disagree")
    artifacts = {file: render(file) for file in PINS}
    if artifacts["enroll_recovery_v3.sh"] != Path(__file__).with_name("enroll_recovery.sh").read_bytes():
        raise ValueError("Published Recovery copy differs from the fixed source and image profile")
    hashes = {file: hashlib.sha256(data).hexdigest() for file, data in artifacts.items()}
    destination = build / name
    # Each run has its own kit. Return the review hashes only after every file is written.
    destination.mkdir(mode=0o700)
    for file, data in artifacts.items():
        with (destination / file).open("xb") as output:
            output.write(data)
    return hashes


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory_name")
    print(json.dumps(prepare(cli.parse_args().directory_name), sort_keys=True))
