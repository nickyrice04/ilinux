#!/usr/bin/python3 -IB
# SPDX-License-Identifier: MIT
"""Compile a private application's Python files once, outside its verified tree.

  bytecode.py build  TREE CACHE     compile, check and publish a new CACHE folder
  bytecode.py verify TREE CACHE     check every compiled file against its source
  bytecode.py undo   TREE CACHE     remove a CACHE that still matches its manifest

Python reads each source file on import and compares its hash with the one stored
in the compiled file (PEP 552, "checked hash"). An edited or updated source is
compiled from the new text as before. Timestamps are never consulted.
Nothing here starts the application or imports its modules.
"""
import ctypes
import hashlib
import importlib.util
import json
import marshal
import os
from pathlib import Path
import stat
import sys
import tempfile
import warnings

MAGIC = importlib.util.MAGIC_NUMBER
RELEASED_314 = 3627
SUFFIX = ".cpython-314.pyc"
FOLDERS = ("usr/lib/python3.14", "usr/lib/python3/dist-packages", "usr/share/blender/scripts/modules",
           "usr/share/blender/scripts/startup", "usr/share/blender/scripts/addons_core")
SKIP = {"test", "tests", "idlelib", "turtledemo", "ensurepip", "pydoc_data", "__pycache__"}
MANIFEST, READY = "manifest.json", "ready"


class Stop(Exception):
    pass


def need(condition, message):
    if not condition:
        raise Stop(message)


