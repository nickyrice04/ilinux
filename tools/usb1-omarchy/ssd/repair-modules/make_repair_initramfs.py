#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Make the repair initramfs from v9's own (README.md in this folder).

  python3 -I -B make_repair_initramfs.py [V9_INITRAMFS] [OUT]

V9_INITRAMFS defaults to the EFI partition copy the owner made on December 6, and must be kit v9's
initramfs as the SSD install wrote it (pinned below). The result is that initramfs with one line
added to init, which sources /repair.sh after the root is mounted and before systemd starts, and
with repair.sh added. Everything else (programs, modules, the root search) is byte for byte v9's.
The output is deterministic, so the macOS line can pin it. It goes to build/, never into Git: it is
a binary built from the kit.
"""
import gzip
import hashlib
from pathlib import Path
import stat
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
V9 = (8338023, "700e3870c0de71fa43188aab142c2b4442a2791f2104885f97eef585394400be")  # kit v9's SSD initramfs
RESULT = "c450bff7dc98c934fa1a90fe9caa005e6c65300d4f41e3ceea34b738cd593f9f"  # what make() gives for it
DEFAULT_IN = ROOT / "build/m5-efi-copy-20261206-162359/aurora/v9/initramfs.cpio.gz"
DEFAULT_OUT = ROOT / "build/repair-modules/repair-initramfs.cpio.gz"
HOOK_BEFORE = "exec switch_root /new_root /usr/lib/systemd/systemd\n"
HOOK = ". /repair.sh\n"


def parse(data):
    """[(name, mode, data, (rdevmajor, rdevminor))] of a newc archive."""
    entries, at = [], 0
    while True:
        if data[at:at + 6] != b"070701":
            raise ValueError("not a newc archive at %d" % at)
        f = [int(data[at + 6 + 8 * i:at + 14 + 8 * i], 16) for i in range(13)]
        mode, size, nsize = f[1], f[6], f[11]
        name = data[at + 110:at + 110 + nsize - 1].decode()
        at = (at + 110 + nsize + 3) & ~3
        if name == "TRAILER!!!":
            return entries
        entries.append((name, mode, data[at:at + size], (f[9], f[10])))
        at = (at + size + 3) & ~3


def newc(entries):
    """The same layout ilinux-ssd-install writes: inodes from 1, owner root, mtime 0, 512-padded."""
    out = bytearray()
    for inode, (name, mode, data, (major, minor)) in enumerate(list(entries) + [("TRAILER!!!", 0, b"", (0, 0))], start=1):
        path = name.encode() + b"\0"
        trailer = name == "TRAILER!!!"
        fields = (0 if trailer else inode, mode, 0, 0, 1, 0, len(data), 0, 0, major, minor, len(path), 0)
        out += b"070701" + b"".join(b"%08x" % field for field in fields) + path
        out += bytes(-len(out) % 4) + data
        out += bytes(-len(out) % 4)
    return bytes(out + bytes(-len(out) % 512))


def make(v9_gz, script):
    if len(v9_gz) != V9[0] or hashlib.sha256(v9_gz).hexdigest() != V9[1]:
        raise ValueError("this is not kit v9's SSD initramfs")
    entries = parse(gzip.decompress(v9_gz))
    names = [e[0] for e in entries]
    if names.count("init") != 1 or "repair.sh" in names:
        raise ValueError("unexpected initramfs layout")
    out = []
    for name, mode, data, rdev in entries:
        if name == "init":
            text = data.decode()
            if text.count(HOOK_BEFORE) != 1:
                raise ValueError("init has no single switch_root line to hook")
            data = text.replace(HOOK_BEFORE, HOOK + HOOK_BEFORE).encode()
        out.append((name, mode, data, rdev))
    out.append(("repair.sh", stat.S_IFREG | 0o644, script, (0, 0)))
    return gzip.compress(newc(out), compresslevel=9, mtime=0)


def main(argv):
    src = Path(argv[1]) if len(argv) > 1 else DEFAULT_IN
    dst = Path(argv[2]) if len(argv) > 2 else DEFAULT_OUT
    image = make(src.read_bytes(), (HERE / "repair.sh").read_bytes())
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(image)
    digest = hashlib.sha256(image).hexdigest()
    print(f"{dst}: {len(image)} bytes, sha256 {digest}" + ("" if digest == RESULT else " (NOT the pinned result)"))
    return 0 if digest == RESULT else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
