"""Run the built CPU controller and simulate install/remove failures in private files."""
import sys,os,time,tempfile,unittest,ast
from pathlib import Path
from unittest.mock import patch,Mock
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import test_policy
from cadence import build,install
from light import tests as inherited
import control as c
files=build.assemble()
g=inherited.module(files[0])
old=inherited.module(build.original())
test_policy.g=inherited.cpu=g
Baseline=test_policy.Policy
Simulation=test_policy.Sim

class Previous(inherited.Light):
    def setUp(self):
        super().setUp()
        self.sim.patch('CADENCE',self.d/'active')
        g.CADENCE.write_bytes(b'0')

class Timing(unittest.TestCase):
    def setUp(self):
        prev=Previous()
        self.addCleanup(prev.doCleanups)
        prev.setUp()
        self.sim=prev.sim
        self.step=prev.step
        self.d=prev.d
        self.permit=prev.permit
        g.LIGHT_SWITCH.write_bytes(b'2')
        g.CADENCE.write_bytes(b'1')
    def work(self,b,t):
        self.sim.patch('utilization',lambda a,x:(b,t))
    def test_gates_unchanged(self):
        def signature(src):
            return {q.name:ast.dump(q) for q in ast.walk(ast.parse(src)) if isinstance(q,ast.FunctionDef)}
        a,b=signature(build.original()),signature(files[0])
        for fn in ('restore','balanced','request','change','health','light_budget','write','mode',
                   'platform','tick','normal','set','choose','service','light_control','release'):
            self.assertEqual(a[fn],b[fn])
        self.assertEqual(g.ADMITTED,old.ADMITTED)
        self.assertEqual(g.MODES,old.MODES)
    def test_initial(self):
        self.assertEqual(self.step(),2304)
        self.assertFalse(g.LIGHT_RECEIPT.exists())
        self.assertEqual(self.step(),3696)
        self.assertEqual(self.permit(),3696)
        self.sim.work=0.
        self.assertEqual(self.step(),2964)
        self.assertEqual(self.step(),2100)
    def test_light_switch_needs_two_samples(self):
        self.work(1.1,.70)
        self.assertEqual([self.step()for _ in range(5)],[2304,2964,2964,2964,2964])
        self.assertFalse(g.LIGHT_RECEIPT.exists())
        self.work(1.08,.88)
        self.assertEqual([self.step(),self.step()],[2964,3696])
    def test_idle(self):
        for b,t in ((.1,.05),(.84,.76),(.9,.6),(1.6,.45)):
            self.work(b,t)
            self.assertEqual([self.step()for _ in range(5)],[2100]*5)
    def test_one_sample(self):
        self.work(1.2,.92)
        self.assertEqual(self.step(),2304)
        self.work(.1,.1)
        self.assertEqual(self.step(),2100)
    def test_short(self):
        g.CADENCE.write_bytes(b'2')
        self.assertEqual(self.step(),2304)
        self.assertEqual(self.step(),3696)
        self.assertEqual([self.step()for _ in range(10)],[3696]*10)
        self.assertEqual(self.step(),2964)
        self.assertIsNone(self.sim.s.light.start)
        self.assertEqual([self.step()for _ in range(19)],[2964]*19)
        self.assertIn(3696,[self.step(),self.step()])
    def test_unexpected_ack(self):
        self.assertEqual(self.step(),2304)
        self.assertEqual(self.step(),3696)
        for _ in range(14):self.step()
        self.assertEqual(self.step(requested_khz=2100000),2100)
        self.assertEqual(self.sim.status,'telemetry unavailable')
        for _ in range(23):self.assertEqual(self.step(),2100)
    def test_energy(self):
        self.work(1.2,.72)
        (self.d/'power1_input').write_text('24000000')
        self.assertEqual(self.step(),2100)
        (self.d/'power1_input').write_text('22000000')
        self.assertEqual(self.step(die_c=60),2100)
        (self.d/'temp').write_text('60000')
        self.assertEqual(self.step(),2100)
        (self.d/'temp').write_text('53000')
        (g.POL[2]/'scaling_min_freq').write_text('1992000')
        self.assertEqual(self.step(),2100)
        (g.POL[2]/'scaling_min_freq').write_text('300000')
        g.LIGHT_WAKE.write_bytes(b'0')
        self.assertEqual(self.step(),2100)
        g.LIGHT_WAKE.write_bytes(b'1')
        self.assertEqual(self.step(),2304)
    def test_reject_invalid_early_level(self):
        for choice in (b'1',b'2'):
            g.CADENCE.write_bytes(choice)
            for key in (b'3',b'4',b'5',b'e'):
                g.LIGHT_SWITCH.write_bytes(key)
                for _ in range(3):self.assertLessEqual(self.step(),2964)
        self.assertFalse(g.LIGHT_RECEIPT.exists())
    def test_selection(self):
        with patch.object(c,'TIMING',g.CADENCE),patch.object(c,'WAKE',g.LIGHT_WAKE),patch.object(c,'SINGLE',g.LIGHT_SWITCH):
            for name in c.TIMINGS:
                for temp in (True,False):
                    c.set_timing(name,temporary=temp)
                    self.assertEqual(c.timing(),name)
                    self.assertEqual(int(g.cadence()),c.TIMINGS.index(name))
            with self.assertRaises(RuntimeError):c.set_single(4044)
            g.LIGHT_SWITCH.write_bytes(b'4')
            with self.assertRaises(RuntimeError):c.set_timing('short')
            c.set_timing('standard')
            self.assertEqual(g.cadence(),b'0')
            g.CADENCE.write_bytes(b'13')
            with self.assertRaises(RuntimeError):c.set_timing('standard')
            with self.assertRaises(RuntimeError):c.timing()
    def test_fault(self):
        g.CADENCE.write_bytes(b'3')
        self.assertEqual(self.step(),2100)
        self.assertEqual(self.sim.status,'telemetry unavailable')
    def test_stale(self):
        self.assertEqual(self.step(t=time.time()-3),2100)
        self.assertEqual(self.sim.status,'telemetry unavailable')
    def test_battery(self):
        g.AC.write_bytes(b'0')
        for _ in range(5):self.assertEqual(self.step(),2100)
    def test_panel(self):
        g.PANEL.write_bytes(b'0')
        for _ in range(5):self.assertEqual(self.step(),2100)
    def test_unbalanced(self):
        self.sim.patch('balanced',lambda:False)
        self.sim.s.next_profile=0
        for _ in range(5):self.assertEqual(self.step(),2100)
    def test_inhibitor(self):
        fd=os.open(g.HOLD,os.O_RDONLY)
        self.addCleanup(os.close,fd)
        g.fcntl.flock(fd,g.fcntl.LOCK_EX|g.fcntl.LOCK_NB)
        for _ in range(5):self.assertEqual(self.step(),2100)
    def test_override(self):
        self.assertEqual(self.step(),2304)
        g.REQ.write_text('2000000\n')
        self.assertEqual(self.step(),2000)
        self.assertEqual(self.sim.status,'external control')
    def test_parallel(self):
        self.sim.work=18.
        for setting in (b'1',b'2'):
            g.CADENCE.write_bytes(setting)
            self.assertEqual([self.step()for _ in range(3)],[2964,2964,2652])
            self.assertEqual([self.step()for _ in range(3)],[2652]*3)
            self.sim.work=.1
            for _ in range(12):self.step()
            self.assertEqual(self.step(),2100)
            self.sim.work=18.
    def test_expiring(self):
        g.CADENCE.write_bytes(b'a')
        self.assertEqual(g.cadence(),b'1')
        g.CADENCE.write_bytes(b'b')
        self.assertEqual(g.cadence(),b'2')
        for delay in (-120.,5.):
            t=time.time()+delay
            os.utime(g.CADENCE,(t,t))
            self.assertEqual(g.cadence(),b'0')

