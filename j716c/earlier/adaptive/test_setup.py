"""Exercise install and rollback with no privileges and no real systemctl calls."""
from pathlib import Path
import os, sys, tempfile, json, unittest, types
from unittest.mock import patch

D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import bootstrap as b
import install

class DryRun(unittest.TestCase):
    def test_removal_order(self):
        with tempfile.TemporaryDirectory() as folder:
            paths=[Path(folder)/str(i) for i in range(2)]
            with patch.object(install,'ADDONS',paths):
                install.check_order('remove')
                for path in paths:
                    path.symlink_to('missing')
                    with self.assertRaisesRegex(SystemExit,'response option first'):
                        install.check_order('remove')
                    install.check_order('check')
                    path.unlink()

    def exercise(self, fail):
        self.assertNotEqual(os.getuid(),0)
        install.source('--install')
        files = tuple((D/name).read_bytes() for name in ('governor.py','eyelinux-cpu.service'))
        def fake(*args,strict=True):
            if args[0]=='start': b.STATUS.write_text(json.dumps(dict(state='stock selected')))
            if args[0]==fail and strict: raise ValueError('simulated startup failure')
            return types.SimpleNamespace(returncode=1)
        with tempfile.TemporaryDirectory() as folder:
            t=Path(folder)
            r=t/'config'
            with patch.multiple(b,CONFIG=r,UNIT=t/'service',SERVICE=t/'lib.py',STATUS=t/'status',
                                MODE=r/'mode',INHIBIT=r/'inhibit',system=fake,verify=lambda:None,stock=lambda:True), \
                 patch.object(os,'fchown',lambda a,c,d:None):
                if fail:
                    with self.assertRaises(ValueError): b.install(files)
                else:
                    b.install(files)
                    self.assertEqual(b.MODE.read_bytes(),b'S')
                    self.assertEqual(b.SERVICE.read_bytes(),files[0])
                    self.assertEqual(b.UNIT.read_bytes(),files[1])
                    with self.assertRaises(RuntimeError): b.install(files)
                    b.remove()
                self.assertFalse(any(x.name!='status' for x in t.iterdir()))
    def test_rollback(self):
        for point in ['daemon-reload','start','restart','enable','is-enabled']:self.exercise(point)
    def test_normal(self):
        self.exercise('')
if __name__=='__main__':unittest.main()
