"""Tiny offline tests. All files and directories are local synthetic fixtures."""
import hashlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import audit
import guards


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(self.work.cleanup)
        self.path = Path(self.work.name)

    def test_mount_id_avoids_path_prefix_guessing(self):
        info = [b'pos:\t0\n', b'mnt_id:\t17\n']
        rows = [b'170 2 1:1 / /dev/shm rw - tmpfs tmpfs rw\n',
                b'17 2 1:2 / /disk rw shared:2 - btrfs /dev/example rw\n']
        guards.check_mount(info, rows)
        for kind in (b'tmpfs', b'ramfs', b'hugetlbfs', b'devtmpfs'):
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, 'RAM'):
                guards.check_mount(info, [b'17 2 0:1 / /export rw - ' + kind + b' none rw\n'])

    def test_unverified_mount_fails(self):
        for info, rows in (([], []), ([b'mnt_id:\t5\n'], []),
                           ([b'mnt_id:\t5\n'], [b'5 2 1:1 / /no-type\n'])):
            with self.assertRaisesRegex(ValueError, 'verify'):
                guards.check_mount(info, rows)

    def test_directory_descriptor_closes_on_rejection(self):
        streams = [io.BytesIO(b'mnt_id:\t42\n'), io.BytesIO(b'42 2 0:1 / /work rw - tmpfs tmpfs rw\n')]
        with patch('builtins.open', side_effect=streams) as reader, self.assertRaises(ValueError):
            guards.check_storage(self.path)
        fd = int(reader.call_args_list[0].args[0].split('/')[-1])
        with self.assertRaises(OSError):
            os.fstat(fd)
        self.assertTrue(all(stream.closed for stream in streams))

    def test_sidecar_bound_and_short_read(self):
        path = self.path / 'test.m3u'
        path.write_bytes(b'clip.mov\n')
        with path.open('rb') as f:
            src = Mock(fd=f.fileno(), before=(0, 0, 9))
            with patch.object(os, 'pread', side_effect=AssertionError('oversized file was read')):
                with self.assertRaisesRegex(ValueError, 'size'):
                    guards.read_sidecar(src, 8)
            self.assertEqual(guards.read_sidecar(src, 9), b'clip.mov\n')
            src.verify.assert_called_once()
            src.before = (0, 0, 10)
            with self.assertRaisesRegex(ValueError, 'Truncated'):
                guards.read_sidecar(src, 10)

    def test_static_review_does_not_execute_or_follow_links(self):
        src = self.path / 'tool'
        data = b'raise AssertionError("must never run")'
        src.write_bytes(data)
        pin = hashlib.sha256(data).hexdigest()
        self.assertTrue(audit.matches(src, pin))
        link = self.path / 'alias'
        link.symlink_to(src)
        self.assertFalse(audit.matches(link, pin))
        src.write_bytes(b'changed')
        self.assertFalse(audit.matches(src, pin))
        src.unlink()
        self.assertFalse(audit.matches(src, pin))


if __name__ == '__main__':
    unittest.main()
