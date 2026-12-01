#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the selected RAM1 or stock Lab boot object from Macintosh HD."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import re
import stat
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = ROOT / "tools/macos26b131/selected_object_status.py"
SOURCE_SHA256 = "969e0f4bb8c8c2f622113edbf337641cad93057d613ec1b8fceebe6f8bf16ae7"
HELPER_SHA256 = "a304532f62aedd21780e77a96ab1194a9ba4837aa19ef9ee7a902b21fc47066a"
RAM1_BYTES = 153190400
BUILD = "26B131"
POLICY_LABELS = {"mode": b"Security Mode", "ctrr": b"Kernel CTRR Status"}
POLICY_DETAILS = {
    "mode": {
        b"Full": (b"", b"Security", b"(smb0): absent", b"(smb0): 0", b"(smb0): false"),
        b"Reduced": (b"", b"Security", b"(smb0): 1", b"(smb0): true"),
        b"Permissive": (b"", b"Security", b"(smb0, smb1): 1", b"(smb0, smb1): true",
                        b"(smb0 && smb1): 1"),
    },
    "ctrr": {b"Enabled": (b"", b"(sip2): absent"), b"Disabled": (b"", b"(sip2): 1")},
}
FAILURES = (OSError, TypeError, ValueError, KeyError, OverflowError, subprocess.SubprocessError)


def policy_value(raw, field):
    rows = []
    for line in raw.split(b"\n"):
        key, colon, value = line.removesuffix(b"\r").partition(b":")
        if colon and key.strip(b" \t") == POLICY_LABELS[field]:
            rows.append(value)
    if len(rows) != 1:
        return "UNKNOWN"
    match = re.fullmatch(rb"[ \t]+([A-Za-z]+)(?:[ \t]+(.*?))?[ \t]*", rows[0])
    if not match:
        return "UNKNOWN"
    name, detail = match.groups()
    allowed = POLICY_DETAILS[field].get(name, ())
    return name.decode("ascii") if (detail or b"") in allowed else "UNKNOWN"


def source_reader():
    data = SOURCE.read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        raise ValueError("Historical reader source pin")
    spec = importlib.util.spec_from_file_location("ram1_pinned_path_reader", SOURCE)
    module = importlib.util.module_from_spec(spec)
    exec(compile(data, str(SOURCE), "exec"), module.__dict__)
    return module.load_frozen()[1]


def selected_snapshot(base, capture, expected):
    model = capture(["/usr/sbin/sysctl", "-n", "hw.model"], 64).strip()
    base.require(model == b"Mac17,6")
    os.close(base.secure_open(base.LAB_MOUNT, directory=True))
    lab = base.disk_info(base.LAB_MOUNT)
    original = base.disk_info("/")
    base.require(original.get("VolumeName") == "Macintosh HD")
    base.require(original.get("Internal") is True and lab.get("Internal") is True)
    base.require(original["APFSContainerReference"] == lab["APFSContainerReference"])
    version = Path(base.LAB_MOUNT) / "System/Library/CoreServices/SystemVersion.plist"
    with os.fdopen(base.secure_open(version), "rb") as stream:
        data = stream.read(8193)
    base.require(0 < len(data) <= 8192 and plistlib.loads(data)["ProductBuildVersion"] == BUILD)
    apfs = plistlib.loads(capture(["/usr/sbin/diskutil", "apfs", "list", "-plist"]))
    target = base.guard_target(lab, original, apfs)
    original_group = base.uuid(original["APFSVolumeGroupID"])
    def read_policy(group):
        return capture(["/usr/bin/bputil", "-d", "-v", group], base.MAX_POLICY)

    original_raw = read_policy(original_group)
    lab_raw = read_policy(target["group"])
    original_mode = policy_value(original_raw, "mode")
    lab_mode = policy_value(lab_raw, "mode")
    ctrr = policy_value(lab_raw, "ctrr")
    selected = base.parse_policy(lab_raw)
    path = None
    if expected == "ram1" and selected["coih"] is not None:
        preboot = base.guard_preboot(target, base.disk_info(target["preboot"]["DeviceIdentifier"]))
        path = base.selected_path(target, preboot, selected)
    # The comparison tuple stays in memory. It contains private identifiers.
    fingerprint = (original_group, target["group"], target["preboot"]["DeviceIdentifier"], selected, path,
                   original_mode, lab_mode, ctrr)
    return (original_mode, lab_mode, ctrr, selected["coih"] is not None, path), fingerprint


