#!/usr/bin/python3 -IS
"""Rejected mmap experiment. The installed preload uses sendfile instead.

usage: launch-readahead LISTFOLDER      one *.list file per app, one path per line, read in name order. Missing files are skipped.
The kernel drops this memory again whenever something else needs it. Nothing stays running.
"""
import mmap
import os
import sys
import threading

WORKERS, CHUNK = 4, 1 << 20
# Linux UAPI, asm-generic/mman-common.h. Not exported by every Python.
POPULATE = getattr(mmap, "MADV_POPULATE_READ", 22)
folder = sys.argv[1]
paths = []
for name in sorted(n for n in os.listdir(folder) if n.endswith(".list")):
    with open(os.path.join(folder, name), encoding="utf-8") as lines:
        paths += [os.path.expanduser(p) for p in lines.read().split("\n") if p and not p.startswith("#")]
# Lists overlap heavily. Keep first-use order, and retain the inode check for
# different symlinks to the same file.
queue, lock, seen, total = iter(dict.fromkeys(paths)), threading.Lock(), set(), dict(files=0, bytes=0, missing=0, failed=0)


def warm(fd, size, buffer):
    if size >= 4 * mmap.PAGESIZE and sys.platform == "linux":
        try:
            # Populate via the kernel without copying large binaries to Python.
            # Never touch a mapped byte in userspace, even on concurrent truncation.
            with mmap.mmap(fd, size, access=mmap.ACCESS_READ) as pages:
                pages.madvise(POPULATE)
            return size
        except (OSError, ValueError, OverflowError, AttributeError, MemoryError):
            pass  # Unsupported advice, unmappable file or a racing update.
    at = 0
    while at < size:
        got = os.preadv(fd, [buffer[:size - at]], at)
        if not got:
            break
        at += got
    return at


def work():
    buffer = memoryview(bytearray(CHUNK))
    while True:
        with lock:
            path = next(queue, None)
        if path is None:
            return
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        except OSError:
            with lock:
                total["missing"] += 1
            continue
        try:
            info = os.fstat(fd)
            key = info.st_dev, info.st_ino
            with lock:
                fresh = (info.st_mode & 0o170000) == 0o100000 and key not in seen
                seen.add(key)
            at = warm(fd, info.st_size, buffer) if fresh else 0
            with lock:
                total["files"] += fresh
                total["bytes"] += at
                total["failed"] += fresh and at != info.st_size
        except OSError:
            with lock:
                total["failed"] += 1
        finally:
            os.close(fd)


workers = [threading.Thread(target=work) for _ in range(WORKERS)]
for w in workers:
    w.start()
for w in workers:
    w.join()
print(f"{total['files']} files, {total['bytes'] >> 20} MiB, {total['missing']} listed files not found, {total['failed']} incomplete reads")
