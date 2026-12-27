#!/usr/bin/python3 -IB
"""Count x86 ELF files in project folders by the header fields that decide a launch route.

Reads ELF headers, program headers, the interpreter string and the dynamic table. Never maps, loads or runs a file.
Prints totals only. Paths are given on the command line and stay out of the report.
"""
import collections
import os
import stat
import struct
import sys

LIMIT = 60000


def describe(fd, size):
    h = os.pread(fd, 64, 0)
    if len(h) < 52 or h[:4] != b"\x7fELF" or h[5:7] != b"\1\1" or h[4] not in (1, 2):
        return None
    wide = h[4] == 2
    kind, machine = struct.unpack_from("<HH", h, 16)
    if (machine, wide) not in ((62, True), (3, False)) or kind not in (2, 3):
        return None
    if wide:
        entry, table = struct.unpack_from("<QQ", h, 24)
        row, count = struct.unpack_from("<HH", h, 54)
    else:
        entry, table = struct.unpack_from("<II", h, 24)
        row, count = struct.unpack_from("<HH", h, 42)
    if row != (56 if wide else 32) or not 0 < count <= 256 or table + row * count > size:
        return None
    raw = os.pread(fd, row * count, table)
    interp, dynamic, pages = None, None, False
    loads = []
    for i in range(count):
        if wide:
            code, flags, off, va, _, length, memory, _ = struct.unpack_from("<IIQQQQQQ", raw, i * row)
        else:
            code, off, va, _, length, memory, flags, _ = struct.unpack_from("<8I", raw, i * row)
        if code == 1:
            loads.append((off, va, memory, flags))
        elif code == 3 and length <= 256:
            interp = os.pread(fd, length, off).rstrip(b"\0")
        elif code == 2 and length <= 1 << 16:
            dynamic = os.pread(fd, length, off)
    pie = False
    if dynamic:
        for tag, value in struct.iter_unpack("<QQ" if wide else "<II", dynamic[:len(dynamic) // (16 if wide else 8) * (16 if wide else 8)]):
            if tag == 0:
                break
            if tag == 0x6FFFFFFB:
                pie = bool(value & 0x08000000)
    pages = any((va - off) % 16384 for off, va, _, _ in loads)
    return dict(bits=64 if wide else 32, kind="EXEC" if kind == 2 else "DYN", entry=bool(entry),
                interp=interp, pie=pie, misaligned16k=pages)


def main(roots):
    seen, tally, checked = set(), collections.Counter(), 0
    for root in roots:
        for folder, dirs, files in os.walk(root, followlinks=False):
            dirs[:] = [d for d in dirs if d not in (".git",)]
            for name in files:
                path = os.path.join(folder, name)
                try:
                    info = os.lstat(path)
                    if not stat.S_ISREG(info.st_mode) or info.st_size < 64 or (info.st_dev, info.st_ino) in seen:
                        continue
                    seen.add((info.st_dev, info.st_ino))
                    checked += 1
                    if checked > LIMIT:
                        raise SystemExit("File limit reached. Narrow the roots.")
                    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
                except OSError:
                    continue
                try:
                    found = describe(fd, info.st_size)
                except (OSError, struct.error):
                    found = None
                finally:
                    os.close(fd)
                if found:
                    interp = found["interp"]
                    label = ("none" if interp is None else "glibc" if b"ld-linux" in interp else
                             "musl" if b"musl" in interp else "other")
                    tally[(found["bits"], found["kind"], "entry" if found["entry"] else "no entry", "interp " + label,
                           "PIE flag" if found["pie"] else "no PIE flag",
                           "16K-misaligned" if found["misaligned16k"] else "16K-congruent")] += 1
    print("regular files checked", checked)
    for key, n in sorted(tally.items(), key=str):
        print(n, *key, sep="\t")


if __name__ == "__main__":
    main(sys.argv[1:])
