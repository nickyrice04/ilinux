#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify M1's two private files and replay the upstream transfer without a USB device."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MEMBERS = (
    "proxyclient/tools/chainload.py",
    "proxyclient/aura/proxyutils.py",
    "proxyclient/aura/proxy.py",
)


def verify_file(path, pin, expected_size=None):
    if expected_size is not None and path.stat().st_size != expected_size:
        raise ValueError(f"Unexpected length for {path.name}")
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    if checksum.hexdigest() != pin:
        raise ValueError(f"Unexpected digest for {path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("delivery", type=Path, help="Folder with the two private files")
    parser.add_argument("aura_archive", type=Path, help="The retained 9da61857f9d9 source archive")
    args = parser.parse_args()
    receipt = json.loads((ROOT / "native/boot/26b131-usb1-receipt.json").read_text())
    for name in ("ilinux-usb1.zip", "diagnostic-stage2.bin"):
        record = receipt["transfer"][name]
        verify_file(args.delivery / name, record["sha256"], record["bytes"])
    pins = {path: pin for pin, path in (line.split("  ") for line in
            (HERE / "usb1-inputs.sha256").read_text().splitlines())}
    verify_file(args.aura_archive, pins["/mnt/inputs/source.tar.gz"])
    with tempfile.TemporaryDirectory() as tmp, tarfile.open(args.aura_archive, "r:gz") as archive:
        source = Path(tmp)
        seen = set()
        for member in archive:
            _, _, name = member.name.partition("/")
            if name not in MEMBERS:
                continue
            if name in seen or not member.isfile() or not 0 < member.size < 512 * 1024:
                raise ValueError("Unexpected Aura member")
            seen.add(name)
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as part:
                path.write_bytes(part.read())
        if seen != set(MEMBERS):
            raise ValueError("Incomplete Aura source")
        package = args.delivery / "diagnostic-stage2.bin"
        pin = receipt["transfer"][package.name]["sha256"]
        subprocess.run([sys.executable, "-IB", str(HERE / "rehearse_usb.py"),
                        str(source), str(package), pin], check=True)


if __name__ == "__main__":
    main()
