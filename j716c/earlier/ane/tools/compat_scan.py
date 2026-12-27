#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline scan of accel/ane kernel modules: hashes, firmware pins, compatibles.

Reads module files only (plain, .zst or .xz). Never touches /dev or sysfs.
Usage: python3 -I tools/compat_scan.py NAME=MODULE_DIR [NAME=MODULE_DIR ...] > evidence/compat.json
"""
import hashlib
import json
import lzma
import pathlib
import re
import subprocess
import sys

FW = re.compile(rb"\b(2[67]\.[0-9](?:\.[0-9])? 2[0-9][A-Z][0-9]+[a-z]?(?:/2[0-9][A-Z][0-9]+)?)\x00")
SYM = re.compile(rb"\b(ane_t(?:6050|8142|8152)_[a-z0-9_]+)\x00")
ALIAS = re.compile(rb"alias=of:N\*T\*C(apple,[a-z0-9-]+)\x00")


def raw(path):
    data = path.read_bytes()
    if path.suffix == ".zst":
        return subprocess.run(["zstd", "-dcq"], input=data, capture_output=True, check=True).stdout
    if path.suffix == ".xz":
        return lzma.decompress(data)
    return data


def scan(directory):
    out = {}
    for path in sorted(pathlib.Path(directory).glob("*.ko*")):
        data = raw(path)
        name = path.name.split(".ko")[0]
        out[name] = {
            "sha256_file": hashlib.sha256(path.read_bytes()).hexdigest(),
            "firmware_builds": sorted({m.decode() for m in FW.findall(data)}),
            "board_symbols": sorted({m.decode() for m in SYM.findall(data)}),
            "of_compatibles": sorted({m.decode() for m in ALIAS.findall(data)}),
        }
    return out


def main(args):
    if not args or any("=" not in a for a in args):
        sys.exit(__doc__)
    result = {name: scan(d) for name, d in (a.split("=", 1) for a in args)}
    t = {k: set(v.get("ane_t6021", {}).get("board_symbols", [])) for k, v in result.items()}
    names = list(t)
    if len(names) == 2:
        a, b = names
        result["diff_ane_t6021_symbols"] = {f"only_{a}": sorted(t[a] - t[b]), f"only_{b}": sorted(t[b] - t[a])}
    json.dump(result, sys.stdout, indent=1, sort_keys=True)
    print()


if __name__ == "__main__":
    main(sys.argv[1:])
