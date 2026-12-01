#!/usr/bin/env python3
"""Test the publisher's delivered load commands and non-writing launch path."""
import argparse
import runpy
import struct
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILDER = runpy.run_path(str(HERE / "prepare.py"))
validate = BUILDER["validate_publisher"]


def specimen(commands):
    body = b"".join(commands)
    return struct.pack("<8I", 0xfeedfacf, 0x100000c, 0, 2, len(commands), len(body), 0, 0) + body


UUID = struct.pack("<II", 0x1b, 24) + bytes(range(1, 17))


class PublisherTests(unittest.TestCase):
    def test_exact_delivered_rejection(self):
        with zipfile.ZipFile(ARGS.rejected_kit) as archive:
            old = archive.read("publish")
        with self.assertRaisesRegex(ValueError, "exactly one LC_UUID"):
            validate(old)

    def test_delivered_publisher_and_no_write_arguments(self):
        publisher = ARGS.kit / "publish"
        validate(publisher.read_bytes())
        for args in ([], ["invalid"], ["invalid", "invalid"],
                     ["/System/Volumes/Data/.ilinux-usb1.invalid/child", "/System/Volumes/Data/iLinux-USB1"]):
            result = subprocess.run([str(publisher), *args], capture_output=True, timeout=5)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (2, b"", b""))

    def test_content_reproducible_default_uuid(self):
        with tempfile.TemporaryDirectory(dir=HERE.parents[1] / "build") as directory:
            root = Path(directory)
            built = []
            for name in ("a", "b"):
                folder = root / name
                folder.mkdir()
                target = folder / "publish"
                BUILDER["build_publisher"](target)
                built.append(target.read_bytes())
            self.assertEqual(built[0], built[1])
            self.assertEqual(built[0], (ARGS.kit / "publish").read_bytes())

    def test_missing_duplicate_or_zero_uuid_refused(self):
        validate(specimen([UUID]))
        for commands in ([struct.pack("<II", 0, 8)], [UUID, UUID],
                         [struct.pack("<II", 0x1b, 24) + b"\0" * 16]):
            with self.assertRaises(ValueError):
                validate(specimen(commands))

    def test_malformed_command_and_header_refused(self):
        for data in (b"", b"\0" * 32, specimen([struct.pack("<II", 0x1b, 8)]),
                     specimen([UUID])[:-1], specimen([struct.pack("<II", 0x1b, 32) + UUID[8:]])):
            with self.assertRaises(ValueError):
                validate(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", required=True, type=Path)
    parser.add_argument("--rejected-kit", required=True, type=Path)
    ARGS, remaining = parser.parse_known_args()
    unittest.main(argv=[__file__, *remaining])
