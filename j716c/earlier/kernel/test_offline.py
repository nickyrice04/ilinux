"""Negative tests with local inputs. No power, EFI, service or profile writes."""
from pathlib import Path
from unittest.mock import patch
import os, sys, unittest, types
sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare as p
import preflight as pf
import compare

class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p.read(p.OUT/'manifest.json',pf.MANIFEST)
        cls.m,cls.f,_=p.tools()
        cls.ref=(p.OUT/'fallback/aurora/v10'/p.TREE).read_bytes()
        cls.candidate=(p.OUT/p.SLOT/p.TREE).read_bytes()
        cls.source=(p.OUT/'root'/p.MODULES/p.NEW/p.DTB).read_bytes()

    def test_tree(self):
        output,report=p.board(self.m,self.f,self.source,self.ref)
        self.assertEqual(self.candidate,output)
        self.assertEqual(report['power_channels_added'],76)
        with self.assertRaises(ValueError):p.board(self.m,self.f,self.source[:-1],self.ref)

    def test_sd(self):
        current=self.m.Tree(self.f,self.candidate)
        node=current.nodes[self.m.PCIE0+'/pci@1,0']
        node.props['reset-gpios']=node.props['reset-gpios'][:-4]+self.m.u32s(0)
        with self.assertRaises(ValueError):p.sd_equivalent(self.m,self.m.Tree(self.f,self.ref),current)

    def test_gpu(self):
        current=self.m.Tree(self.f,self.candidate)
        gpu,=[k for k in self.m.LOADER_ENABLED if '/gpu@' in k]
        props=current.nodes[gpu].props
        props['apple,cs-opp']=props['apple,afr-opp']
        with self.assertRaises(ValueError):p.gpu_shape(self.m,current)

    def test_loader(self):
        pf.test()
        pf.local_files()
        blob=(pf.LOCAL/pf.STAGE).read_bytes()
        trial=(pf.LOCAL/pf.NEXT).read_bytes()
        self.assertEqual(p.digest(trial),compare.TRIAL_PIN)
        self.assertEqual(blob[:pf.CHUNK],trial[:pf.CHUNK])
        self.assertEqual(blob,trial.replace(pf.paths(p.SLOT),pf.paths(pf.OLD)))
        for bad in [blob[:-1],trial,b'X'+blob[1:]]:
            with self.assertRaises(ValueError):pf.derive(bad)

    def test_cpu_guards(self):
        # Never call service(), restore(), or main(). Intercept any attempt to exec.
        thermal=p.load(Path('/usr/local/lib/eyelinux-thermal-light.py'),
                       '4d125f5dad58f0854607dac3d1f59acdfcdeafa468b01efc0625041530fbecae')
        cpu=p.load(Path('/usr/local/lib/eyelinux-cpu-cadence.py'),
                   'd55eb09cd1b627722d47ac4661cdbdd9ec0808d06fe723424066dc094ff0b2f3')
        p.read(thermal.EY_VENDOR,thermal.EY_HASH)
        with patch.object(os,'execv') as change:
            thermal.ey_original()
            change.assert_not_called()
            with patch.object(os,'uname',return_value=types.SimpleNamespace(release=p.NEW)):
                thermal.ey_original()
                self.assertEqual(change.call_args.args[0],str(thermal.EY_VENDOR))
                with self.assertRaisesRegex(RuntimeError,'different board or kernel'):cpu.platform()

    def test_vulkan_selection(self):
        import runpy
        driver=runpy.run_path(str(p.HERE.parent/'qwen/driver_choice.py'))
        self.assertTrue(driver['selected']())
        with patch.object(os,'uname',return_value=types.SimpleNamespace(release=p.NEW)):
            self.assertFalse(driver['selected']())
            env={}
            driver['configure'](env)
            self.assertEqual(env['VK_DRIVER_FILES'],compare.HOST_ICD)

if __name__=='__main__':unittest.main()