def phase_passed(expected, original, lab, ctrr, present, exact):
    if original != "Full":
        return False
    if expected == "stock":
        return lab == "Full" and not present
    if expected == "reduced":
        return lab == "Reduced" and not present
    return lab == "Permissive" and ctrr == "Enabled" and present and exact


def stamp(fd):
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Not a regular file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def helper_checked(path):
    if path is None:
        raise ValueError("Missing verifier helper")
    path = path.absolute()
    if path.resolve(strict=True) != path or ROOT / "build" not in path.parents:
        raise ValueError("Verifier helper must be local to the project build directory")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        state = stamp(stream.fileno())
        if not 0 < state[2] <= 1024 * 1024:
            raise ValueError("Verifier helper size")
        data = stream.read(state[2] + 1)
        if (len(data) != state[2] or state != stamp(stream.fileno()) or
                hashlib.sha256(data).hexdigest() != HELPER_SHA256):
            raise ValueError("Verifier helper pin")
    return path, state


def run_classifier(helper, stream):
    path, before = helper_checked(helper)
    uid = int(os.environ["SUDO_UID"])
    gid = int(os.environ["SUDO_GID"])
    if uid <= 0 or gid < 0:
        raise ValueError("Run the verifier through local administrator authentication")
    # Only the verified, read-only selected-file descriptor is inherited.
    process = subprocess.run([str(path), "--fd", "0"], stdin=stream,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30,
                             env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
                             user=uid, group=gid, extra_groups=[])
    if helper_checked(helper)[1] != before or process.returncode != 0 or len(process.stdout) > 1024:
        raise ValueError("Verifier helper refused input")
    receipt = json.loads(process.stdout)
    if (receipt["schema"] != "ilinux-ram1-candidate-classifier-v1" or receipt["status"] != "OBSERVED" or
            type(receipt["exact_ram1"]) is not bool or not isinstance(receipt["logical_bytes"], int)):
        raise ValueError("Verifier helper receipt")
    return receipt["logical_bytes"] == RAM1_BYTES and receipt["exact_ram1"]


def classify(open_file, path, helper):
    with os.fdopen(open_file(path), "rb") as stream:
        before = stamp(stream.fileno())
        result = run_classifier(helper, stream)
        if before != stamp(stream.fileno()):
            raise ValueError("Selected file changed")
    with os.fdopen(open_file(path), "rb") as current:
        if before != stamp(current.fileno()):
            raise ValueError("Selected path changed")
    return result


def inspect(expected, helper):
    result = {
        "schema": "ilinux-ram1-desktop-selected-v1", "expected": expected,
        "status": "REFUSED", "phase_verified": False, "read_only": True,
        "settings_changed": False, "identifiers_returned": False,
        "bootability_verified": False, "default_selection_verified": False,
        "scope": "MACINTOSH_HD_READ_ONLY",
    }
    if sys.platform != "darwin" or os.geteuid() != 0:
        return dict(result, failed_stage="PLATFORM_OR_ROOT")
    stage = "HISTORICAL_READER"
    failures = FAILURES
    try:
        base = source_reader()
        failures += (base.Refused,)
        stage = "BOUND_TARGET_OR_POLICY"
        first, before = selected_snapshot(base, base.capture, expected)
        original, lab, ctrr, present, path = first
        result.update(original_mode=original, lab_mode=lab, lab_ctrr=ctrr,
                      selected_object_state="PRESENT" if present else "ABSENT")
        exact = False
        if expected == "ram1" and path is not None:
            stage = "SELECTED_FILE_IDENTITY"
            exact = classify(base.secure_open, path, helper)
        stage = "STABLE_POLICY"
        _, after = selected_snapshot(base, base.capture, expected)
        if before != after:
            return dict(result, failed_stage=stage)
        passed = phase_passed(expected, original, lab, ctrr, present, exact)
        return dict(result, status="OBSERVED", exact_ram1=exact, phase_verified=passed, failed_stage=None)
    except failures:
        return dict(result, failed_stage=stage)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect", choices=("stock", "reduced", "ram1"), required=True)
    parser.add_argument("--helper", type=Path, help="Verified local classifier for the RAM1 phase")
    args = parser.parse_args(argv)
    if (args.expect == "ram1") != (args.helper is not None):
        parser.error("Use --helper only with --expect ram1")
    result = inspect(args.expect, args.helper)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["phase_verified"] else 1


if __name__ == "__main__":
    sys.exit(main())
