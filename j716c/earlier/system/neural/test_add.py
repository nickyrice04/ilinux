"""Offline controls for the exact add128 package. Every write goes to a disposable directory."""
from pathlib import Path
import ast,json,os,shutil,struct,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_add as a
import example as e

def comparator():
    path=a.sdk().pinned('ane-run.py')
    defs=[n for n in ast.parse(a.data(path)).body if isinstance(n,ast.FunctionDef) and
          n.name in ('ulp_key','compare')]
    env={'struct':struct}
    exec(compile(ast.Module(body=defs,type_ignores=[]),'compare','exec'),env)
    return env['compare']

class Program(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(dir=a.BASE)
        self.addCleanup(t.cleanup)
        self.p=Path(t.name)
        for name in a.FILES:
            (self.p/name).write_bytes(a.data(a.PKG/name))
    def test_real(self):
        self.assertEqual(a.verify(self.p)['buffer_ids'],dict(in0=5,in1=6,y=4))
        self.assertEqual(a.verify(),a.verify(self.p))
    def test_pin(self):
        for n in a.FILES:
            p=self.p/n
            orig=p.read_bytes()
            for i in (0,len(orig)//2,len(orig)-1):
                with self.subTest(name=n,i=i):
                    p.write_bytes(orig[:i]+bytes([orig[i]^1])+orig[i+1:])
                    with self.assertRaises(ValueError):a.verify(self.p)
            p.write_bytes(orig)
    def test_not_self_signed(self):
        p=self.p/'program.hwx'
        raw=p.read_bytes()+b'\0'*4
        p.write_bytes(raw)
        m=json.loads(a.manifest())
        m['hwx_sha256']=e.hashof(raw)
        (self.p/'manifest.json').write_text(json.dumps(m))
        with self.assertRaises(ValueError):a.verify(self.p)
    def test_case_length(self):
        for n in a.FILES[2:5]:
            f=self.p/n
            raw=f.read_bytes()
            for n1 in (0,1,2,3,128,255,257,512):
                f.write_bytes((raw+raw)[:n1])
                with self.assertRaises(ValueError):a.verify(self.p)
            f.write_bytes(raw)
    def test_extra(self):
        (self.p/'flag').touch()
        with self.assertRaises(ValueError):a.verify(self.p)
    def test_symlink(self):
        p=self.p/'expected.bin'
        p.unlink();p.symlink_to(a.PKG/'expected.bin')
        with self.assertRaises(ValueError):a.verify(self.p)
    def test_link(self):
        x=self.p.parent/(self.p.name+'-link')
        os.link(self.p/'expected.bin',x)
        self.addCleanup(x.unlink)
        with self.assertRaises(ValueError):a.verify(self.p)
    def test_group_write(self):
        (self.p/'a.bin').chmod(0o620)
        with self.assertRaises(ValueError):a.verify(self.p)
    def test_not_a_directory_link(self):
        x=self.p.parent/(self.p.name+'-link')
        x.symlink_to(self.p)
        self.addCleanup(x.unlink)
        with self.assertRaises(ValueError):a.verify(x)
    def test_why_an_independent_check(self):
        comp=comparator()
        c=e.values()[2]
        self.assertEqual(comp(c,c),(128,128,0))
        for broken in (b'\xff'*256,c[:1]):
            (self.p/'expected.bin').write_bytes(broken)
            # The original validator checks only that case files exist and are nonempty.
            self.assertEqual(a.sdk().validate_package(self.p)['cases'],1)
            self.assertEqual(comp(c,broken),(0,0,0))
            with self.assertRaises(ValueError):a.verify(self.p)
    def test_bad_lanes(self):
        b=e.values()[2]
        for x in (b'\0\0',b'\xff\xff',b'\0|',b'\1|',b'\0\x80'):
            with self.assertRaises(ValueError):a.check_values(*e.values()[:2],x+b[2:])
        bad=bytes([b[0]^1])+b[1:]
        self.assertNotEqual(comparator()(bad,b),(128,128,0))
    def test_graph(self):
        self.assertEqual(e.hashof(e.addition()),'2c424727594062841e5a9634219690573accf816312bc302fdd3f85f69c75ed2')
        self.assertEqual(e.u(128),b'\x80\1')
        for n in (-1,1<<63,True):
            with self.assertRaises(ValueError):e.u(n)
    def test_unchanged(self):
        with self.assertRaises(ValueError):a.prepare(a.PKG)
        self.assertEqual(a.verify()['tasks'],1)
    def test_every_lane(self):
        comp=comparator()
        for seed in range(23):
            x,y,z=e.values(seed)
            a.check_values(x,y,z)
            self.assertEqual(comp(z,z),(128,128,0))
            for i in range(0,256,2):
                bad=z[:i]+bytes([z[i]^1])+z[i+1:]
                self.assertEqual(comp(bad,z),(127,128,1))
    def test_only_one_future_case(self):
        q=a.sdk()
        for n in (1,20):
            argv=q.ane_run_argv(a.PKG,n)
            self.assertEqual(argv[argv.index('--runs')+1],str(n))
            self.assertEqual(argv[argv.index('--max-ulp')+1],'0')
            self.assertEqual(argv.count('--case'),1)
if __name__=='__main__':unittest.main()
