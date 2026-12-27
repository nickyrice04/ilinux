#!/usr/bin/python3 -IB
# SPDX-License-Identifier: MIT
"""Make compiled Python files part of the private Blender release, and take them out again.

  release.py add    APP RECEIPT    compile, publish and record the new tree
  release.py verify APP RECEIPT    check the tree, then list sources Python would still compile
  release.py undo   APP RECEIPT    remove compiled files and restore the original receipt

APP is the parity-blender folder. RECEIPT is the blender-tree.json that
install-creative.py wrote. The files go where Python looks by default, so no
launcher, pin or environment variable changes. Python compares each one with its
source on import (PEP 552, "checked hash") and compiles an edited source as before.
Nothing here starts the application or imports its modules.
"""
import hashlib
import importlib.util
import json
import marshal
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import warnings

MAGIC = importlib.util.MAGIC_NUMBER
RELEASED_314 = 3627
CACHE, SUFFIX, STAGED = "__pycache__", ".cpython-314.pyc", ".compiled-"
SCRIPTS = "usr/share/blender/scripts/"
# presets/keyconfig holds the default keymap, which every windowed start runs.
FOLDERS = ("usr/lib/python3.14", "usr/lib/python3/dist-packages", SCRIPTS + "modules", SCRIPTS + "startup",
           SCRIPTS + "addons_core", SCRIPTS + "presets/keyconfig", SCRIPTS + "freestyle/modules")
SKIP = {"test", "tests", "idlelib", "turtledemo", "ensurepip", "pydoc_data", CACHE}
LINKS = ("/etc/ssl/", "/etc/python3.14/", "/etc/localtime")


class Stop(Exception):
    pass


def need(condition, message):
    if not condition:
        raise Stop(message)


def inventory(tree, compiled=True):
    """The digest install-creative.py records. With compiled=False, as if no compiled file were there."""
    need(tree.is_dir() and tree == tree.resolve() and tree.stat().st_uid == os.getuid(), "Unexpected Blender folder")
    total, count = hashlib.sha256(), 0
    for base, dirs, names in os.walk(tree, followlinks=False):
        if not compiled:
            dirs[:] = [d for d in dirs if d != CACHE]
        dirs.sort()
        for name in sorted(dirs + names):
            path = Path(base) / name
            info = path.lstat()
            need(info.st_uid == os.getuid() and not info.st_mode & 0o7000, f"Unexpected owner or mode at {path}")
            if stat.S_ISLNK(info.st_mode):
                key = os.readlink(path)
                need(key.startswith(LINKS) if key.startswith("/") else path.resolve().is_relative_to(tree),
                     f"Unexpected link {path}")
            elif stat.S_ISDIR(info.st_mode):
                key = "dir"
            else:
                need(stat.S_ISREG(info.st_mode) and not info.st_mode & 0o022, f"Unexpected type or mode at {path}")
                with path.open("rb") as stream:
                    key = hashlib.file_digest(stream, "sha256").hexdigest()
                count += 1
            row = json.dumps([str(path.relative_to(tree)), info.st_mode, key], separators=(",", ":"))
            total.update(row.encode() + b"\n")
    return dict(files=count, digest=total.hexdigest())


def caches(app):
    """Every __pycache__ folder in the release, without following links."""
    for base, dirs, _ in os.walk(app / "usr", followlinks=False):
        if CACHE in dirs:
            dirs.remove(CACHE)
            path = Path(base) / CACHE
            need(not path.is_symlink(), f"Unexpected link {path}")
            yield path


def sources(app):
    """(folder, names) of the regular Python files that Blender imports or runs as presets."""
    for name in FOLDERS:
        for base, dirs, names in os.walk(app / name, followlinks=False):
            base = Path(base)
            dirs[:] = sorted(d for d in dirs if d not in SKIP and not (base / d).is_symlink())
            found = [n for n in sorted(names) if n.endswith(".py") and not (base / n).is_symlink()]
            if found:
                yield base, found


def compiled(path):
    """The file Python would accept for PATH, or None if its syntax is not valid."""
    source = path.read_bytes()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            code = compile(source, str(path), "exec", dont_inherit=True, optimize=0)
    except (SyntaxError, ValueError):
        return None
    return MAGIC + (0b11).to_bytes(4, "little") + importlib.util.source_hash(source) + marshal.dumps(code)


def target(folder, name):
    return folder / CACHE / (name.removesuffix(".py") + SUFFIX)


def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix="." + path.name, delete=False) as stream:
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            os.rename(stream.name, path)
        except BaseException:
            os.unlink(stream.name)
            raise


