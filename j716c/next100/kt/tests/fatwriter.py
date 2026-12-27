"""Test-only FAT16/32 writer: builds realistic ESP images for ktrial.fat. The tool itself never writes FAT.

Images come from mkfs.fat (dosfstools). This adds directories and files with 8.3 and long names the way
Linux vfat does (or short names with the NT lower-case flags), keeps every FAT copy and the FAT32 FSInfo free
count consistent, and can place a file's first cluster deliberately (for the 4 KiB alignment cases). Tests
check each well-formed image with `fsck.fat -n`, an independent implementation, before reading it.
"""
from __future__ import annotations

import os
import struct
import subprocess
from pathlib import Path

SHORT_OK = set(b"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!#$%&'()-@^_`{}~")
DATE = ((2026 - 1980) << 9) | (12 << 5) | 21


def mkfs(path: Path, mib: int, *args: str) -> Path:
    """A sparse image formatted by mkfs.fat, e.g. mkfs(p, 300, "-F", "32", "-S", "4096", "-s", "1")."""
    with open(path, "wb") as f:
        f.truncate(mib << 20)
    subprocess.run(["mkfs.fat", "-n", "EFI", "-i", "0e5bface", *args, str(path)], check=True,
                   capture_output=True)
    return path


def fsck(path: Path) -> tuple[int, str, list[str]]:
    """(exit status, output, files listed) from `fsck.fat -n -v -l` (read-only, no repairs)."""
    r = subprocess.run(["fsck.fat", "-n", "-v", "-l", str(path)], capture_output=True, text=True)
    out = r.stdout + r.stderr
    files = [line[len("Checking file "):].split(" (")[0] for line in out.splitlines()
             if line.startswith("Checking file ")]
    return r.returncode, out, files


def _short(name: str, taken: set[bytes], nt_lower: bool) -> tuple[bytes, int, bool]:
    """(11-byte short name, NT case flags, needs a long name)."""
    base, _, ext = name.rpartition(".") if "." in name[1:] else (name, "", "")
    plain = (0 < len(base) <= 8 and len(ext) <= 3 and "." not in base and
             all(c in SHORT_OK for c in (base + ext).upper().encode("ascii", "replace")))
    if plain:
        short = base.upper().encode().ljust(8) + ext.upper().encode().ljust(3)
        if base + ext == (base + ext).upper():
            return short, 0, False
        if nt_lower and base in (base.lower(), base.upper()) and ext in (ext.lower(), ext.upper()):
            return short, (0x08 if base == base.lower() and base != base.upper() else 0) | \
                (0x10 if ext and ext == ext.lower() and ext != ext.upper() else 0), False
        if short not in taken:
            return short, 0, True
    clean = lambda s: bytes(c if c in SHORT_OK else ord("_") for c in s.upper().encode("ascii", "replace")
                            if c != ord(" ") and c != ord("."))
    b, e = clean(base) or b"_", clean(ext)[:3]
    for n in range(1, 100000):
        tail = b"~%d" % n
        short = (b[:8 - len(tail)] + tail).ljust(8) + e.ljust(3)
        if short not in taken:
            return short, 0, True
    raise RuntimeError("short name space exhausted")


def _checksum(short11: bytes) -> int:
    s = 0
    for c in short11:
        s = (((s & 1) << 7) + (s >> 1) + c) & 0xFF
    return s


