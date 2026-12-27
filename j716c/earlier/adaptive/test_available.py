"""Check the one-time installer can wait for a trial without touching real policy."""
import contextlib,io,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from light import install

class InstallerWait(unittest.TestCase):
    def setUp(self):
        self.events=[]
        self.attempts=0
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(patch.object(install.time,'sleep'))
    @contextlib.contextmanager
    def lock(self):
        self.attempts+=1
        if self.attempts<3:raise BlockingIOError
        self.events.append('lock')
        try:yield
        finally:self.events.append('unlock')
    def test_wait_then_release(self):
        with install.available(self.lock):self.events.append('held')
        self.assertEqual(self.events,['lock','held','unlock'])
        self.assertEqual(self.attempts,3)
    def test_timeout_before_change(self):
        with self.assertRaisesRegex(RuntimeError,'No changes made'):
            with install.available(self.lock,0):self.fail()
        self.assertEqual(self.events,[])
    def test_body_exception_never_retried(self):
        with self.assertRaises(BlockingIOError):
            with install.available(self.lock):raise BlockingIOError
        self.assertEqual(self.events,['lock','unlock'])
        self.assertEqual(self.attempts,3)
    def test_cancel(self):
        with self.assertRaises(KeyboardInterrupt):
            with install.available(self.lock):raise KeyboardInterrupt
        self.assertEqual(self.events,['lock','unlock'])
if __name__=='__main__':unittest.main()