def places(app, receipt):
    app, receipt = Path(app), Path(receipt)
    need(os.getuid() == os.geteuid() != 0, "Use the ordinary desktop account")
    need(app.is_absolute() and app == app.resolve(), "Use the real path of the application folder")
    need(receipt.is_absolute() and receipt.parent == receipt.parent.resolve(), "Use the real path of the receipt")
    return app, receipt, receipt.with_name(receipt.stem + "-source.json")


def right_python():
    need(int.from_bytes(MAGIC[:2], "little") == RELEASED_314, "This step needs Python 3.14, like the private Blender")


def add(app, receipt):
    app, receipt, original = places(app, receipt)
    right_python()
    tree, before = app / "usr", json.loads(receipt.read_bytes())
    need(not any(caches(app)), "Compiled files already exist. Undo them first.")
    need(inventory(tree) == before, "The Blender folder does not match its receipt")
    replace(original, receipt.read_bytes())
    try:
        work = Path(tempfile.mkdtemp(dir=app, prefix=STAGED))
        ready, count, size, skipped = [], 0, 0, []
        for folder, names in sources(app):
            stage = work / str(len(ready))
            stage.mkdir()
            for name in names:
                data = compiled(folder / name)
                if data is None:
                    skipped.append(str((folder / name).relative_to(app)))
                    continue
                (stage / target(folder, name).name).write_bytes(data)
                count, size = count + 1, size + len(data)
            ready.append((stage, folder / CACHE))
        need(count, "No Python files found")
        # Python raises on a compiled file that was cut short, so reach the disk first.
        os.sync()
        for stage, place in ready:
            if any(stage.iterdir()):
                os.rename(stage, place)
        need(inventory(tree, compiled=False) == before, "The Blender folder changed meanwhile")
        replace(receipt, (json.dumps(inventory(tree)) + "\n").encode())
        shutil.rmtree(work)
    except BaseException:
        undo(app, receipt)
        raise
    return dict(compiled=count, bytes=size, skipped=skipped)


def verify(app, receipt):
    app, receipt, _ = places(app, receipt)
    right_python()
    count, stale, absent = 0, [], []
    for folder, names in sources(app):
        for name in names:
            path = folder / name
            try:
                head = target(folder, name).read_bytes()[:16]
            except FileNotFoundError:
                if compiled(path):
                    absent.append(str(path.relative_to(app)))
                continue
            count += 1
            if head != MAGIC + (0b11).to_bytes(4, "little") + importlib.util.source_hash(path.read_bytes()):
                stale.append(str(path.relative_to(app)))
    return dict(compiled=count, matches_receipt=inventory(app / "usr") == json.loads(receipt.read_bytes()),
                stale=stale, not_compiled=absent)


def undo(app, receipt):
    """Works with any Python version, after an interruption and with damaged compiled files."""
    app, receipt, original = places(app, receipt)
    if not original.exists():
        return dict(removed=0, kept=[], matches_original=None)
    if not (app / "usr").exists():          # the application was removed first
        original.unlink()
        return dict(removed=0, kept=[], matches_original=None)
    removed, kept = 0, []
    for cache in list(caches(app)):
        for path in sorted(cache.iterdir()):
            if path.name.endswith(SUFFIX) and stat.S_ISREG(path.lstat().st_mode):
                path.unlink()
                removed += 1
            else:
                kept.append(str(path.relative_to(app)))
        if not any(cache.iterdir()):
            cache.rmdir()
    for stray in app.glob(STAGED + "*"):
        shutil.rmtree(stray)
    try:
        now = inventory(app / "usr")
    except Stop:
        now = None
    known = [json.loads(path.read_bytes()) for path in (receipt, original)]
    if now != known[0]:                     # a later reinstall may have left a newer, correct receipt
        replace(receipt, original.read_bytes())
    original.unlink()
    return dict(removed=removed, kept=kept, matches_original=now in known)


if __name__ == "__main__":
    actions = dict(add=add, verify=verify, undo=undo)
    if len(sys.argv) != 4 or sys.argv[1] not in actions:
        sys.exit(__doc__)
    os.umask(0o077)
    try:
        result = actions[sys.argv[1]](*sys.argv[2:])
    except (Stop, OSError, ValueError) as error:
        sys.exit(f"Not completed. {error}")
    print(json.dumps(result, sort_keys=True))
    sys.exit(any(result.get(k) for k in ("stale", "not_compiled", "kept"))
             or False in (result.get("matches_receipt"), result.get("matches_original")))
