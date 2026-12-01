#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise exact RAM1 identity with local inputs and synthetic envelopes."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("ram1_build_classifier", HERE / "build_classifier.py")
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)
CANDIDATE_BYTES, ROOT = BUILDER.CANDIDATE_BYTES, BUILDER.ROOT

MAX_FILE = 161 * 1024 * 1024
MAX_COMPRESSED = 32 * 1024 * 1024
SCHEMA = "ilinux-ram1-candidate-classifier-v1"


def header(tag, size):
    if size < 128:
        return bytes((tag, size))
    encoded = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes((tag, 128 | len(encoded))) + encoded


def tlv(tag, data):
    return header(tag, len(data)) + data


def integer(value):
    return tlv(2, value.to_bytes((value.bit_length() + 8) // 8, "big"))


def metadata(declared):
    return tlv(0x30, integer(1) + integer(declared))


def im4p(body, extras=b""):
    fields = tlv(0x16, b"IM4P") + tlv(0x16, b"krnl") + tlv(0x16, b"synthetic")
    return tlv(0x30, fields + tlv(4, body) + extras)


class ClassifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="ram1-classifier-fixtures-", dir=ROOT / "build")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.work = Path(cls.temp.name)
        cls.raw_copy = cls.work / "different-raw.macho"
        with cls.raw_copy.open("wb") as f:
            f.write(b"\xcf\xfa\xed\xfe")
            f.truncate(CANDIDATE_BYTES)
        cls.compressed = cls.work / "own-ram1.lzfse"
        subprocess.run(["/usr/bin/compression_tool", "-encode", "-a", "lzfse",
                        "-i", str(cls.candidate), "-o", str(cls.compressed)],
                       timeout=60, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if not 0 < cls.compressed.stat().st_size < MAX_COMPRESSED:
            raise ValueError("Synthetic compressed specimen out of classifier bounds")
        cls.compressed_data = cls.compressed.read_bytes()

    def call(self, *options, pass_fds=(), stdin=subprocess.DEVNULL):
        result = subprocess.run([str(self.binary), *map(str, options)], pass_fds=pass_fds, stdin=stdin,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
        self.assertEqual(result.stderr, b"")
        self.assertLess(len(result.stdout), 512)
        report = json.loads(result.stdout)
        self.assertEqual(set(report),
                         {"schema", "status", "exact_ram1", "format", "codec", "logical_bytes", "reason"})
        self.assertEqual(report["schema"], SCHEMA)
        return result.returncode, report

    def fixture(self, name, data):
        path = self.work / name
        path.write_bytes(data)
        return path

    def assert_observed(self, options, format, codec, exact, logical_bytes=CANDIDATE_BYTES, **kw):
        code, report = self.call(*options, **kw)
        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "OBSERVED")
        self.assertIs(report["exact_ram1"], exact)
        self.assertEqual((report["format"], report["codec"], report["logical_bytes"]),
                         (format, codec, logical_bytes))

    def assert_refused(self, *options, **kw):
        code, report = self.call(*options, **kw)
        self.assertEqual(code, 2)
        self.assertEqual(report["status"], "REFUSED")
        self.assertIs(report["exact_ram1"], False)
        self.assertIsNone(report["logical_bytes"])

    def test_actual_raw_and_inherited_descriptor(self):
        self.assert_observed(("--file", self.candidate), "RAW", "NONE", True)
        with self.candidate.open("rb", buffering=0) as stream:
            stream.seek(1)
            fd = stream.fileno()
            self.assert_observed(("--fd", fd), "RAW", "NONE", True, pass_fds=(fd,))
            self.assertEqual(stream.tell(), 1)
            self.assert_observed(("--fd", 0), "RAW", "NONE", True, stdin=stream)

    def test_same_length_different_bytes(self):
        self.assert_observed(("--file", self.raw_copy), "RAW", "NONE", False)

    def test_actual_ram1_in_strict_compressed_forms(self):
        self.assert_observed(("--file", self.compressed), "RAW", "LZFSE", True)
        nested = im4p(self.compressed_data, metadata(CANDIDATE_BYTES))
        path = self.fixture("synthetic-compressed.im4p", nested)
        self.assert_observed(("--file", path), "IM4P", "LZFSE", True)
        outer = tlv(0x30, tlv(0x16, b"IMG4") + nested + tlv(0xa0, b"opaque synthetic metadata"))
        path = self.fixture("synthetic-compressed.img4", outer)
        self.assert_observed(("--file", path), "IMG4", "LZFSE", True)

    def test_uncompressed_im4p_containing_exact_ram1(self):
        fields = tlv(0x16, b"IM4P") + tlv(0x16, b"krnl") + tlv(0x16, b"synthetic")
        body_header = header(4, CANDIDATE_BYTES)
        prefix = header(0x30, len(fields) + len(body_header) + CANDIDATE_BYTES) + fields + body_header
        path = self.work / "synthetic-plain.im4p"
        with path.open("wb") as out, self.candidate.open("rb") as source:
            out.write(prefix)
            shutil.copyfileobj(source, out, length=1024 * 1024)
        self.assert_observed(("--file", path), "IM4P", "NONE", True)

    def test_frame_and_envelope_boundaries(self):
        cases = {
            "lzfse-trailing": self.compressed_data + b"\0",
            "lzfse-truncated": self.compressed_data[:-1],
            "declared-size-mismatch": im4p(self.compressed_data, metadata(CANDIDATE_BYTES - 1)),
            "outer-trailing": im4p(self.compressed_data) + b"\0",
            "nonminimal-der": b"\x30\x81\x03\x16\x01x",
        }
        for name, data in cases.items():
            with self.subTest(name=name):
                self.assert_refused("--file", self.fixture(name, data))

    def test_opaque_keybag_cannot_match(self):
        path = self.fixture("opaque-keybag.im4p", im4p(self.compressed_data, tlv(4, b"synthetic")))
        self.assert_observed(("--file", path), "IM4P", "KEYBAG_BLOCKED", False, None)

    def test_unsafe_file_entries_and_descriptor(self):
        oversized = self.work / "over-cap"
        with oversized.open("wb") as f:
            f.truncate(MAX_FILE + 1)
        self.assert_refused("--file", oversized)
        alias = self.work / "symlink"
        alias.symlink_to(self.candidate)
        self.assert_refused("--file", alias)
        self.assert_refused("--file", self.work)
        self.assert_refused("--file", self.fixture("empty", b""))
        self.assert_refused("--fd", "999999999999999999999999")
        read_end, write_end = os.pipe()
        try:
            self.assert_refused("--fd", read_end, pass_fds=(read_end,))
        finally:
            os.close(read_end)
            os.close(write_end)


def workspace_file(path):
    result = path.resolve(strict=True)
    if (ROOT / "build") not in result.parents or not result.is_file():
        raise ValueError("Tests require a regular file under the workspace build directory")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classifier", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    args, unittest_args = parser.parse_known_args()
    ClassifierTests.binary = workspace_file(args.classifier)
    ClassifierTests.candidate = workspace_file(args.candidate)
    unittest.main(argv=[sys.argv[0], *unittest_args])
