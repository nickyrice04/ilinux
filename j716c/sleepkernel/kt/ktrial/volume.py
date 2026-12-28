"""Durable file operations on one mounted volume (the btrfs root or the FAT EFI partition), with named
fault-injection points so tests can cut power between any two steps.

Write protocol (each operation ends with a durability barrier, so a crash can only expose the in-flight
operation's intermediate states):
  write_atomic: O_EXCL temp name -> write -> fsync(directory) -> fsync(file) -> open the old target ->
                rename over it -> fsync(directory) -> fsync(file) -> close the old target -> fsync(file)
                -> read back and compare.
  create_new:   O_EXCL final name inside a directory that nothing references yet -> write -> fsync.
  remove/rmdir: open -> unlink or rmdir -> fsync(directory) -> close -> fsync(directory).
  mkdir/rename: the change -> fsync(directory).

The orders are chosen for Linux vfat (the ESP), which within one fsync writes a file's directory entry before
its FAT entries, writes a renamed file's entry only with the file's inode, and frees the clusters of an
unlinked or replaced file (or removed folder) only at its last close (research/vfat-rehearsal.md, scenarios
J, K, L; the folder case follows from the same eviction code and was not rehearsed). Holding the
old file open keeps its clusters allocated until the new entry is durable, and the early directory fsync makes
the temporary's clusters allocated on disk before any entry points at them, so no cut leaves two entries
sharing clusters or an entry pointing at a free cluster. On btrfs the extra fsyncs and the open descriptor
only cost time.
"""
from __future__ import annotations

import errno
import hashlib
import os
import stat
from pathlib import Path

from .common import PowerCut, Refused, need

CHUNK = 1 << 20


class Faults:
    """A deterministic fault plan. Every named point increments a counter. `plan` maps a counter value
    (1-based) or a (point name, occurrence) pair to an action:
      crash            stop here (PowerCut): everything done so far is on disk, nothing after it
      torn             (data points) write only half of the bytes, then crash
      crash-unrenamed  (after a rename) undo the rename, then crash: the rename never reached the disk
      crash-both       (after a rename) leave the source name too, then crash: a FAT cross-link
      enospc / eio     raise that OSError here
      flip             (readback) the next read returns one changed byte
    """

    def __init__(self, plan: dict | None = None, record: bool = True):
        self.plan = dict(plan or {})
        self.count = 0
        self.seen: dict[str, int] = {}
        self.log: list[tuple[int, str, str]] = []
        self.record = record
        self.flip_next = False

    def peek(self, name: str) -> str | None:
        """The action planned for the very next point if it is `name` (tests only; None live)."""
        return self.plan.get(self.count + 1) or self.plan.get((name, self.seen.get(name, 0) + 1))

    def point(self, name: str, where: str = "") -> str | None:
        self.count += 1
        self.seen[name] = self.seen.get(name, 0) + 1
        if self.record:
            self.log.append((self.count, name, where))
        action = self.plan.get(self.count) or self.plan.get((name, self.seen[name]))
        if action == "crash":
            raise PowerCut(f"power cut at #{self.count} {name} {where}")
        if action == "enospc":
            raise OSError(errno.ENOSPC, f"injected ENOSPC at {name}", where)
        if action == "eio":
            raise OSError(errno.EIO, f"injected EIO at {name}", where)
        if action == "flip":
            self.flip_next = True
            return None
        return action


NO_FAULTS = Faults(record=False)


