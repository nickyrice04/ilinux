"""File and version gates for the extension without loading MLX."""
import hashlib,unittest,sys,os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'qwen'))
import kernels
class Files(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.code=self.root/'module'
        self.code.write_bytes(b'public sample')
        self.code.chmod(0o500)
        self.target=hashlib.sha256(b'public sample').hexdigest()
    def test_drift(self):
        kernels.validate(self.code,self.target)
        self.code.chmod(0o600)
        self.code.write_bytes(b'public expire')
        with self.assertRaises(ValueError):kernels.validate(self.code,self.target)
    def test_wrong_permissions(self):
        self.code.chmod(0o660)
        with self.assertRaises(ValueError):kernels.validate(self.code,self.target)
    def test_link(self):
        shortcut=self.root/'redirect'
        shortcut.symlink_to(self.code)
        with self.assertRaises(ValueError):kernels.validate(shortcut,self.target)
    def test_stock_independent(self):
        with patch.object(kernels,'FILES',{self.code:self.target}),patch.object(kernels,'DLL',self.root/'absent'):
            with self.assertRaises(ValueError):kernels.check(False)
            kernels.check(True)
if __name__=='__main__':unittest.main()
