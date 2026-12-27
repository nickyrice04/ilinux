"""Check private module setup and reversal in throwaway directories."""
import sys,shutil,unittest,tempfile,os
from pathlib import Path
from unittest.mock import patch
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import option
import build

class Setup(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.dest=root/'live'
        self.keep=root/'backup'
        self.dest.mkdir(mode=0o700)
        for name in [*build.PIN,option.WRAPPER]:
            path=build.SOURCE/name
            if name==option.WRAPPER and option.OLD.joinpath(name).exists():
                path=option.OLD/name
            shutil.copyfile(path,self.dest/name)
        self.original={k.name:k.read_bytes()for k in self.dest.iterdir()}
        group=patch.multiple(option,OLD=self.keep,DEST=self.dest)
        group.start()
        self.addCleanup(group.stop)
    def original_only(self):
        self.assertEqual(self.original,{k.name:k.read_bytes()for k in self.dest.iterdir()})
    def test_install_restore(self):
        for _ in range(2):
            option.manage('install')
            option.manage('check')
            with self.assertRaises(RuntimeError):option.manage('install')
            option.manage('remove')
            self.original_only()
    def test_new_path(self):
        victim=self.dest/'team.c'
        victim.symlink_to(self.dest/'missing')
        with self.assertRaises(RuntimeError):option.manage('install')
        self.assertTrue(victim.is_symlink())
        victim.unlink()
        self.original_only()
    def test_changed_api(self):
        path=self.dest/option.WRAPPER
        path.write_text('different')
        with self.assertRaises(RuntimeError):option.manage('install')
        self.assertEqual(path.read_text(),'different')
    def test_changed_receipt(self):
        option.manage('install')
        path=self.dest/'team.c'
        path.write_text('change after setup')
        with self.assertRaises(RuntimeError):option.manage('check')
        with self.assertRaises(RuntimeError):option.manage('remove')
        self.assertEqual(path.read_text(),'change after setup')
    def test_partial_install(self):
        original=option.publish
        def fail(p,*args,**kwargs):
            if p==self.dest/'team.so':raise OSError('simulated interruption')
            return original(p,*args,**kwargs)
        with patch.object(option,'publish',fail):
            with self.assertRaises(OSError):option.manage('install')
        self.original_only()
if __name__=='__main__':unittest.main()