class Volume:
    """One volume below `base`. Relative paths only; no component may be a symlink."""

    def __init__(self, base: Path, label: str, faults: Faults | None = None, *, casefold: bool = False,
                 owner: tuple[int, int] | None = None, file_mode: int | None = None,
                 dir_mode: int | None = None, global_sync: bool = True):
        self.base = Path(base)
        self.label = label
        self.faults = faults or NO_FAULTS
        self.casefold = casefold      # FAT: names compare case-insensitively
        self.owner = owner            # chown new files and directories (root volume, live: (0, 0))
        self.file_mode = file_mode
        self.dir_mode = dir_mode
        self.global_sync = global_sync  # live: sync_all() is the host's sync(); a sandbox's is a fault point only

    # ------------------------------------------------------------------------------------ paths
    def path(self, rel: str) -> Path:
        need(isinstance(rel, str) and rel and not rel.startswith("/") and "\\" not in rel and "\0" not in rel,
             f"bad relative path {rel!r}")
        parts = rel.split("/")
        need(all(p and p not in (".", "..") for p in parts), f"bad relative path {rel!r}")
        need(all(32 <= ord(c) < 127 for c in rel), f"non-ASCII path {rel!r}")
        current = self.base
        for part in parts[:-1]:
            current = current / part
            try:
                mode = os.lstat(current).st_mode
            except FileNotFoundError:
                return self.base / rel
            need(stat.S_ISDIR(mode), f"{self.label}: {current} is not a plain directory")
        return self.base / rel

    def _lstat(self, rel: str) -> os.stat_result | None:
        try:
            return os.lstat(self.path(rel))
        except FileNotFoundError:
            return None

    def exists(self, rel: str) -> bool:
        return self._lstat(rel) is not None

    def kind(self, rel: str) -> str | None:
        st = self._lstat(rel)
        if st is None:
            return None
        if stat.S_ISREG(st.st_mode):
            return "file"
        if stat.S_ISDIR(st.st_mode):
            return "dir"
        return "other"

    def listdir(self, rel: str = "") -> list[str]:
        target = self.path(rel) if rel else self.base
        try:
            return sorted(os.listdir(target))
        except FileNotFoundError:
            return []

    def collisions(self, rel: str) -> list[str]:
        """Existing names in rel's directory that equal rel's name ignoring case but are spelled
        differently. On FAT these are the same file."""
        parent, _, name = rel.rpartition("/")
        return [n for n in self.listdir(parent) if n != name and n.casefold() == name.casefold()]

    def free_bytes(self) -> int:
        st = os.statvfs(self.base)
        return st.f_bavail * st.f_frsize

    # ------------------------------------------------------------------------------------ reads
    def read(self, rel: str, limit: int = 64 << 20) -> bytes | None:
        try:
            fd = os.open(self.path(rel), os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except FileNotFoundError:
            return None
        try:
            need(stat.S_ISREG(os.fstat(fd).st_mode), f"{self.label}: {rel} is not a regular file")
            chunks, total = [], 0
            while True:
                block = os.read(fd, CHUNK)
                if not block:
                    break
                total += len(block)
                need(total <= limit, f"{self.label}: {rel} larger than expected")
                chunks.append(block)
        finally:
            os.close(fd)
        data = b"".join(chunks)
        if self.faults.flip_next and data:
            self.faults.flip_next = False
            data = bytes([data[0] ^ 1]) + data[1:]
        return data

    def digest(self, rel: str) -> tuple[str, int] | None:
        try:
            fd = os.open(self.path(rel), os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except FileNotFoundError:
            return None
        try:
            need(stat.S_ISREG(os.fstat(fd).st_mode), f"{self.label}: {rel} is not a regular file")
            h, size = hashlib.sha256(), 0
            first = True
            while True:
                block = os.read(fd, CHUNK)
                if not block:
                    break
                if first and self.faults.flip_next:
                    self.faults.flip_next = False
                    block = bytes([block[0] ^ 1]) + block[1:]
                first = False
                h.update(block)
                size += len(block)
            return h.hexdigest(), size
        finally:
            os.close(fd)

    def digest_uncached(self, rel: str) -> tuple[str, int] | None:
        """Digest after dropping the file's clean pages from the page cache, so the bytes come from the
        device (after a sync). Metadata may still be cached; the live CLI also flushes the ESP's buffers."""
        try:
            fd = os.open(self.path(rel), os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except FileNotFoundError:
            return None
        try:
            os.fsync(fd)
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(fd)
        return self.digest(rel)

    # ------------------------------------------------------------------------------- barriers
    def fsync_dir(self, rel: str = "") -> None:
        fd = os.open(self.path(rel) if rel else self.base, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def _fsync_file(self, rel: str) -> None:
        fd = os.open(self.path(rel), os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def sync_all(self) -> None:
        """Global barrier before arming: every filesystem's dirty data and metadata reach the disk. A sandbox
        volume (global_sync=False) keeps the fault point but skips sync(), which would write back the whole
        host (and commit its btrfs) from every test or matrix case, even with the sandbox on tmpfs."""
        self.faults.point("sync", self.label)
        if self.global_sync:
            os.sync()

    def _parent(self, rel: str) -> str:
        return rel.rpartition("/")[0]

    def _own(self, path: Path, is_dir: bool) -> None:
        mode = self.dir_mode if is_dir else self.file_mode
        if self.owner is not None:
            os.chown(path, *self.owner, follow_symlinks=False)
        if mode is not None:
            os.chmod(path, mode, follow_symlinks=False)

    # --------------------------------------------------------------------------------- writes
    def _write_fd(self, fd: int, data: bytes | None, source: Path | None, expect: tuple[str, int] | None,
                  where: str) -> tuple[str, int]:
        """Write bytes (or a streamed source file, hashed on the way) to fd. Returns (sha256, size)."""
        h, size = hashlib.sha256(), 0
        if data is not None:
            action = self.faults.point("data", where)
            payload = data[: len(data) // 2] if action == "torn" else data
            view = memoryview(payload)
            while view:
                written = os.write(fd, view)
                view = view[written:]
            if action == "torn":
                os.fsync(fd)
                raise PowerCut(f"torn write at {where}")
            h.update(data)
            size = len(data)
        else:
            src = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                need(stat.S_ISREG(os.fstat(src).st_mode), f"source {source} is not a regular file")
                action = self.faults.point("data", where)
                while True:
                    block = os.read(src, CHUNK)
                    if not block:
                        break
                    if action == "torn" and size + len(block) >= (expect[1] if expect else 1) // 2:
                        os.write(fd, block[: max(1, len(block) // 2)])
                        os.fsync(fd)
                        raise PowerCut(f"torn copy at {where}")
                    h.update(block)
                    size += len(block)
                    view = memoryview(block)
                    while view:
                        written = os.write(fd, view)
                        view = view[written:]
            finally:
                os.close(src)
        digest = h.hexdigest()
        if expect is not None:
            need((digest, size) == expect, f"{self.label}: {where} source changed while copying")
        return digest, size

    def write_atomic(self, rel: str, data: bytes | None = None, *, source: Path | None = None,
                     expect: tuple[str, int] | None = None, tmp_suffix: str = ".ktrial-tmp") -> tuple[str, int]:
        """Replace or create rel through a synced temporary name; read it back. Returns (sha256, size)."""
        need((data is None) != (source is None), "write_atomic needs data or source")
        target = self.path(rel)
        tmp_rel = rel + tmp_suffix
        tmp = self.path(tmp_rel)
        parent = self._parent(rel)
        self.faults.point("begin", rel)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            self.faults.point("created", tmp_rel)
            digest = self._write_fd(fd, data, source, expect, rel)
            self.faults.point("written", tmp_rel)
            self.fsync_dir(parent)      # vfat: the new clusters' FAT entries before the entry that points at them
            os.fsync(fd)
        finally:
            os.close(fd)
        self._own(tmp, False)
        self.faults.point("synced", tmp_rel)
        previous = None
        if self.faults.peek("renamed") == "crash-unrenamed" and os.path.lexists(target):
            with open(target, "rb") as f:   # fault model only: what the disk still holds
                previous = f.read()
        old = self._hold(target)        # vfat frees the replaced file's clusters only at its last close
        try:
            os.rename(tmp, target)
            action = self.faults.point("renamed", rel)
            if action == "crash-unrenamed":
                os.rename(target, tmp)
                if previous is not None:
                    with open(target, "wb") as f:
                        f.write(previous)
                raise PowerCut(f"rename of {rel} not durable")
            if action == "crash-both":
                os.link(target, tmp) if not self.casefold else _copy(target, tmp)
                raise PowerCut(f"both names of {rel} present")
            # vfat writes a renamed file's entry (start cluster, size) with its inode, the removed temporary
            # slots with the directory: the directory first, so no cut leaves both names on one cluster.
            self.fsync_dir(parent)
            self._fsync_file(rel)
        finally:
            if old is not None:
                os.close(old)
        self._fsync_file(rel)           # the replaced file's clusters are free on disk too
        self.faults.point("dirsynced", rel)
        back = self.digest(rel)
        need(back == digest, f"{self.label}: {rel} did not read back as written")
        self.faults.point("verified", rel)
        return digest

    def create_new(self, rel: str, data: bytes | None = None, *, source: Path | None = None,
                   expect: tuple[str, int] | None = None) -> tuple[str, int]:
        """Create rel under its final name (O_EXCL). Only for directories nothing references yet."""
        need((data is None) != (source is None), "create_new needs data or source")
        self.faults.point("begin", rel)
        path = self.path(rel)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            digest = self._write_fd(fd, data, source, expect, rel)
            self.faults.point("written", rel)
            os.fsync(fd)
        finally:
            os.close(fd)
        self._own(path, False)
        self.faults.point("synced", rel)
        return digest

    def mkdir(self, rel: str, sync: bool = True) -> None:
        self.faults.point("begin", rel)
        path = self.path(rel)
        os.mkdir(path, 0o700)
        self._own(path, True)
        self.faults.point("made", rel)
        if sync:
            self.fsync_dir(self._parent(rel))
            self.faults.point("dirsynced", rel)

    def _hold(self, path: Path) -> int | None:
        """A read-only descriptor on an existing regular file (None if there is none)."""
        try:
            if not stat.S_ISREG(os.lstat(path).st_mode):
                return None
            return os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
        except FileNotFoundError:
            return None

    def remove(self, rel: str) -> None:
        self.faults.point("begin", rel)
        need(self.kind(rel) == "file", f"{self.label}: {rel} is not a regular file")
        parent = self._parent(rel)
        old = self._hold(self.path(rel))   # vfat frees the clusters at the last close: after the entry is gone
        try:
            os.unlink(self.path(rel))
            self.faults.point("unlinked", rel)
            self.fsync_dir(parent)
        finally:
            if old is not None:
                os.close(old)
        self.fsync_dir(parent)
        self.faults.point("dirsynced", rel)

    def rmdir(self, rel: str) -> None:
        """As remove(): the folder stays open across rmdir, so vfat frees its cluster only at the close,
        after the parent's entry is gone on disk."""
        self.faults.point("begin", rel)
        parent = self._parent(rel)
        held = os.open(self.path(rel), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
        try:
            os.rmdir(self.path(rel))
            self.faults.point("removed", rel)
            self.fsync_dir(parent)
        finally:
            os.close(held)
        self.fsync_dir(parent)
        self.faults.point("dirsynced", rel)

    def rename(self, old: str, new: str) -> None:
        """Rename without replacing: the new name must not exist (checked, then RENAME_NOREPLACE-like)."""
        self.faults.point("begin", f"{old} -> {new}")
        need(not self.exists(new), f"{self.label}: {new} already exists")
        os.rename(self.path(old), self.path(new))
        self.faults.point("renamed", new)
        self.fsync_dir(self._parent(old))
        if self._parent(new) != self._parent(old):
            self.fsync_dir(self._parent(new))
        self.faults.point("dirsynced", new)

    def rmtree(self, rel: str, keep: str | None = None) -> int:
        """Delete a directory tree bottom-up (no symlinks expected). Returns files removed."""
        need(self.kind(rel) == "dir", f"{self.label}: {rel} is not a directory")
        removed = 0
        for dirpath, dirnames, filenames in os.walk(self.path(rel), topdown=False):
            for name in filenames:
                full = Path(dirpath) / name
                need(stat.S_ISREG(os.lstat(full).st_mode), f"{self.label}: unexpected entry {full}")
                os.unlink(full)
                removed += 1
            for name in dirnames:
                full = Path(dirpath) / name
                need(stat.S_ISDIR(os.lstat(full).st_mode), f"{self.label}: unexpected entry {full}")
                os.rmdir(full)
            self.faults.point("emptied", os.path.relpath(dirpath, self.base))
        os.rmdir(self.path(rel))
        self.fsync_dir(self._parent(rel))
        self.faults.point("dirsynced", rel)
        return removed

    def tree(self, rel: str) -> dict[str, tuple[str, int, int]]:
        """{relative file path: (sha256, size, mode)} for a directory; refuses links and special files.
        Directories are listed with ('dir', 0, mode)."""
        out: dict[str, tuple[str, int, int]] = {}
        root = self.path(rel)
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort()
            for name in sorted(dirnames):
                full = Path(dirpath) / name
                st = os.lstat(full)
                need(stat.S_ISDIR(st.st_mode), f"{self.label}: link or special entry {full}")
                out[str(full.relative_to(root)) + "/"] = ("dir", 0, stat.S_IMODE(st.st_mode))
            for name in sorted(filenames):
                full = Path(dirpath) / name
                st = os.lstat(full)
                need(stat.S_ISREG(st.st_mode), f"{self.label}: link or special entry {full}")
                rel_name = str(full.relative_to(root))
                digest = self.digest(rel + "/" + rel_name)
                out[rel_name] = (digest[0], digest[1], stat.S_IMODE(st.st_mode))
        return out


def _copy(src: Path, dst: Path) -> None:
    with open(src, "rb") as a, open(dst, "wb") as b:
        b.write(a.read())


def snapshot(base: Path) -> dict[str, str]:
    """Content and structure of a whole sandbox tree, for before/after comparisons in tests."""
    out: dict[str, str] = {}
    base = Path(base)
    for dirpath, dirnames, filenames in os.walk(base):
        for name in dirnames:
            full = Path(dirpath) / name
            out[str(full.relative_to(base)) + "/"] = "dir" if not os.path.islink(full) else "link"
        for name in filenames:
            full = Path(dirpath) / name
            if os.path.islink(full):
                out[str(full.relative_to(base))] = "link:" + os.readlink(full)
                continue
            h = hashlib.sha256()
            with open(full, "rb") as f:
                for block in iter(lambda: f.read(CHUNK), b""):
                    h.update(block)
            out[str(full.relative_to(base))] = h.hexdigest()
    return out


def refuse_unknown(rel: str) -> Refused:
    return Refused(f"unexpected content at {rel}; leaving it alone")
