#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Prepare the SSD-boot Stage 1 for the Recovery visit (step 6 of the SSD install plan).

  python3 -I -B tools/ssd-stage1/prepare.py fill ssd-stage1-<name>
      Read the EFI partition's ID with diskutil (read-only), fill it and the Stage 2 path into the
      pinned boot object's empty configuration block, and write the private result to
      build/ssd-stage1-<name>/ssd-stage1.PRIVATE.macho. Prints no partition ID.
  sudo /usr/bin/python3 -I -B tools/ssd-stage1/prepare.py stage build/ssd-stage1-<name>/ssd-stage1.PRIVATE.macho
      Copy it to the Lab's data volume for Recovery: /Volumes/iLinux Boot Lab - Data/iLinux-SSD/
      (owner root, folder 0700, file 0600), where enroll_recovery.sh expects it.
  python3 -I -B tools/ssd-stage1/prepare.py command <commit>
      The one-paste Recovery line, pinned to the commit that holds enroll_recovery.sh and its digest.

The boot object is Aura 1.0.0b19's lab Stage 1 (RELEASE=1 CHAINLOADING=1 BUILTIN_LOGO=aurora
LAB_PROXY=1 DEBUGUSB_PROXY=1) wrapped by Aura's macho_boot_object.py with the execute-window
padding, built offline by kernel/experiments/j716c-inline-candidate (--ssd-stage1). The block
format is Aura's src/stage1_config.c: the magic and version 1, then a u32 proxy window, the
lowercase partition ID in 40 bytes, the Stage 2 path after a ';' in 192 bytes, and a CRC-32 of
everything from the version to the path. An empty block is all zeros after the version.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import struct
import subprocess
import sys
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUILD = ROOT / "build/j716c-inline-candidate-ssd-stage1-v1/job/out/ssd-stage1.macho"
BOOT_BYTES = 153190400
BOOT_SHA256 = "33ae64709a658287ebdcd45c3b5f5f2145673a923e17eeeabb4b4cf404e4b4d1"
FIELDS_OFFSET = 1153116  # the window, ID, path and CRC, right after the magic and version
MAGIC = b"AURORA-S1-CFG01\0"
FIELDS = struct.Struct("<I40s192sI")  # window_ms, esp_uuid, stage2_path, crc32
STAGE2_PATH = "aurora/stage2.bin"
WINDOW_MS = 0
# The EFI partition macOS made on December 3 (native/storage/j716c-ssd-install-plan.md).
ESP_OFFSET = 493594738688
ESP_BYTES = 2147483648
LAB_DATA = Path("/Volumes/iLinux Boot Lab - Data")
KIT = "iLinux-SSD"
NAME = "ssd-stage1.macho"
SCRIPT = HERE / "enroll_recovery.sh"
MAX_SCRIPT_BYTES = 30000
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def diskutil_argv(verb, *args):
    """diskutil's command line: -plist goes right after the verb ("info -plist disk0s3")."""
    return ["/usr/sbin/diskutil", verb, "-plist", *args]


def esp_id(diskutil=None):
    """The ID of the one EFI partition at the planned offset and size, in lowercase. Read-only."""
    diskutil = diskutil or (lambda *args: plistlib.loads(
        subprocess.run(diskutil_argv(*args), capture_output=True, check=True).stdout))
    found = []
    listing = diskutil("list")
    for disk in listing.get("AllDisksAndPartitions", []):
        for part in disk.get("Partitions", []):
            if part.get("Content") != "EFI":
                continue
            info = diskutil("info", part["DeviceIdentifier"])
            if (info.get("PartitionMapPartitionOffset"), info.get("TotalSize"), info.get("Internal")) == \
                    (ESP_OFFSET, ESP_BYTES, True):
                found.append(str(info.get("DiskUUID", "")).lower())
    require(len(found) == 1, f"expected one EFI partition at the planned offset and size, found {len(found)}")
    require(UUID.fullmatch(found[0]), "unexpected EFI partition ID")
    return found[0]


def fields(uuid, path=STAGE2_PATH, window_ms=WINDOW_MS):
    """The filled block after the magic: version 1, then FIELDS with a CRC over version..path."""
    require(UUID.fullmatch(uuid), "EFI partition ID must be canonical lowercase")
    encoded = (";" + path).encode("ascii")
    require(len(encoded) < 192 and 0 <= window_ms <= 99999, "path or window out of range")
    body = struct.pack("<II40s192s", 1, window_ms, uuid.encode("ascii"), encoded)
    return body[4:] + struct.pack("<I", zlib.crc32(body))


def fill(data, uuid, offset=None, path=STAGE2_PATH):
    """data with its empty configuration block filled; refuses anything but one empty block."""
    require(data.count(MAGIC) == 1, "configuration magic must occur exactly once")
    at = data.index(MAGIC) + len(MAGIC)
    require(offset is None or at + 4 == offset, "configuration block is not where the build put it")
    require(struct.unpack_from("<I", data, at)[0] == 1, "unsupported configuration version")
    require(data[at + 4:at + 4 + FIELDS.size] == bytes(FIELDS.size), "configuration block is not empty")
    filled = fields(uuid, path)
    return data[:at + 4] + filled + data[at + 4 + FIELDS.size:]


