# SPDX-License-Identifier: MIT
"""Hash a pinned file once per login, then recognise the same unchanged file.

The launchers copy the marked block, so each installed command stays a single file.
A caller still opens the file and checks owner, type and mode on every launch.
This answers one question about that open file. Do its bytes have this SHA-256?
"""
# BEGIN verified-once
import hashlib
import os
import stat
import time

SETTLED = 2_000_000_000
SMALL = 1 << 20


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mode, info.st_uid, info.st_nlink,
            info.st_mtime_ns, info.st_ctime_ns)


def _records(runtime, create=False):
    # /run/user/UID is private memory that logind removes at logout. A record
    # therefore cannot outlive the login that did the full check.
    base = os.open(runtime, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        if create:
            try:
                os.mkdir("eyelinux-verified", 0o700, dir_fd=base)
            except FileExistsError:
                pass
        folder = os.open("eyelinux-verified", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                         dir_fd=base)
        infos = os.fstat(base), os.fstat(folder)
    finally:
        os.close(base)
    if any(i.st_uid != os.getuid() or stat.S_IMODE(i.st_mode) != 0o700 for i in infos):
        os.close(folder)
        raise PermissionError("Unexpected record folder")
    return folder


def _matches(folder, name, expected):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=folder)
    try:
        info = os.fstat(fd)
        return (stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size == len(expected)
                and os.read(fd, len(expected) + 1) == expected)
    finally:
        os.close(fd)


def _save(folder, name, data):
    temporary = "." + os.urandom(12).hex()
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600,
                 dir_fd=folder)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.rename(temporary, name, src_dir_fd=folder, dst_dir_fd=folder)
    except BaseException:
        os.unlink(temporary, dir_fd=folder)
        raise


def verified(fd, path, pin, runtime=None):
    """True only if the open regular file has SHA-256 `pin`. Raises if it changes meanwhile."""
    before = os.fstat(fd)
    if not stat.S_ISREG(before.st_mode):
        return False
    runtime = runtime or f"/run/user/{os.getuid()}"
    name = hashlib.sha256(os.fsencode(path) + b"\0" + pin.encode("ascii")).hexdigest()
    boot = None

    def record(info):
        return "\n".join(["eyelinux-verified/1", boot, pin, *map(str, _identity(info)), ""]).encode()

    if before.st_size >= SMALL:      # hashing less is quicker than looking it up
        # A record is only ever compared with the exact bytes this launch would
        # write. Its contents are never parsed, so a damaged one cannot mislead.
        try:
            with open("/proc/sys/kernel/random/boot_id", "rb") as stream:
                boot = stream.read(64).strip().decode("ascii")
            folder = _records(runtime)
            try:
                if _matches(folder, name, record(before)):
                    return True
            finally:
                os.close(folder)
        except (OSError, ValueError):
            pass
    # Keep nothing for a file that changed moments ago, or whose change time is
    # in the future. A second change could then repeat the same timestamp.
    keep = boot and time.time_ns() - before.st_ctime_ns > SETTLED
    if keep:
        try:
            # Write-protects pages of any shared mapping, so that a later
            # write through one has to move the change time as well.
            os.fsync(fd)
        except OSError:
            keep = False
        before = os.fstat(fd)
    with os.fdopen(os.dup(fd), "rb") as stream:
        stream.seek(0)
        found = hashlib.file_digest(stream, "sha256").hexdigest()
    if _identity(os.fstat(fd)) != _identity(before):
        raise RuntimeError("File changed while it was being checked")
    if found != pin:
        return False
    if keep:
        try:
            folder = _records(runtime, create=True)
            try:
                _save(folder, name, record(before))
            finally:
                os.close(folder)
        except OSError:
            pass
    return True
# END verified-once
