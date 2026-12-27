#!/usr/bin/python3 -IBS
# SPDX-License-Identifier: MIT
"""Install, check or remove only this user's reviewed build launcher."""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import stat
import sys
import tempfile


NAME = "eyelinux-build"
SHA256 = "7f0588841cc709e592e06e600d416001cc5d52a81777bafbb96ba6117db42a6c"
MARK = "user.eyelinux.buildjob"
SOURCE = Path(__file__).resolve().with_name(NAME)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def tag(meta):
    return f"v1:{meta.st_uid}:{meta.st_ino}:{SHA256}".encode()


def reviewed(path, installed=False):
    meta = path.lstat()
    check(stat.S_ISREG(meta.st_mode) and meta.st_uid == os.getuid()
          and meta.st_nlink == 1 and 0 < meta.st_size < 16384
          and not meta.st_mode & 0o7022, f"Preserving unsafe or linked {path.name}")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        check(os.path.samestat(meta, os.fstat(fd)), "File changed during inspection")
        data = stream.read(16384)
        check(hashlib.sha256(data).hexdigest() == SHA256, f"Preserving unrecognized {path.name}")
        if installed:
            check(stat.S_IMODE(meta.st_mode) == 0o700 and MARK in os.listxattr(fd)
                  and os.getxattr(fd, MARK) == tag(meta), "Preserving an unmanaged or changed command")
        check(os.path.samestat(meta, path.lstat()) and meta.st_ctime_ns == os.fstat(fd).st_ctime_ns,
              "File changed during inspection")
        return data


def publish(target):
    data = reviewed(SOURCE)
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".buildjob-") as staged:
        staged.write(data)
        staged.flush()
        fd = staged.fileno()
        os.fchmod(fd, 0o700)
        # The marker distinguishes even a byte-identical, pre-existing script.
        os.setxattr(fd, MARK, tag(os.fstat(fd)), os.XATTR_CREATE)
        os.fsync(fd)
        os.link(staged.name, target)  # Never replace an existing name.
    reviewed(target, True)


def remove(target):
    held = Path(tempfile.mkdtemp(dir=target.parent, prefix=".buildjob-recovery-")) / NAME
    try:
        target.rename(held)
        try:
            reviewed(held, True)
            held.unlink()
        except BaseException:
            try:
                os.link(held, target, follow_symlinks=False)
                held.unlink()
            except OSError as error:
                raise ValueError(f"Preserved changed command at {held}") from error
            raise
    finally:
        if not os.path.lexists(held):
            held.parent.rmdir()


def manage(action):
    check(os.getuid() == os.geteuid() != 0 and os.getgid() == os.getegid(),
          "Use a regular desktop account")
    home = Path.home()
    folder = home / ".local/bin"
    for path in (home, folder.parent, folder):
        meta = path.lstat()
        check(path.resolve() == path and stat.S_ISDIR(meta.st_mode)
              and meta.st_uid == os.getuid() and not meta.st_mode & 0o022,
              f"Expected an owner-controlled directory at {path}")
    target = folder / NAME
    fd = os.open(folder, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not os.path.lexists(target):
            if action in ("undo", "status"):
                return f"Absent {target}"
            check(action == "install", "The command is absent")
            publish(target)
            return f"Installed and verified {target}"
        reviewed(target, True)
        if action == "undo":
            remove(target)
            return f"Removed {target}"
        return f"Verified {target}"
    finally:
        os.close(fd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "install", "verify", "undo"))
    try:
        print(manage(parser.parse_args().action))
    except (ValueError, OSError) as error:
        sys.exit(f"buildjob: {error}")
