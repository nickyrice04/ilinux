#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Use a temporary project directory to exercise the single-file copy."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest


SPEC = importlib.util.spec_from_file_location("stage_fixture", Path(__file__).with_name("stage_candidate.py"))
stage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(stage)


class TestStage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=stage.ROOT / "build")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "source"
        self.source.write_bytes(b"exact candidate specimen")
        self.src_fd = os.open(self.source, os.O_RDONLY)
        self.base_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.src_fd)
        self.addCleanup(os.close, self.base_fd)

    def check(self, file):
        meta = os.fstat(file)
        if os.pread(file, 40, 0) != b"exact candidate specimen":
            raise ValueError("Bad staged bytes")
        return (meta.st_dev, meta.st_ino, meta.st_size)

    def test_exclusive_copy_and_readback(self):
        stage.copy_to_new_kit(self.base_fd, self.src_fd, self.check, lambda: None)
        target = self.root / stage.KIT / stage.NAME
        self.assertEqual(target.read_bytes(), self.source.read_bytes())
        with self.assertRaises(FileExistsError):
            stage.copy_to_new_kit(self.base_fd, self.src_fd, self.check, lambda: None)
        self.assertEqual(target.read_bytes(), self.source.read_bytes())

    def test_refusal_removes_only_new_copy(self):
        def refused():
            raise ValueError("Changed Lab volume")

        with self.assertRaises(ValueError):
            stage.copy_to_new_kit(self.base_fd, self.src_fd, self.check, refused)
        self.assertFalse((self.root / stage.KIT).exists())
        self.assertEqual(self.source.read_bytes(), b"exact candidate specimen")


if __name__ == "__main__":
    unittest.main(verbosity=2)
