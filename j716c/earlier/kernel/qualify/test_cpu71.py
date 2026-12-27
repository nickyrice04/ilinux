"""Exercise the emitted policies using files in a temporary directory only."""
from pathlib import Path
import os, sys, json, time, types, stat, unittest, tempfile, ast, subprocess, fcntl
from unittest.mock import patch, Mock
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/'adaptive')]
import cpu71 as c
import guard71 as g
import test_policy

def compiled(code):
    obj=types.ModuleType('simulation')
    exec(compile(code,'<controller-under-test>','exec'),obj.__dict__)
    return obj

payload=c.assemble()
cpu=compiled(payload[c.BIN/'request.py'])
thermal=compiled(payload[c.BIN/'thermal.py'])
test_policy.g=cpu
Policy=test_policy.Policy

class Layout(unittest.TestCase):
    def test_units(self):
        with tempfile.TemporaryDirectory() as td:
            dest=Path(td)
            unit=dest/g.CANDIDATE
            unit.write_bytes(payload[c.UNIT])
            base=dest/g.DM
            base.write_bytes((c.UNITS/g.DM).read_bytes()+b'\n'+b'\n'.join(p.read_bytes() for p in c.BASE_DROPS
                if p.parent.name==g.DM+'.d')+b'\n'+payload[c.DROP])
            subprocess.run(['/usr/bin/systemd-analyze','verify',unit,base],check=True,timeout=20)
            dirs=[dest/k for k in ('norm','early','late')]
            for p in dirs:p.mkdir()
            subprocess.run(['/usr/lib/systemd/system-generators/systemd-debug-generator',*dirs],check=True,
                env={'SYSTEMD_PROC_CMDLINE':g.MASK,'PATH':'/usr/bin'},timeout=10)
            self.assertEqual([(p.name,os.readlink(p)) for p in dirs[1].iterdir()],[(g.REQUESTER,'/dev/null')])
            self.assertNotIn('WantedBy=',unit.read_text())
            self.assertIn('ExecStopPost=/usr/local/lib/ilinux/thermald --restore-safe',base.read_text())
    def test_guards(self):
        for obj in (cpu,thermal):
            self.assertFalse(obj.confirmed_trial71())
            vals={str(g.MEASURE):''.join(f"stage2 off {k} unsigned {v}\n" for k,v in g.IMAGES[g.NEW].items()),
                  '/proc/cmdline':g.MASK}
            with patch('os.uname',return_value=types.SimpleNamespace(release=g.NEW)), \
                 patch.object(Path,'read_text',lambda s:vals[str(s)]), \
                 patch.object(Path,'read_bytes',return_value=g.TRIAL.encode()+b'\0'):
                self.assertTrue(obj.confirmed_trial71())
                vals['/proc/cmdline']=''
                self.assertFalse(obj.confirmed_trial71())
                vals['/proc/cmdline']=g.MASK
                vals[str(g.MEASURE)]=vals[str(g.MEASURE)].replace('esp-kernel','other')
                self.assertFalse(obj.confirmed_trial71())
        with patch.object(os,'execv') as change:
            thermal.ey_original()
            self.assertEqual(change.call_args.args[0],str(c.VENDOR))
    def test_unchanged(self):
        def functions(buf):
            return {fn.name:ast.dump(fn) for fn in ast.walk(ast.parse(buf)) if isinstance(fn,ast.FunctionDef)}
        for old,new,expected in [(c.CPU_SOURCE,c.BIN/'request.py',{'mode','platform','write','set','evaluate','limit'}),
                                 (c.HOT_SOURCE,c.BIN/'thermal.py',{'ey_original','ey_light'})]:
            a,b=functions(old.read_bytes()),functions(payload[new])
            self.assertEqual({name for name in a if a[name]!=b[name]},expected)
            self.assertEqual(set(b)-set(a),{'confirmed_trial71'})

