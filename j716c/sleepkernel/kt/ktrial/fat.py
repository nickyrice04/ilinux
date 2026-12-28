"""Read-only FAT12/16/32 reader: what Aura's Stage 1 will find on the ESP, read from the raw partition.

Aura opens the ESP itself (aurora-silicon/fatfs, a fork of rust-fatfs) and matches names by long or short
name ignoring case; Stage 1 rewrites the first 4 KiB block of the marker's first cluster, so that cluster
must start on a 4 KiB boundary (research/aura-trial-semantics.md section 2.2). After `arm`, the live engine
reads /dev/nvme0n1p3 with this module (after sync and BLKFLSBUF) and checks the marker, the trial Stage 2
and the payload byte for byte, independently of the vfat driver's view.

No writes. Every structure is bounds-checked; cluster chains are cycle-checked.

This reader is stricter than Aura's: it refuses a file whose chain reaches a cluster the FAT marks free,
while Aura's Stage 1 (like Linux vfat) still reads a small marker's bytes from its first cluster and acts on
them (the coordinator replayed 884 rehearsal states through Aura b19/b20's reader: 25 armed markers in free
clusters were spent and their trial loaded). A refusal here therefore means "inconsistent, possibly armed",
never "not armed". hazards() is the fail-closed check ktrial runs before it changes the ESP.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Callable

from .common import Refused, need

ATTR_DIR, ATTR_VOLUME, ATTR_LFN = 0x10, 0x08, 0x0F
DIR_MAX_BYTES = 65536 * 32    # FAT allows at most 65,536 entries in one directory
MAX_DEPTH = 32                # deeper directory nesting is treated as a malformed volume


@dataclass(frozen=True)
class Slot:
    """Where a directory entry lives: its directory's first cluster (None: the FAT12/16 fixed root) and the
    index of its 32-byte short entry in that directory. Two entries are the same entry only if their slots
    are equal; identical-looking entries in different slots are different entries."""
    dir: int | None
    index: int


@dataclass(frozen=True)
class Entry:
    long: str | None
    short: str            # "NAME.EXT" as stored (with the NT lower-case flags applied)
    attr: int
    cluster: int
    size: int

    @property
    def is_dir(self) -> bool:
        return bool(self.attr & ATTR_DIR)

    def matches(self, name: str) -> bool:
        n = name.casefold()
        return (self.long is not None and self.long.casefold() == n) or self.short.casefold() == n


def _lfn_checksum(short11: bytes) -> int:
    s = 0
    for b in short11:
        s = (((s & 1) << 7) + (s >> 1) + b) & 0xFF
    return s


class Fat:
    def __init__(self, read: Callable[[int, int], bytes], size: int, close: Callable[[], None] | None = None):
        self._read, self.size, self._close = read, size, close
        bs = self.read(0, 512)
        need(bs[510:512] == b"\x55\xaa", "no FAT boot sector signature")
        self.bps = struct.unpack_from("<H", bs, 11)[0]
        self.spc = bs[13]
        need(self.bps in (512, 1024, 2048, 4096) and self.spc and self.spc & (self.spc - 1) == 0, "bad BPB")
        self.reserved, self.nfats = struct.unpack_from("<H", bs, 14)[0], bs[16]
        root_entries, total16, fatsz16 = (struct.unpack_from("<H", bs, o)[0] for o in (17, 19, 22))
        total32, fatsz32, root_cluster = (struct.unpack_from("<I", bs, o)[0] for o in (32, 36, 44))
        self.fatsz = fatsz16 or fatsz32
        total = total16 or total32
        need(self.reserved and self.nfats and self.fatsz and total * self.bps <= size, "bad BPB geometry")
        self.root_sectors = (root_entries * 32 + self.bps - 1) // self.bps
        self.first_root = self.reserved + self.nfats * self.fatsz
        self.first_data = self.first_root + self.root_sectors
        self.clusters = (total - self.first_data) // self.spc
        self.kind = 12 if self.clusters < 4085 else 16 if self.clusters < 65525 else 32
        self.root_cluster = root_cluster if self.kind == 32 else None
        self.cluster_bytes = self.bps * self.spc

    def close(self) -> None:
        if self._close is not None:
            self._close()
            self._close = None

    def read(self, offset: int, length: int) -> bytes:
        need(0 <= offset and offset + length <= self.size, "read outside the partition")
        data = self._read(offset, length)
        need(len(data) == length, "short read")
        return data

    def cluster_offset(self, cluster: int) -> int:
        need(2 <= cluster < self.clusters + 2, f"cluster {cluster} outside the data area")
        return (self.first_data + (cluster - 2) * self.spc) * self.bps

    def next_cluster(self, cluster: int) -> int | None:
        fat = self.reserved * self.bps
        if self.kind == 32:
            v = struct.unpack("<I", self.read(fat + cluster * 4, 4))[0] & 0x0FFFFFFF
            end = v >= 0x0FFFFFF8
        elif self.kind == 16:
            v = struct.unpack("<H", self.read(fat + cluster * 2, 2))[0]
            end = v >= 0xFFF8
        else:
            raw = struct.unpack("<H", self.read(fat + cluster * 3 // 2, 2))[0]
            v = raw >> 4 if cluster & 1 else raw & 0xFFF
            end = v >= 0xFF8
        if end:
            return None
        need(2 <= v < self.clusters + 2, f"bad FAT entry {v:#x} after cluster {cluster}")
        return v

    def chain(self, first: int) -> list[int]:
        need(2 <= first < self.clusters + 2, f"cluster {first} outside the data area")
        out, seen, c = [], set(), first
        while c is not None:
            need(c not in seen and len(out) <= self.clusters, "cluster chain loops")
            seen.add(c)
            out.append(c)
            c = self.next_cluster(c)
        return out

    def _dir_bytes(self, cluster: int | None) -> bytes:
        if cluster is None:       # FAT12/16 fixed root
            return self.read(self.first_root * self.bps, self.root_sectors * self.bps)
        chain = self.chain(cluster)
        need(len(chain) * self.cluster_bytes <= DIR_MAX_BYTES, f"directory at cluster {cluster} is larger than FAT allows")
        return b"".join(self.read(self.cluster_offset(c), self.cluster_bytes) for c in chain)

    def entries(self, cluster: int | None) -> list[Entry]:
        """Directory entries. A long name counts only as a complete run (first slot flagged 0x40, sequence
        numbers descending to 1, every slot carrying the checksum of the short entry that follows), as in
        rust-fatfs; otherwise only the short name is used."""
        return [e for _, e in self.slots(cluster)]

    def slots(self, cluster: int | None) -> list[tuple[Slot, Entry]]:
        """entries() with where each one lives (`.` and `..` left out)."""
        data, out, lfn, check, nxt = self._dir_bytes(cluster), [], {}, None, 0
        for i in range(0, len(data) - 31, 32):
            e = data[i:i + 32]
            if e[0] == 0x00:
                break
            if e[0] == 0xE5:
                lfn, check = {}, None
                continue
            attr = e[11]
            if attr == ATTR_LFN:
                seq = e[0] & 0x1F
                if e[0] & 0x40:
                    lfn, check, nxt = {}, e[13], seq
                if check is None or e[13] != check or seq == 0 or seq != nxt:
                    lfn, check = {}, None          # a broken run: ignore it
                    continue
                chars = e[1:11] + e[14:26] + e[28:32]
                lfn[seq], nxt = chars.decode("utf-16-le", "replace"), seq - 1
                continue
            if attr & ATTR_VOLUME:
                lfn, check = {}, None
                continue
            base, ext = e[0:8].decode("ascii", "replace").rstrip(), e[8:11].decode("ascii", "replace").rstrip()
            if e[0] == 0x05:
                base = "\xe5" + base[1:]
            if e[12] & 0x08:
                base = base.lower()
            if e[12] & 0x10:
                ext = ext.lower()
            long = None
            if lfn and nxt == 0 and check == _lfn_checksum(e[0:11]):
                long = "".join(lfn[k] for k in sorted(lfn)).split("\x00", 1)[0]
            cl = (struct.unpack_from("<H", e, 20)[0] << 16) | struct.unpack_from("<H", e, 26)[0]
            out.append((Slot(cluster, i // 32),
                        Entry(long, f"{base}.{ext}" if ext else base, attr, cl, struct.unpack_from("<I", e, 28)[0])))
            lfn, check = {}, None
        return [(s, x) for s, x in out if x.short not in (".", "..")]

    def lookup(self, path: str) -> Entry:
        """Resolve like Aura: component by component, ignoring case; two matches are ambiguous."""
        cluster: int | None = self.root_cluster
        parts = path.split("/")
        for i, part in enumerate(parts):
            found = [e for e in self.entries(cluster) if e.matches(part)]
            need(found, f"{path}: {part} not found on the ESP")
            need(len(found) == 1, f"{path}: {part} is ambiguous on the ESP")
            e = found[0]
            if i < len(parts) - 1:
                need(e.is_dir, f"{path}: {part} is not a directory")
                cluster = e.cluster
            else:
                return e
        raise Refused("empty path")

    def read_file(self, e: Entry) -> bytes:
        need(not e.is_dir, "a directory")
        if e.size == 0:
            return b""
        chain = self.chain(e.cluster)
        need(len(chain) * self.cluster_bytes >= e.size, "cluster chain shorter than the file")
        data = b"".join(self.read(self.cluster_offset(c), self.cluster_bytes) for c in chain)
        return data[:e.size]


def free_hazards(fat: Fat, path: str) -> list[str]:
    """Why letting vfat free `path`'s clusters (unlink, rename over it, rmdir) could damage the ESP; empty only
    when it is shown to be safe. `path` must exist on the raw volume. See hazards()."""
    return hazards(fat, [path], must_exist=True)


def hazards(fat: Fat, paths: list[str], *, must_exist: bool = False) -> list[str]:
    """Fail-closed check of the raw volume before ktrial changes it: every reason not to proceed, empty when
    none was found. For each of `paths` that is present (all of them when `must_exist`): exactly one entry
    matches each component (as Aura and lookup() resolve names), its chain is intact (no free, bad or
    out-of-range entry, no loop), long enough for its size, and no cluster of it belongs to anything else:
    another file, a directory, the root directory or an identical-looking duplicate entry (entries are told
    apart by slot, never by equality). Anywhere on the volume, a broken or truncated chain, a cluster shared by
    two owners, or a malformed directory graph (a directory reached twice, a loop back to an ancestor or the
    root, a directory without a cluster or deeper than MAX_DEPTH) is also a reason, because the volume is then
    inconsistent. Unreadable data (I/O error, short read) and data that changes between two reads are reasons.

    Linux vfat frees a chain without such checks: on a cluster the FAT marks free it reports "deleting FAT
    entry beyond EOF" and errors=remount-ro makes the ESP read-only; on a cluster another file owns, it
    silently cuts that file's chain. Aura's Stage 1 reads a marker's bytes from its first cluster even when the
    FAT marks that cluster free, so such a marker must never be taken as disarmed (research/vfat-rehearsal.md)."""
    reads: list[tuple[int, int, bytes]] = []
    real = fat._read

    def recording(offset: int, length: int) -> bytes:
        data = bytes(real(offset, length))
        reads.append((offset, length, data))
        return data

    fat._read = recording
    try:
        problems = _hazards(fat, paths, must_exist)
    except (Refused, OSError, ValueError, IndexError, struct.error, RecursionError, MemoryError) as e:
        problems = [f"the raw ESP could not be read reliably ({type(e).__name__}: {e})"]
    finally:
        fat._read = real
    try:
        changed = next((off for off, n, data in reads if bytes(real(off, n)) != data), None)
    except OSError as e:
        problems.append(f"the raw ESP could not be read a second time ({e})")
    else:
        if changed is not None:
            problems.append(f"the raw ESP changed while it was checked (at byte {changed}); check it again "
                            "when nothing else writes to it")
    return list(dict.fromkeys(problems))


def _hazards(fat: Fat, paths: list[str], must_exist: bool) -> list[str]:
    problems: list[str] = []
    wanted: dict[Slot, str] = {}
    for path in paths:
        parts = path.strip("/").split("/")
        need(all(parts), f"bad path {path!r}")
        home: int | None = fat.root_cluster
        for i, part in enumerate(parts):
            here = "/".join(parts[:i + 1])
            found = [(s, e) for s, e in fat.slots(home) if e.matches(part)]
            if len(found) > 1:
                problems.append(f"{here}: {len(found)} entries match on the raw ESP (ambiguous)")
                break
            if not found:
                if must_exist:
                    problems.append(f"{here}: not found on the raw ESP")
                break
            s, e = found[0]
            if i == len(parts) - 1:
                wanted[s] = here
            elif not e.is_dir or e.cluster == 0:
                problems.append(f"{here}: not a directory with a cluster on the raw ESP")
                break
            else:
                home = e.cluster
    owners: dict[int, list[tuple[str, Slot | None]]] = {}
    if fat.root_cluster is not None:
        try:
            for c in fat.chain(fat.root_cluster):
                owners.setdefault(c, []).append(("the root directory", None))
        except Refused as err:
            return problems + [f"the root directory's cluster chain is broken ({err})"]
    seen_dirs = {fat.root_cluster}
    stack: list[tuple[int | None, str, int]] = [(fat.root_cluster, "", 0)]
    while stack:
        cluster, prefix, depth = stack.pop()
        try:
            listing = fat.slots(cluster)
        except Refused as err:
            problems.append(f"directory /{prefix} cannot be read ({err})")
            continue
        for s, e in listing:
            name = wanted.get(s) or prefix + (e.long or e.short)
            if e.cluster == 0:
                if e.is_dir:
                    problems.append(f"{name}: a directory without a cluster")
                elif e.size:
                    problems.append(f"{name}: {e.size} bytes but no cluster")
                continue
            try:
                chain = fat.chain(e.cluster)
            except Refused as err:
                problems.append(f"{name}: its cluster chain is broken ({err})")
                continue
            if not e.is_dir and len(chain) * fat.cluster_bytes < e.size:
                problems.append(f"{name}: its cluster chain is shorter than its {e.size} bytes")
            for c in chain:
                owners.setdefault(c, []).append((name, s))
            if e.is_dir:
                if e.cluster in seen_dirs:
                    problems.append(f"{name}: a directory reached twice (the directory graph is not a tree)")
                elif depth + 1 > MAX_DEPTH:
                    problems.append(f"{name}: directories nest deeper than {MAX_DEPTH}")
                else:
                    seen_dirs.add(e.cluster)
                    stack.append((e.cluster, name + "/", depth + 1))
    for c, who in sorted(owners.items()):
        if len(who) < 2:
            continue
        first = next(((n, s) for n, s in who if s in wanted), None)
        if first is not None:
            others = ", ".join(n for n, s in who if (n, s) != first)
            problems.append(f"cluster {c} of {first[0]} is also used by {others}")
        else:
            problems.append(f"cluster {c} is used by both {' and '.join(n for n, _ in who)}")
    return problems


def open_device(path: str) -> Fat:
    """Open a partition or image read-only (no O_CREAT, no writes)."""
    import os
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    size = os.lseek(fd, 0, os.SEEK_END)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)   # read the medium, not stale cache
    except OSError:
        pass
    try:
        return Fat(lambda off, n: os.pread(fd, n, off), size, close=lambda: os.close(fd))
    except BaseException:
        os.close(fd)
        raise