def write_sparse(path, data, chunk=1 << 20):
    """Write data, leaving all-zero chunks as holes, as the build wrote its padding."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        for start in range(0, len(data), chunk):
            block = data[start:start + chunk]
            if block.count(0) != len(block):
                os.pwrite(fd, block, start)
        os.ftruncate(fd, len(data))
        os.fsync(fd)
    finally:
        os.close(fd)


def pinned_build(path=BUILD):
    require(BOOT_BYTES and BOOT_SHA256, "the Stage 1 build is not pinned yet")
    data = path.read_bytes()
    require(len(data) == BOOT_BYTES and hashlib.sha256(data).hexdigest() == BOOT_SHA256,
            "the Stage 1 build differs from its pin")
    return data


def do_fill(name):
    require(re.fullmatch(r"ssd-stage1-[a-z0-9-]{1,40}", name), "use a fresh ssd-stage1-* name")
    out = ROOT / "build" / name
    require(not out.exists(), "use a fresh ssd-stage1-* name")
    data = fill(pinned_build(), esp_id(), FIELDS_OFFSET)  # before any folder exists, so a refusal leaves none
    out.mkdir(mode=0o700)
    write_sparse(out / "ssd-stage1.PRIVATE.macho", data)
    receipt = {"schema": "ilinux-ssd-stage1-filled-v1", "private": True, "boot_object_bytes": len(data),
               "unfilled_sha256": BOOT_SHA256, "stage2_path": STAGE2_PATH, "window_ms": WINDOW_MS}
    (out / "receipt.json").write_text(json.dumps(receipt, indent=1) + "\n")
    print(f"Filled: build/{name}/ssd-stage1.PRIVATE.macho. Next, as root: "
          f"sudo /usr/bin/python3 -I -B tools/ssd-stage1/prepare.py stage build/{name}/ssd-stage1.PRIVATE.macho")


def do_stage(source, data_volume=LAB_DATA):
    require(os.geteuid() == 0, "run stage with sudo")
    require(data_volume.is_dir() and not data_volume.is_symlink() and os.path.ismount(data_volume),
            "the Lab's data volume is not mounted")
    data = Path(source).read_bytes()
    require(len(data) == BOOT_BYTES, "filled object length differs from the build")
    at = FIELDS_OFFSET
    restored = data[:at] + bytes(FIELDS.size) + data[at + FIELDS.size:]
    require(hashlib.sha256(restored).hexdigest() == BOOT_SHA256, "filled object is not the pinned build")
    require(data[at:at + FIELDS.size] == fields(esp_id()), "filled object does not name this Mac's EFI partition")
    base = os.open(data_volume, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.mkdir(KIT, 0o700, dir_fd=base)
        kit = os.open(KIT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=base)
        try:
            os.fchown(kit, 0, 0)
            os.fchmod(kit, 0o700)
            fd = os.open(NAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=kit)
            try:
                for start in range(0, len(data), 1 << 20):
                    block = data[start:start + (1 << 20)]
                    if block.count(0) != len(block):
                        os.pwrite(fd, block, start)
                os.ftruncate(fd, len(data))
                os.fchown(fd, 0, 0)
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            os.close(kit)
    finally:
        os.close(base)
    print(f"Staged for Recovery: {data_volume}/{KIT}/{NAME}")


def command(commit):
    """The one-paste Recovery line, as the USB1 re-enrollment's: one commit, this script's digest."""
    require(re.fullmatch(r"[0-9a-f]{40}", commit), "use the full lowercase commit that holds the script")
    data = SCRIPT.read_bytes()
    require(0 < len(data) < MAX_SCRIPT_BYTES, "script exceeds the download cap")
    line = (
        "(t=$(/usr/bin/mktemp -t ilinux-ssdstage1) || exit 1; trap '/bin/rm -f \"$t\"' EXIT; "
        f"/usr/bin/curl -q -fsS --proto '=https' --max-time 30 --max-filesize {MAX_SCRIPT_BYTES} -o \"$t\" "
        f"'https://raw.githubusercontent.com/nickyrice04/ilinux/{commit}/tools/ssd-stage1/enroll_recovery.sh' && "
        f"[ \"$(/sbin/sha256 -q \"$t\")\" = '{hashlib.sha256(data).hexdigest()}' ] && /bin/bash -n \"$t\" || "
        "{ printf '%s\\n' 'SSD Stage 1 download or verification failed. Stop here.' >&2; exit 1; }; "
        "/bin/bash \"$t\" --enroll-approved)"
    )
    subprocess.run(["/bin/bash", "-n", "-c", line], check=True, timeout=5)
    return line


def main(argv):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = cli.add_subparsers(dest="action", required=True)
    sub.add_parser("fill").add_argument("name")
    sub.add_parser("stage").add_argument("source", type=Path)
    sub.add_parser("command").add_argument("commit")
    args = cli.parse_args(argv)
    try:
        if args.action == "fill":
            do_fill(args.name)
        elif args.action == "stage":
            do_stage(args.source)
        else:
            print(command(args.commit))
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
