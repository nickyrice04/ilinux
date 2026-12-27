#!/usr/bin/env python3
"""Switch the local sampler and preload files between the two tested revisions.

No shell restart, service change or elevated privileges. Refuse edited files.
"""
import argparse
import os
from pathlib import Path
import stat
import tempfile

ROLLOUT = Path(__file__).resolve().parents[1] / "rollout"
STATS = ROLLOUT / "stats"
RA = ROLLOUT / "launch/readahead"
HOME = Path.home()


def pairs():
    yield (STATS / "saved/before-discovery/eyelinux-stats",
           STATS / "build/eyelinux-stats", HOME / ".local/lib/eyelinux-stats/eyelinux-stats")
    yield (RA / "before-dec27/launch-readahead", RA / "launch-readahead",
           HOME / ".local/share/launch-readahead/launch-readahead")
    for old in sorted((RA / "before-dec27/lists").glob("*.list")):
        yield old, RA / "lists" / old.name, HOME / ".config/launch-readahead" / old.name


def contents(path):
    info = path.lstat()
    if not (stat.S_ISREG(info.st_mode) and path.resolve() == path and
            info.st_uid == os.getuid() and not info.st_mode & 0o022):
        raise ValueError(f"unexpected path or owner: {path}")
    return path.read_bytes()


def put(dest, expected, data):
    if contents(dest) != expected:
        raise ValueError(f"changed during update: {dest}")
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete_on_close=False) as scratch:
        scratch.write(data)
        scratch.flush()
        os.fchmod(scratch.fileno(), stat.S_IMODE(dest.stat().st_mode))
        os.fsync(scratch.fileno())
        os.replace(scratch.name, dest)


def change(mode):
    staged = []
    for old, current, dest in pairs():
        before, after, installed = map(contents, (old, current, dest))
        if installed not in (before, after):
            raise ValueError(f"keep local edits: {dest}")
        wanted = before if mode == "undo" else after
        if installed != wanted:
            staged.append((dest, installed, wanted))
    if mode == "check" and staged:
        raise SystemExit("local files do not match the latest build")
    done = []
    try:
        for dest, previous, wanted in staged:
            put(dest, previous, wanted)
            done.append((dest, wanted, previous))
    except BaseException:
        for row in reversed(done):
            put(*row)
        raise
    print(f"{mode}: {len(staged)} files changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("apply", "undo", "check"))
    change(parser.parse_args().mode)
