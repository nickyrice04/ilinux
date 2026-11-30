#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Identify the stage of the guarded Lab custom-object read without making changes."""

import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import types

ROOT = Path(__file__).resolve().parents[2]
CLASSIFIER = ROOT / "tools/m1n1-client/direct31ai/selected_object.py"
CLASSIFIER_SHA256 = "5a7fa4242358e84dbd3a3d72c49464207df879581f0ae8663a9f3994827c6c4d"
CLASSIFIER_CAP = 64 * 1024
SCHEMA = "ilinux-26b131-selected-object-status-v1"
REFUSALS = (OSError, ValueError, KeyError, TypeError, IndexError,
            OverflowError, subprocess.SubprocessError)


def stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def load_frozen():
    fd = os.open(CLASSIFIER, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= CLASSIFIER_CAP:
            raise ValueError("Unsafe classifier source")
        data = stream.read(CLASSIFIER_CAP + 1)
        if len(data) != before.st_size or stamp(before) != stamp(os.fstat(stream.fileno())):
            raise ValueError("Unstable classifier source")
    if hashlib.sha256(data).hexdigest() != CLASSIFIER_SHA256:
        raise ValueError("Unpinned classifier source")
    classifier = types.ModuleType("selected31ai_frozen")
    classifier.__file__ = str(CLASSIFIER)
    exec(compile(data, str(CLASSIFIER), "exec"), classifier.__dict__)
    return classifier, classifier.load_helper()


def report(stage, state="UNVERIFIED", relation="NOT_KNOWN"):
    return {
        "schema": SCHEMA,
        "read_only": True,
        "settings_changed": False,
        "status": "OBSERVED" if stage is None else "REFUSED",
        "failed_stage": stage,
        "selected_object_state": state,
        "payload_relation": relation,
        "configured_file_only": True,
        "default_selection_verified": False,
        "bootability_verified": False,
        "restoration_verified": False,
        "identifiers_returned": False,
    }


def read_selected(base, path):
    try:
        fd = base.secure_open(path)
    except OSError as error:
        if error.errno == errno.ENOENT:
            return report("SELECTED_PATH_MISSING", "MISSING_PATH"), None
        return report("SELECTED_PATH_UNSAFE"), None
    except (REFUSALS + (base.Refused,)):
        return report("SELECTED_PATH_UNSAFE"), None
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size == 0:
            return report("SELECTED_FILE_UNSAFE"), None
        if before.st_size > base.MAX_FILE:
            return report("SELECTED_FILE_OVERSIZE"), None
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(base.MAX_FILE + 1)
        if len(data) != before.st_size or stamp(before) != stamp(os.fstat(fd)):
            return report("SELECTED_FILE_CHANGED"), None
    except OSError:
        return report("SELECTED_FILE_READ"), None
    finally:
        os.close(fd)
    return None, data


def inspect_live():
    if sys.platform != "darwin" or os.geteuid() != 0:
        return report("PLATFORM_OR_ROOT")
    stage = "FROZEN_HELPER"
    refusals = REFUSALS
    try:
        classifier, base = load_frozen()
        refusals += (base.Refused,)
        stage = "TARGET_MODEL"
        base.require(base.capture(["/usr/sbin/sysctl", "-n", "hw.model"], 64).strip() == b"Mac17,6")
        stage = "KNOWN_REFERENCES"
        references = base.load_references(base.DEFAULT_REFERENCES)
        stage = "LAB_TARGET"
        os.close(base.secure_open(base.LAB_MOUNT, directory=True))
        lab, original = base.disk_info(base.LAB_MOUNT), base.disk_info("/")
        base.require(original.get("VolumeName") == "Macintosh HD")
        apfs = base.plistlib.loads(base.capture(["/usr/sbin/diskutil", "apfs", "list", "-plist"]))
        target = base.guard_target(lab, original, apfs)
        stage = "PREBOOT"
        preboot = base.guard_preboot(target, base.disk_info(target["preboot"]["DeviceIdentifier"]))
        os.close(base.secure_open(preboot, directory=True))
        stage = "POLICY_CAPTURE"
        raw = base.capture(["/usr/bin/bputil", "-d", "-v", target["group"]], base.MAX_POLICY)
        stage = "POLICY_PARSE"
        selected = base.parse_policy(raw)
        if selected["coih"] is None:
            return report(None, "ABSENT")
        stage = "SELECTED_PATH_UNSAFE"
        path = base.selected_path(target, preboot, selected)
        failure, data = read_selected(base, path)
        if failure is not None:
            return failure
        stage = "PAYLOAD_CLASSIFICATION"
        relation = classifier.classify(data, references, base)["payload_relation"]
        if relation not in ("EXACT_BOOT021", "EXACT_31AF"):
            relation = "NOT_KNOWN"
        return report(None, "PRESENT", relation)
    except refusals:
        return report(stage)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Explicit, local-root, read-only Mac17,6 inspection")
    if not parser.parse_args(argv).live:
        parser.print_help()
        return 0
    result = inspect_live()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "OBSERVED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
