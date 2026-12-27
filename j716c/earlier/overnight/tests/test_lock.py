import fcntl
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'reuse'))
from session_lock import acquire


class SessionLock(unittest.TestCase):
    def test_fresh_login_and_reuse(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'lock'
            with acquire(path) as owner:
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
                self.assertFalse(os.get_inheritable(owner.fileno()))
                with self.assertRaisesRegex(RuntimeError, 'active'):
                    acquire(path)
                with path.open('rb') as other, self.assertRaises(BlockingIOError):
                    fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                ino = path.stat().st_ino
            with acquire(path):
                self.assertEqual(ino, path.stat().st_ino)

    def test_wrong_file_types(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            real = folder/'real'
            real.write_bytes(b'intact')
            path = folder/'lock'
            path.symlink_to(real)
            with self.assertRaises(OSError): acquire(path)
            path.unlink()
            os.mkfifo(path)
            with self.assertRaises(RuntimeError): acquire(path)
            path.unlink()
            path.hardlink_to(real)
            with self.assertRaises(RuntimeError): acquire(path)
            self.assertEqual(real.read_bytes(), b'intact')


if __name__=='__main__': unittest.main()
