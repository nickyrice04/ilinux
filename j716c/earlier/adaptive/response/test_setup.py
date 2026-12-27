"""Temporary paths, no hardware or service changes."""
import json,sys,tempfile,unittest,os
from pathlib import Path
from unittest.mock import patch
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import bootstrap as b, build

class Install(unittest.TestCase):
    def simulate(self,fail):
        self.assertNotEqual(os.getuid(),0)
        files=(build.render().encode(),build.smart().encode(),
               (D/'70-eyelinux-response.conf').read_bytes(),(D/'70-eyelinux-load.conf').read_bytes())
        attempts=[]
        def restart(enabled):
            attempts.append(enabled)
            if enabled and fail:raise RuntimeError('failed restart')
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            state,hot,cpu=root/'state',root/'hot',root/'cpu'
            targets=(root/'thermal.py',root/'cpu.py',hot/'a.conf',cpu/'b.conf')
            with patch.multiple(b,STATE=state,HOT=hot,CPU=cpu,TARGETS=targets,ENABLE=state/'active',
                                BASE=root,LIB=root,verified=lambda f:None,secure=lambda d:None,
                                stock=lambda:True,ctl=lambda *a:'',reload_check=restart), \
                 patch.object(os,'fchown',lambda a,c,d:None):
                with self.assertRaises(RuntimeError):b.install(files[:-1])
                if fail:
                    with self.assertRaisesRegex(RuntimeError,'failed restart'):b.install(files)
                else:
                    b.install(files)
                    self.assertEqual(b.ENABLE.read_bytes(),b'0')
                    self.assertEqual(tuple(f.read_bytes()for f in targets),files)
                    with self.assertRaises(RuntimeError):b.install(files)
                    b.remove()
                self.assertFalse(list(root.iterdir()))
                self.assertEqual(attempts,[True,False])
    def test_restart_failure(self):self.simulate(True)
    def test_install_remove(self):self.simulate(False)

if __name__=='__main__':unittest.main()