# BEGIN bytecode-ready
def bytecode_ready(cache, tree):
    """CACHE as text if it is private, complete and made for TREE. Otherwise None."""
    try:
        folder = os.open(cache, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            info = os.fstat(folder)
            fd = os.open("ready", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=folder)
            try:
                mark, text = os.fstat(fd), os.read(fd, 4097)
            finally:
                os.close(fd)
        finally:
            os.close(folder)
    except OSError:
        return None
    private = all(i.st_uid == os.getuid() and not i.st_mode & 0o077 for i in (info, mark))
    wanted = b"eyelinux-bytecode/1\n3627\n" + os.fsencode(tree) + b"\n"
    return os.fspath(cache) if private and stat.S_ISREG(mark.st_mode) and text == wanted else None
# END bytecode-ready


def owned(path, folder):
    info = path.lstat()
    kind = stat.S_ISDIR if folder else stat.S_ISREG
    need(kind(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o022,
         f"Unexpected owner, type or mode at {path}")
    return info


def sources(tree, folders=FOLDERS):
    """Regular Python files in the import folders. Links and test suites are left to compile as before."""
    for name in folders:
        top = tree / name
        if not os.path.lexists(top):
            continue
        for base, dirs, files in os.walk(top, followlinks=False):
            base = Path(base)
            owned(base, True)
            dirs[:] = sorted(d for d in dirs if d not in SKIP and not (base / d).is_symlink())
            for file in sorted(files):
                path = base / file
                if file.endswith(".py") and not path.is_symlink():
                    owned(path, False)
                    yield path


def compiled(path):
    """The exact file Python would accept for PATH, or None if it has no valid syntax."""
    source = path.read_bytes()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            code = compile(source, str(path), "exec", dont_inherit=True, optimize=0)
    except (SyntaxError, ValueError):
        return None
    return MAGIC + (0b11).to_bytes(4, "little") + importlib.util.source_hash(source) + marshal.dumps(code)


def place(path):
    """Where Python looks below PYTHONPYCACHEPREFIX for an absolute source path."""
    return Path(*path.parent.parts[1:]) / (path.name.removesuffix(".py") + SUFFIX)


def libc():
    lib = ctypes.CDLL(None, use_errno=True)
    lib.renameat2.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    return lib


def move_new(old, new):
    need(libc().renameat2(-100, os.fsencode(old), -100, os.fsencode(new), 1) == 0,
         f"Preserving an existing {new.name}")


def write(path, data):
    with path.open("xb") as stream:
        stream.write(data)


def clear(folder):
    """Remove only what a manifest or an unpublished build could contain."""
    for base, dirs, files in os.walk(folder, topdown=False, followlinks=False):
        for name in files:
            need(name.endswith(SUFFIX) or name in (MANIFEST, READY), f"Preserving unexpected {name}")
            os.unlink(Path(base) / name)
        os.rmdir(base)


def locations(tree, cache, present=True):
    tree, cache = Path(tree), Path(cache)
    need(os.getuid() == os.geteuid() != 0, "Use the ordinary desktop account")
    need(int.from_bytes(MAGIC[:2], "little") == RELEASED_314, "Use the released Python 3.14 to build this cache")
    need(tree.is_absolute() and tree.resolve() == tree, "Use the real path of the application folder")
    if present:
        owned(tree, True)
    need(cache.is_absolute() and cache.parent.resolve() == cache.parent and not cache.is_relative_to(tree / "usr"),
         "Keep compiled files outside the verified application tree")
    owned(cache.parent, True)
    return tree, cache


def build(tree, cache):
    tree, cache = locations(tree, cache)
    need(not os.path.lexists(cache), "Compiled files already exist. Verify or undo them first.")
    work = Path(tempfile.mkdtemp(dir=cache.parent, prefix=".eyelinux-bytecode-"))
    try:
        stage, rows, skipped = work / "cache", {}, []
        stage.mkdir(mode=0o700)
        for path in sources(tree):
            data = compiled(path)
            if data is None:
                skipped.append(str(path.relative_to(tree)))
                continue
            target = stage / place(path)
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            write(target, data)
            rows[str(path.relative_to(tree))] = [len(data), hashlib.sha256(data).hexdigest()]
        need(rows, "No Python files found")
        write(stage / MANIFEST, (json.dumps(dict(files=rows, skipped=skipped), sort_keys=True) + "\n").encode())
        write(stage / READY, b"eyelinux-bytecode/1\n%d\n" % RELEASED_314 + os.fsencode(tree) + b"\n")
        # Python falls back to the source for an empty compiled file but raises
        # on one cut short. Reach the disk before the folder gets its name.
        fd = os.open(stage, os.O_RDONLY | os.O_DIRECTORY)
        try:
            need(libc().syncfs(fd) == 0, "Could not store the compiled files")
        finally:
            os.close(fd)
        move_new(stage, cache)
    finally:
        clear(work)
    return dict(compiled=len(rows), bytes=sum(r[0] for r in rows.values()), skipped=skipped)


def contents(tree, cache):
    owned(cache, True)
    need(bytecode_ready(cache, tree), "Incomplete, shared or foreign compiled files")
    rows = json.loads((cache / MANIFEST).read_bytes())["files"]
    expected = {place(tree / name): row for name, row in rows.items()}
    found = {}
    for base, _, files in os.walk(cache, followlinks=False):
        for name in files:
            path = Path(base) / name
            if path.parent == cache and name in (MANIFEST, READY):
                continue
            owned(path, False)
            data = path.read_bytes()
            found[path.relative_to(cache)] = [len(data), hashlib.sha256(data).hexdigest()]
    need(found == expected, "Compiled files differ from their manifest")
    return rows


def verify(tree, cache):
    """Compiled files match the manifest. List sources Python would now compile from text."""
    tree, cache = locations(tree, cache)
    rows = contents(tree, cache)
    stale = []
    for name in rows:
        try:
            current = importlib.util.source_hash((tree / name).read_bytes())
        except FileNotFoundError:
            current = b""
        with (cache / place(tree / name)).open("rb") as stream:
            if stream.read(16)[8:] != current:
                stale.append(name)
    return dict(compiled=len(rows), changed_sources=stale)


def undo(tree, cache):
    tree, cache = locations(tree, cache, present=False)      # the application may already be gone
    if not os.path.lexists(cache):
        return dict(removed=0)
    count = len(contents(tree, cache))
    work = Path(tempfile.mkdtemp(dir=cache.parent, prefix=".eyelinux-bytecode-"))
    move_new(cache, work / "cache")
    clear(work)
    return dict(removed=count)


if __name__ == "__main__":
    actions = dict(build=build, verify=verify, undo=undo)
    if len(sys.argv) != 4 or sys.argv[1] not in actions:
        sys.exit(__doc__)
    os.umask(0o077)
    try:
        print(json.dumps(actions[sys.argv[1]](*sys.argv[2:]), sort_keys=True))
    except (Stop, OSError, ValueError, KeyError) as error:
        sys.exit(f"Compiled files not changed. {error}")
