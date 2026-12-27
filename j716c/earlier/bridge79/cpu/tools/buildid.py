#!/usr/bin/python3
"""GNU build-ids, read-only, for exact kernel and module identity checks.

    python3 -IB buildid.py live                 # running kernel + modules of interest
    python3 -IB buildid.py bundle MODULES_DIR IMAGE.gz

Live: /sys/kernel/notes and /sys/module/<m>/notes/.note.gnu.build-id (world-readable).
Bundle: the same notes from the staged .ko ELF files and the compressed Image.
"""
import gzip
import re
import json
import os
import struct
import sys

MODULES = ("apple_soc_cpufreq", "macsmc_hwmon", "macsmc_power", "macsmc", "apple_pmp",
           "pmp_report", "clpc")
KO_NAMES = {"apple_soc_cpufreq": "kernel/drivers/cpufreq/apple-soc-cpufreq.ko",
            "macsmc_hwmon": "kernel/drivers/hwmon/macsmc-hwmon.ko",
            "macsmc_power": "kernel/drivers/power/supply/macsmc-power.ko"}


def notes(blob):
    """Yield (name, type, desc) from a run of ELF notes (4-byte aligned, little endian)."""
    pos = 0
    while pos + 12 <= len(blob):
        namesz, descsz, ntype = struct.unpack_from("<III", blob, pos)
        if namesz > 64 or descsz > 4096:
            return
        pos += 12
        name = blob[pos:pos + namesz].rstrip(b"\0")
        pos += (namesz + 3) & ~3
        desc = blob[pos:pos + descsz]
        pos += (descsz + 3) & ~3
        yield name, ntype, desc


def gnu_id(blob):
    for name, ntype, desc in notes(blob):
        if name == b"GNU" and ntype == 3:
            return desc.hex()
    return None


def live():
    out = {"kernel": None, "modules": {}}
    try:
        with open("/sys/kernel/notes", "rb") as f:
            out["kernel"] = gnu_id(f.read())
    except OSError:
        pass
    for m in MODULES:
        try:
            with open(f"/sys/module/{m}/notes/.note.gnu.build-id", "rb") as f:
                out["modules"][m] = gnu_id(f.read())
        except OSError:
            out["modules"][m] = None  # built in, or not loaded
    return out


def elf_build_id(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise ValueError(f"{path}: not a little-endian ELF64 file")
    shoff, = struct.unpack_from("<Q", data, 0x28)
    shentsize, shnum = struct.unpack_from("<HH", data, 0x3A)
    for i in range(shnum):
        base = shoff + i * shentsize
        sh_type, = struct.unpack_from("<I", data, base + 4)
        if sh_type != 7:  # SHT_NOTE
            continue
        off, size = struct.unpack_from("<QQ", data, base + 0x18)
        found = gnu_id(data[off:off + size])
        if found:
            return found
    return None


def image_build_id(path):
    """The vmlinux build-id from a compressed Image.

    /sys/kernel/notes is three notes: "Linux" type 0x100 (1-byte desc, padded), "Linux"
    type 0x101 (4-byte desc), then GNU type 3 with a 20-byte build-id. Match that
    exact layout so the vDSO's own notes (different types) are not taken.
    """
    with gzip.open(path, "rb") as f:
        return kernel_ids(f.read())


def kernel_ids(data):
    """Every build-id in @data laid out as in /sys/kernel/notes."""
    pattern = re.compile(
        re.escape(struct.pack("<III", 6, 1, 0x100) + b"Linux\0\0\0") + b"(?s:.{4})" +
        re.escape(struct.pack("<III", 6, 4, 0x101) + b"Linux\0\0\0") + b"(?s:.{4})" +
        re.escape(struct.pack("<III", 4, 20, 3) + b"GNU\0") + b"(?s:(.{20}))")
    return sorted({m.group(1).hex() for m in pattern.finditer(data)})


def bundle(moddir, image):
    out = {"kernel_candidates": image_build_id(image), "modules": {}}
    for m, rel in KO_NAMES.items():
        p = os.path.join(moddir, rel)
        out["modules"][m] = elf_build_id(p) if os.path.exists(p) else None
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["live"]:
        print(json.dumps(live(), indent=1, sort_keys=True))
    elif sys.argv[1:2] == ["bundle"] and len(sys.argv) == 4:
        print(json.dumps(bundle(sys.argv[2], sys.argv[3]), indent=1, sort_keys=True))
    else:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
