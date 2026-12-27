"""Small simulated remounts and identity failures. Never touches model or receipt."""
import json, os, sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'qwen'))
import verified as v

class Receipts(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.model=self.root/'model'
        self.model.mkdir()
        self.file=self.model/'tiny'
        self.file.write_bytes(b'four')
        self.file.chmod(0o400)
        self.manifest={'files':{'tiny':{'bytes':4}}}
        self.marker=self.root/'marker'
        self.marker.write_text(json.dumps(v.snapshot(self.model,self.manifest)))
        self.marker.chmod(0o600)
        mock=patch.multiple(v,MARKER=self.marker,MODEL=self.model,header=lambda:self.manifest)
        mock.start()
        self.addCleanup(mock.stop)
        v.check()
    def device(self,mixed=False):
        orig=Path.stat
        def renumber(p,*args,**kwargs):
            s=orig(p,*args,**kwargs)
            if p not in (self.file,self.model):return s
            names=('st_ino','st_size','st_ctime_ns','st_mtime_ns','st_nlink','st_mode','st_uid')
            return SimpleNamespace(st_dev=31 if p==self.model or not mixed else 32,
                                   **{k:getattr(s,k) for k in names})
        return patch.multiple(Path,stat=renumber,lstat=lambda p:renumber(p,follow_symlinks=False))
    def test_renumber(self):
        with self.device():v.check()
    def test_mixed_mount(self):
        with self.device(True),self.assertRaisesRegex(ValueError,'another device'):v.check()
    def test_filesystem_identity(self):
        old=os.statvfs(self.model).f_fsid
        with patch.object(os,'statvfs',return_value=SimpleNamespace(f_fsid=old+1)), \
             self.assertRaisesRegex(ValueError,'changed since audit'):v.check()
        with patch.object(os,'statvfs',side_effect=lambda p:SimpleNamespace(f_fsid=old+(p==self.model))),\
             self.assertRaisesRegex(ValueError,'unexpected model volume'):v.check()
    def test_same_size_substitution(self):
        other=self.root/'new'
        other.write_bytes(b'five')
        other.chmod(0o400)
        os.replace(other,self.file)
        with self.assertRaisesRegex(ValueError,'changed since audit'):v.check()
    def test_writable_or_extra(self):
        self.file.chmod(0o600)
        with self.assertRaisesRegex(ValueError,'incorrect file'):v.check()
        (self.model/'extra').touch()
        with self.assertRaisesRegex(ValueError,'file list changed'):v.check()
    def test_links(self):
        os.link(self.file,self.root/'twin')
        with self.assertRaisesRegex(ValueError,'incorrect file'):v.check()
        self.file.unlink()
        self.file.symlink_to(self.root/'twin')
        with self.assertRaisesRegex(ValueError,'incorrect file'):v.check()
    def test_bad_marker(self):
        self.marker.chmod(0o644)
        with self.assertRaisesRegex(ValueError,'bad audit'):v.check()
if __name__=='__main__':unittest.main()
