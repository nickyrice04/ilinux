#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Stage one exact RAM1 file on the existing Lab Data volume after approval."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT / "tools/recovery31aj/stage_lab.py"
OLD_SHA256 = "e32428e6522643671c6a6e5b6edc791650ed91f02cdb782bc628327b26f93dad"
SOURCE = ROOT / "build/j716c-inline-candidate-v4/job/out/aura-J716C-26B131-RAM1.PRIVATE.macho"
SHA256 = "5a8f3d059a89392c7baad2d56bc53be4b017468df4370a7406daa5148337b578"
RECORD = {"bytes": 153190400, "sha256": SHA256}
KIT = "iLinux-RAM1"
NAME = "ram1.macho"


def load(path, expected=None):
    data = path.read_bytes()
    if expected is not None and hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Pinned staging helper")
    spec = importlib.util.spec_from_file_location("ram1_" + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), module.__dict__)
    return module


def directory_id(fd):
    metadata = os.fstat(fd)
    return metadata.st_dev, metadata.st_ino


def copy_to_new_kit(base_fd, source_fd, check, recheck):
    source_id = check(source_fd)
    os.mkdir(KIT, 0o700, dir_fd=base_fd)
    dest = None
    created_file = False
    try:
        dest = os.open(KIT, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY, dir_fd=base_fd)
        dst = os.open(NAME, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dest)
        created_file = True
        with os.fdopen(os.dup(source_fd), "rb") as source, os.fdopen(dst, "wb") as output:
            source.seek(0)
            remaining = source_id[2]
            while remaining:
                block = source.read(min(remaining, 1024 * 1024))
                if not block:
                    raise ValueError("Source truncated")
                output.write(block)
                remaining -= len(block)
            if source.read(1):
                raise ValueError("Source size changed")
            output.flush()
            os.fsync(output.fileno())
            check(output.fileno())
        if check(source_fd) != source_id:
            raise ValueError("Source changed")
        os.fsync(dest)
        os.fsync(base_fd)
        recheck()
        current = os.stat(KIT, dir_fd=base_fd, follow_symlinks=False)
        if (current.st_dev, current.st_ino) != directory_id(dest):
            raise ValueError("Named destination changed")
    except BaseException:
        if dest is not None:
            if created_file:
                try:
                    os.unlink(NAME, dir_fd=dest)
                except OSError:
                    pass
            try:
                current = os.stat(KIT, dir_fd=base_fd, follow_symlinks=False)
                if (current.st_dev, current.st_ino) == directory_id(dest):
                    os.rmdir(KIT, dir_fd=base_fd)
            except OSError:
                pass
        raise
    finally:
        if dest is not None:
            os.close(dest)


def run(result):
    result["failed_stage"] = "PLATFORM_OR_ROOT"
    if sys.platform != "darwin" or os.geteuid() != 0:
        raise ValueError("Local administrator required")
    result["failed_stage"] = "STOCK_PREFLIGHT"
    verified = load(HERE / "verify_selected.py")
    stock = verified.inspect("stock", None)
    if not stock["phase_verified"]:
        result["stock_check"] = stock
        raise ValueError("Stock desktop verification refused")
    result["failed_stage"] = "LAB_DATA_BINDING"
    frozen = verified.source_reader()
    staging = load(OLD, OLD_SHA256)
    backend = staging.LiveBackend()
    binding = staging.guard_metadata(backend.observe(frozen), frozen)
    result["failed_stage"] = "SOURCE_OPEN"
    source = frozen.secure_open(SOURCE)
    try:
        lab = frozen.secure_open(staging.DATA, directory=True)
        try:
            def recheck():
                if staging.guard_metadata(backend.observe(frozen), frozen) != binding:
                    raise ValueError("Lab volume pairing changed")
                named = frozen.secure_open(staging.DATA, directory=True)
                try:
                    if directory_id(named) != directory_id(lab):
                        raise ValueError("Lab mount changed")
                finally:
                    os.close(named)

            result["failed_stage"] = "EXCLUSIVE_COPY_OR_READBACK"
            copy_to_new_kit(lab, source, lambda fd: staging.digest_fd(fd, RECORD), recheck)
        finally:
            os.close(lab)
    finally:
        os.close(source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", action="store_true", help="Copy only after the owner approves Lab Data staging")
    if not parser.parse_args().stage:
        parser.print_help()
        return 0
    result = {"schema": "ilinux-ram1-lab-data-stage-v1", "staged": False,
              "boot_settings_changed": False, "boot_object_installed": False, "native_ready": False}
    try:
        run(result)
    except Exception:
        print(json.dumps(dict(result, status="REFUSED")))
        return 2
    print(json.dumps(dict(result, status="STAGED", staged=True, failed_stage=None, file=NAME, **RECORD)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
