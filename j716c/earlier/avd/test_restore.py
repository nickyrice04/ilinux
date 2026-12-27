"""Offline fake sysfs. Never writes to any real parameters."""
from pathlib import Path
import tempfile, unittest
from unittest.mock import patch
import importlib.util
spec=importlib.util.spec_from_file_location('helper',Path(__file__).with_name('bind.py'))
b=importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
blob=(Path.home()/'eyelinux/build/eyelinux/private-rr6ft7x6/avd-fw-v5-t2.bin').read_bytes()
class Restore(unittest.TestCase):
    def setUp(self):
        self.ctx=tempfile.TemporaryDirectory()
        self.addCleanup(self.ctx.cleanup)
        self.root=Path(self.ctx.name)
        b.ref=self.root/'ref'
        b.ref.write_text('0')
        b.param=self.root/'path'
        b.param.write_bytes(b'\n')
        b.drv=self.root/'avd'
        b.drv.mkdir()
        b.link=self.root/'link'
        self.fail=False
        tmp=tempfile.TemporaryDirectory
        for p in (patch.object(b,'write',self.fake),patch.object(b.time,'sleep',lambda n: None),
                  patch.object(b.tempfile,'TemporaryDirectory',lambda **k:tmp(dir=self.root))):
            p.start();self.addCleanup(p.stop)
    def fake(self,path,data):
        if path==b.param:
            path.write_bytes(data.rstrip(b'\0')+b'\n')
        elif path==b.drv/'bind':
            self.folder=Path(b.param.read_text().strip())
            self.assertEqual((self.folder/'apple'/b.file).read_bytes(),blob)
            if self.fail: raise OSError("simulated")
            b.link.symlink_to(b.drv)
        elif path==b.drv/'unbind': b.link.unlink()
        else: self.fail('unknown write')
    def test_failure(self):
        self.fail=True
        with self.assertRaises(OSError):b.stage(blob)
        self.assertEqual(b.param.read_bytes(),b'\n')
        self.assertFalse(self.folder.exists())
    def test_busy(self):
        b.stage(blob)
        self.assertEqual(b.param.read_bytes(),b'\n')
        self.assertFalse(self.folder.exists())
        b.ref.write_text('1')
        with self.assertRaises(RuntimeError): b.release()
        self.assertTrue(b.link.exists())
        b.ref.write_text('0')
        b.release()
        self.assertFalse(b.link.exists())
    def test_check(self):
        with self.assertRaises(RuntimeError): b.stage(b'')
        b.param.write_bytes(b'/custom\n')
        with self.assertRaises(RuntimeError): b.stage(blob)
        self.assertEqual(b.param.read_bytes(),b'/custom\n')
if __name__=='__main__':unittest.main()
