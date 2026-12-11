#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Make the repair initramfs from v9's own (README.md in this folder).

  python3 -I -B make_repair_initramfs.py [V9_INITRAMFS] [OUT]

V9_INITRAMFS defaults to the EFI partition copy the owner made on December 6, and must be kit v9's
initramfs as the SSD install wrote it (pinned below). The result is that initramfs with:
- one line added to init, which sources /repair.sh after the root is mounted and before systemd
  starts;
- repair.sh;
- /restore/7.3.0-1-51-ARCH: kit v9's own module folder, read from the kit v9 root image (job 104,
  pinned), which is what the SSD install copied. repair.sh copies it into place when the root has
  lost it.
Everything else (programs, modules, the root search) is byte for byte v9's. The output is
deterministic, so the macOS line can pin it. It goes to build/, never into Git: it is a binary built
from the kit.
"""
import gzip
import hashlib
from pathlib import Path
import stat
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
V9 = (8338023, "700e3870c0de71fa43188aab142c2b4442a2791f2104885f97eef585394400be")  # kit v9's SSD initramfs
KIT_ROOT = (ROOT / "build/j716c-v9-speaker-root-v4/job/out/omarchy-v9.cpio.zst",
            "a4aeeb4c7a732c1c5b1d36d2d867e7f4558fc01ef8619886aa03d4f90b952a1f")  # job 104's root image
RELEASE = "7.3.0-1-51-ARCH"
WIFI = (f"kernel/drivers/net/wireless/apple/centauri/t6050/apple_centauri_t6050.ko",
        "afe49b1324a7dd8c9c98ee6669c05d07999f6eb845f99001374b02c2299a320a")  # the kit's pin for -51
RESULT = "89c5ec95d4d9a6a25877101ffdee4b1f0939c8be0b01c8d94e03208267c0fe93"  # what make() gives
DEFAULT_IN = ROOT / "build/m5-efi-copy-20261206-162359/aurora/v9/initramfs.cpio.gz"
DEFAULT_OUT = ROOT / "build/repair-modules/repair-initramfs.cpio.gz"
HOOK_BEFORE = "exec switch_root /new_root /usr/lib/systemd/systemd\n"
HOOK = ". /repair.sh\n"
DIR = stat.S_IFDIR | 0o755
FILE = stat.S_IFREG | 0o644


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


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


def kit_modules(image=KIT_ROOT[0]):
    """[(relative path, data or None for a folder)] of the kit root's -51 module folder, sorted.

    Read straight from the image's zstd newc stream: unpacking it onto this Mac's case-insensitive
    disk would fold names that differ only in case (xt_DSCP.ko and xt_dscp.ko) into one file.
    """
    from compression import zstd
    if sha256_file(image) != KIT_ROOT[1]:
        raise ValueError("the kit v9 root image is not job 104's")
    prefix = f"usr/lib/modules/{RELEASE}/"
    items = {}
    with zstd.open(image, "rb") as stream:
        def read(n):
            data = stream.read(n)
            if len(data) != n:
                raise ValueError("the root image ends early")
            return data
        offset = 0
        while True:
            header = read(110)
            if header[:6] != b"070701":
                raise ValueError("the root image is not a newc archive")
            f = [int(header[6 + 8 * i:14 + 8 * i], 16) for i in range(13)]
            mode, nlink, size, nsize = f[1], f[4], f[6], f[11]
            name = read(nsize)[:-1].decode()
            offset += 110 + nsize
            read(-offset % 4)
            offset += -offset % 4
            if name == "TRAILER!!!":
                break
            data = read(size)
            offset += size
            read(-offset % 4)
            offset += -offset % 4
            if name.startswith(prefix):
                rel = name[len(prefix):]
                if stat.S_ISDIR(mode):
                    items[rel] = None
                elif stat.S_ISREG(mode) and nlink == 1 and stat.S_IMODE(mode) == 0o644:
                    items[rel] = data
                else:
                    raise ValueError("unexpected entry in the module folder: " + rel)
    files = {k: v for k, v in items.items() if v is not None}
    folded = {k.lower() for k in files}
    if not files.get("modules.dep") or hashlib.sha256(files.get(WIFI[0]) or b"").hexdigest() != WIFI[1]:
        raise ValueError("the kit's -51 module folder is not the one the kit pinned")
    print(f"kit -51 folder: {len(files)} files ({len(files) - len(folded)} names that differ only in case), "
          f"{sum(v is None for v in items.values())} folders")
    return sorted(items.items())


def make(v9_gz, script, modules):
    if len(v9_gz) != V9[0] or hashlib.sha256(v9_gz).hexdigest() != V9[1]:
        raise ValueError("this is not kit v9's SSD initramfs")
    entries = parse(gzip.decompress(v9_gz))
    names = [e[0] for e in entries]
    if names.count("init") != 1 or "repair.sh" in names or any(n == "restore" or n.startswith("restore/") for n in names):
        raise ValueError("unexpected initramfs layout")
    out = []
    for name, mode, data, rdev in entries:
        if name == "init":
            text = data.decode()
            if text.count(HOOK_BEFORE) != 1:
                raise ValueError("init has no single switch_root line to hook")
            data = text.replace(HOOK_BEFORE, HOOK + HOOK_BEFORE).encode()
        out.append((name, mode, data, rdev))
    out.append(("repair.sh", FILE, script, (0, 0)))
    out.append(("restore", DIR, b"", (0, 0)))
    out.append((f"restore/{RELEASE}", DIR, b"", (0, 0)))
    for name, data in modules:
        out.append((f"restore/{RELEASE}/{name}", DIR if data is None else FILE, data or b"", (0, 0)))
    return gzip.compress(newc(out), compresslevel=9, mtime=0)


def main(argv):
    src = Path(argv[1]) if len(argv) > 1 else DEFAULT_IN
    dst = Path(argv[2]) if len(argv) > 2 else DEFAULT_OUT
    image = make(src.read_bytes(), (HERE / "repair.sh").read_bytes(), kit_modules())
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(image)
    digest = hashlib.sha256(image).hexdigest()
    print(f"{dst}: {len(image)} bytes, sha256 {digest}" + ("" if digest == RESULT else " (NOT the pinned result)"))
    return 0 if digest == RESULT else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