class Install(unittest.TestCase):
    def transaction(self,fail=None):
        ns,_=install.setup()
        with tempfile.TemporaryDirectory()as tmp:
            d=Path(tmp)
            ns.STATE=d/'switch'
            ns.ENABLE=ns.STATE/'active'
            ns.TARGETS=(d/'requester',d/'unit')
            ns.layout=Mock()
            ns.verified=Mock()
            ns.stock=lambda:True
            ns.ctl=Mock(return_value='2025')
            ns.restart_check=Mock()
            with patch.object(os,'fchown',lambda *a:None):
                with self.assertRaises(RuntimeError):ns.add(files[:-1])
                if fail=='add':
                    ns.restart_check.side_effect=[RuntimeError('restart failure'),None]
                    with self.assertRaises(RuntimeError):ns.add(files)
                    self.assertEqual(ns.restart_check.call_count,2)
                else:
                    ns.add(files)
                    self.assertEqual(ns.ENABLE.read_bytes(),b'0')
                    self.assertEqual(tuple(k.read_bytes() for k in ns.TARGETS),files)
                    if fail=='remove':
                        ns.restart_check.side_effect=[RuntimeError('removal failure'),None]
                        with self.assertRaises(RuntimeError):ns.remove()
                        self.assertEqual(tuple(k.read_bytes() for k in ns.TARGETS),files)
                        self.assertEqual(ns.ENABLE.read_bytes(),b'0')
                        ns.restart_check=Mock()
                    ns.remove()
            self.assertFalse(list(d.iterdir()))
    def test_both(self):self.transaction()
    def test_unwind(self):self.transaction('add')
    def test_remove_failure(self):self.transaction('remove')
if __name__=='__main__':unittest.main()