def _lfn(name: str, short11: bytes) -> list[bytes]:
    units = name.encode("utf-16-le")
    units += b"\x00\x00" if len(units) % 26 else b""
    units = units.ljust(-(-len(units) // 26) * 26, b"\xff")
    parts = [units[i:i + 26] for i in range(0, len(units), 26)]
    out, chk = [], _checksum(short11)
    for seq in range(len(parts), 0, -1):
        p = parts[seq - 1]
        out.append(bytes([seq | (0x40 if seq == len(parts) else 0)]) + p[0:10] + bytes([0x0F, 0, chk]) +
                   p[10:22] + b"\x00\x00" + p[22:26])
    return out


def _entry(short11: bytes, attr: int, cluster: int, size: int, nt: int = 0) -> bytes:
    return (short11 + bytes([attr, nt, 0]) + struct.pack("<HHHHHHHI", 0, DATE, DATE, cluster >> 16, 0, DATE,
                                                         cluster & 0xFFFF, size))


class Writer:
    def __init__(self, path: Path):
        self.f = open(path, "r+b")
        bs = self._r(0, 512)
        self.bps, self.spc = struct.unpack_from("<H", bs, 11)[0], bs[13]
        self.reserved, self.nfats = struct.unpack_from("<H", bs, 14)[0], bs[16]
        root_entries = struct.unpack_from("<H", bs, 17)[0]
        total = struct.unpack_from("<H", bs, 19)[0] or struct.unpack_from("<I", bs, 32)[0]
        self.fatsz = struct.unpack_from("<H", bs, 22)[0] or struct.unpack_from("<I", bs, 36)[0]
        self.first_root = self.reserved + self.nfats * self.fatsz
        self.root_sectors = (root_entries * 32 + self.bps - 1) // self.bps
        self.first_data = self.first_root + self.root_sectors
        self.clusters = (total - self.first_data) // self.spc
        assert self.clusters >= 4085, "the test writer handles FAT16 and FAT32"
        self.fat32 = self.clusters >= 65525
        self.root = struct.unpack_from("<I", bs, 44)[0] if self.fat32 else None
        self.fsinfo = struct.unpack_from("<H", bs, 48)[0] if self.fat32 else 0
        self.cb = self.bps * self.spc
        self.eoc = 0x0FFFFFFF if self.fat32 else 0xFFFF

    def close(self) -> None:
        self.f.flush()
        os.fsync(self.f.fileno())
        self.f.close()

    def _r(self, off: int, n: int) -> bytes:
        self.f.seek(off)
        return self.f.read(n)

    def _w(self, off: int, data: bytes) -> None:
        self.f.seek(off)
        self.f.write(data)

    # ------------------------------------------------------------------------------------------- FAT
    def offset(self, cluster: int) -> int:
        return (self.first_data + (cluster - 2) * self.spc) * self.bps

    def _fat_off(self, c: int) -> int:
        return self.reserved * self.bps + c * (4 if self.fat32 else 2)

    def get(self, c: int) -> int:
        if self.fat32:
            return struct.unpack("<I", self._r(self._fat_off(c), 4))[0] & 0x0FFFFFFF
        return struct.unpack("<H", self._r(self._fat_off(c), 2))[0]

    def set(self, c: int, v: int) -> None:
        for i in range(self.nfats):
            off = self._fat_off(c) + i * self.fatsz * self.bps
            if self.fat32:
                old = struct.unpack("<I", self._r(off, 4))[0]
                self._w(off, struct.pack("<I", (old & 0xF0000000) | v))
            else:
                self._w(off, struct.pack("<H", v))

    def _free_count(self, delta: int) -> None:
        if self.fat32 and self.fsinfo:
            off = self.fsinfo * self.bps + 488
            free = struct.unpack("<I", self._r(off, 4))[0]
            if free != 0xFFFFFFFF:
                self._w(off, struct.pack("<I", free - delta))

    def alloc(self, n: int, first=None) -> list[int]:
        """n free clusters chained; `first` (a predicate on the cluster's byte offset) picks the first one."""
        out: list[int] = []
        for c in range(2, self.clusters + 2):
            if len(out) == n:
                break
            if self.get(c) == 0 and (out or first is None or first(self.offset(c))):
                out.append(c)
        assert len(out) == n, "image full (or no cluster satisfies the placement)"
        for a, b in zip(out, out[1:] + [None]):
            self.set(a, self.eoc if b is None else b)
        self._free_count(n)
        return out

    def chain(self, c: int) -> list[int]:
        out = []
        while 2 <= c < 0x0FFFFFF8 and (self.fat32 or c < 0xFFF8):
            out.append(c)
            c = self.get(c)
        return out

    # ------------------------------------------------------------------------------------- directories
    def _slots(self, cluster) -> list[tuple[int, bytes]]:
        if cluster is None:
            base = self.first_root * self.bps
            data = self._r(base, self.root_sectors * self.bps)
            return [(base + i, data[i:i + 32]) for i in range(0, len(data), 32)]
        out = []
        for c in self.chain(cluster):
            data = self._r(self.offset(c), self.cb)
            out += [(self.offset(c) + i, data[i:i + 32]) for i in range(0, self.cb, 32)]
        return out

    def _find(self, cluster, name: str):
        """(offset, raw entry) of the entry named `name` (long or short, ignoring case)."""
        lfn: list[str] = []
        for off, e in self._slots(cluster):
            if e[0] == 0:
                break
            if e[0] == 0xE5:
                lfn = []
                continue
            if e[11] == 0x0F:
                lfn.insert(0, (e[1:11] + e[14:26] + e[28:32]).decode("utf-16-le").split("\x00")[0])
                continue
            long = "".join(lfn)
            lfn = []
            if e[11] & 0x08:          # the volume label
                continue
            short = (e[0:8].decode().rstrip() + ("." + e[8:11].decode().rstrip() if e[8] != 0x20 else ""))
            if name.casefold() in (long.casefold(), short.casefold()):
                return off, e
        return None

    def _dir_of(self, path: str):
        cluster = self.root
        for part in [p for p in path.split("/") if p][:-1]:
            hit = self._find(cluster, part)
            if hit is None:
                cluster = self.mkdir_in(cluster, part)
            else:
                cluster = (struct.unpack_from("<H", hit[1], 20)[0] << 16) | struct.unpack_from("<H", hit[1], 26)[0]
        return cluster

    def _add(self, cluster, entries: list[bytes]) -> None:
        slots = self._slots(cluster)
        for i in range(len(slots) - len(entries) + 1):
            if all(slots[i + k][1][0] in (0, 0xE5) for k in range(len(entries))):
                for k, raw in enumerate(entries):
                    self._w(slots[i + k][0], raw)
                return
        assert cluster is not None, "fixed root directory full"
        last = self.chain(cluster)[-1]
        new = self.alloc(1)[0]
        self._w(self.offset(new), bytes(self.cb))
        self.set(last, new)
        self._add(cluster, entries)

    def _taken(self, cluster) -> set[bytes]:
        return {e[0:11] for _, e in self._slots(cluster) if e[0] not in (0, 0xE5) and e[11] != 0x0F}

    def _link(self, cluster, name: str, attr: int, first: int, size: int, nt_lower: bool,
              short: bytes | None = None, long: bool | None = None) -> None:
        s, nt, needs_long = _short(name, self._taken(cluster), nt_lower)
        s = short or s
        need_long = needs_long if long is None else long
        self._add(cluster, (_lfn(name, s) if need_long else []) + [_entry(s, attr, first, size, nt)])

    def mkdir_in(self, parent, name: str) -> int:
        c = self.alloc(1)[0]
        dot = _entry(b".          ", 0x10, c, 0)
        dotdot = _entry(b"..         ", 0x10, 0 if parent == self.root else parent, 0)
        self._w(self.offset(c), (dot + dotdot).ljust(self.cb, b"\x00"))
        self._link(parent, name, 0x10, c, 0, False)
        return c

    # ------------------------------------------------------------------------------------------ files
    def write_file(self, path: str, data: bytes, *, first=None, nt_lower: bool = False,
                   short: bytes | None = None, long: bool | None = None) -> int:
        """Create `path` (parents as needed). Returns the first cluster (0 for an empty file)."""
        parent = self._dir_of(path)
        name = [p for p in path.split("/") if p][-1]
        c0 = 0
        if data:
            chain = self.alloc(-(-len(data) // self.cb), first)
            for i, c in enumerate(chain):
                self._w(self.offset(c), data[i * self.cb:(i + 1) * self.cb].ljust(self.cb, b"\x00"))
            c0 = chain[0]
        self._link(parent, name, 0x20, c0, len(data), nt_lower, short, long)
        return c0

    def poke(self, path: str, at: int, data: bytes) -> None:
        """Change file bytes on the medium without touching metadata (a stale-cache or bit-rot stand-in)."""
        off, e = self._find(self._dir_of(path), [p for p in path.split("/") if p][-1])
        c = (struct.unpack_from("<H", e, 20)[0] << 16) | struct.unpack_from("<H", e, 26)[0]
        chain = self.chain(c)
        self._w(self.offset(chain[at // self.cb]) + at % self.cb, data)

    def delete(self, path: str) -> None:
        """Mark the entry (and its long-name slots) deleted and free its chain, as an OS would."""
        parent = self._dir_of(path)
        off, e = self._find(parent, [p for p in path.split("/") if p][-1])
        c = (struct.unpack_from("<H", e, 20)[0] << 16) | struct.unpack_from("<H", e, 26)[0]
        slots = self._slots(parent)
        i = [o for o, _ in slots].index(off)
        self._w(off, b"\xe5")
        while i > 0 and slots[i - 1][1][11] == 0x0F and slots[i - 1][1][0] != 0xE5:
            i -= 1
            self._w(slots[i][0], b"\xe5")
        chain = self.chain(c) if c else []
        for x in chain:
            self.set(x, 0)
        self._free_count(-len(chain))


def image_tree(src: Path, img: Path, *, placement: dict | None = None) -> None:
    """Copy a directory (an ESP in a sandbox) into a formatted image; `placement` maps a path to the
    predicate for its first cluster."""
    w = Writer(img)
    try:
        for dirpath, dirs, files in os.walk(src):
            dirs.sort()
            rel = Path(dirpath).relative_to(src)
            prefix = "" if rel == Path(".") else rel.as_posix() + "/"
            for d in dirs:
                w._dir_of(f"{prefix}{d}/x")
            for name in sorted(files):
                p = prefix + name
                w.write_file(p, (Path(dirpath) / name).read_bytes(), first=(placement or {}).get(p))
    finally:
        w.close()