class Sim(unittest.TestCase):
    def setUp(self):
        d=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(cpu,'MASTER',d/'mode'))
        cpu.MASTER.write_bytes(b'H')
        s=self.sim=test_policy.Sim()
        self.addCleanup(s.doCleanups)
        s.setUp()
        self.step=s.step
        s.patch('POL',tuple(d/f'policy{i}' for i in range(3)))
        for i,p in enumerate(cpu.POL):
            p.mkdir()
            (p/'scaling_min_freq').write_text('300000')
            (p/'scaling_max_freq').write_text(str(g.STOCK[i]))
            (p/'scaling_available_frequencies').write_text(' '.join(str(k*1000) for k in (g.M if i<2 else g.P)))
        for item in ('LIGHT_SWITCH','LIGHT_RECEIPT','LIGHT_WAKE','CADENCE'):
            s.patch(item,d/item)
        (s.d/'power1_label').write_text('Total System Power')
        (s.d/'power1_input').write_text('12500000')
        cpu.LIGHT_SWITCH.write_bytes(b'2')
        cpu.LIGHT_WAKE.write_bytes(b'1')
        cpu.CADENCE.write_bytes(b'2')
        cpu.MODE.write_bytes(b'H')
        s.work=1.1
        s.patch('pinned',lambda:False)
        for k,v in {'EY_RECEIPT':cpu.LIGHT_RECEIPT,'EY_POWER':cpu.AC,'EY_PANEL':cpu.PANEL,
                    'EY_OWN':cpu.OWN,'EY_CONTROL':cpu.LIGHT_WAKE}.items():
            self.enterContext(patch.object(thermal,k,v))
        self.enterContext(patch.object(thermal.time,'clock_gettime',side_effect=lambda _:s.t))
        self.assertEqual(self.step(),2100)
    def start(self):
        self.assertEqual(self.step(),2304)
        self.assertEqual(self.step(),3696)
        self.assertTrue(cpu.OWN.is_file())
    def permit(self):
        return thermal.ey_light(cpu.REQ,int(cpu.REQ.read_bytes()),cpu.POL,54)
    def test_limit(self):
        self.start()
        self.assertEqual(self.permit(),3696000)
        self.sim.t+=.36
        self.assertEqual(self.permit(),2100000)
        self.sim.t+=1.35
        self.assertEqual(self.step(),2100)
    def test_expiry(self):
        self.start()
        for _ in range(10): self.assertLessEqual(self.step(),3696)
        self.assertLessEqual(self.step(),2964)
    def test_wrong_cap(self):
        for level in (b'3',b'4',b'5',b'e'):
            cpu.LIGHT_SWITCH.write_bytes(level)
            self.assertLessEqual(self.step(),2964)
        with self.assertRaises(RuntimeError):cpu.write(self.sim.fd,cpu.request(self.sim.fd),4044)
    def test_ac(self):
        self.start()
        cpu.AC.write_text('0')
        self.assertEqual(self.permit(),2100000)
        self.assertEqual(self.step(),2100)
        self.assertFalse(cpu.OWN.exists())
    def test_panel(self):
        self.start()
        cpu.PANEL.write_text('0')
        self.assertEqual(self.permit(),2100000)
        self.assertEqual(self.step(),2100)
    def test_busy(self):
        self.sim.work=15
        out=[self.step() for _ in range(12)]
        self.assertEqual(max(out),2964)
        thermal.apply(cpu.POL,2964000)
        self.assertEqual([int((p/'scaling_max_freq').read_text()) for p in cpu.POL],[2964000,2964000,2880000])
        self.sim.work=0
        self.assertEqual([self.step() for _ in range(8)][-1],2100)
        thermal.apply(cpu.POL,2100000)
        self.assertEqual([int((p/'scaling_max_freq').read_text()) for p in cpu.POL],list(g.STOCK))
    def test_gone_sensor(self):
        self.start()
        (self.sim.d/'temp').unlink()
        self.assertEqual(self.step(),2100)
    def test_stale(self):
        self.start()
        self.assertEqual(self.step(t=time.time()-4),2100)
    def test_thermal(self):
        self.start()
        self.assertEqual(self.step(die_c=78),2100)
    def test_master(self):
        self.start()
        cpu.MASTER.write_bytes(b'S')
        self.assertEqual(self.step(),2100)
    def test_fans(self):
        self.start()
        self.assertEqual(self.step(fan_assist=dict(status='active',engaged=True)),2100)
    def test_restore(self):
        self.start()
        cpu.restore()
        self.assertEqual(int(cpu.REQ.read_text()),2100000)
        self.assertFalse(cpu.OWN.exists())
    def test_killed_mid_write(self):
        prev=cpu.request(self.sim.fd)
        cpu.atomic(cpu.OWN,json.dumps({'from':prev,'pending':2964000}))
        cpu.write(self.sim.fd,prev,2964)
        cpu.restore()
        self.assertEqual(int(cpu.REQ.read_text()),2100000)
    def test_preserve_owner(self):
        self.start()
        cpu.REQ.write_text('2652000\n')
        cpu.restore()
        self.assertEqual(int(cpu.REQ.read_text()),2652000)
    def test_lease(self):
        cpu.MODE.write_bytes(b'h')
        self.assertEqual(cpu.mode()[0],b'H')
        for shift in [-33,15]:
            stamp=time.time()+shift
            os.utime(cpu.MODE,(stamp,stamp))
            self.assertEqual(cpu.mode()[0],b'S')
    def test_inference(self):
        self.start()
        with cpu.HOLD.open('rb') as locked:
            fcntl.flock(locked,fcntl.LOCK_EX)
            self.assertEqual(self.step(),2100)
            self.assertEqual(self.sim.status,'inhibited')

if __name__=='__main__':
    unittest.main()
