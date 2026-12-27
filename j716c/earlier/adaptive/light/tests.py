"""No hardware writes. Exercise the emitted policy and thermal code with private files."""
import os,json,sys,tempfile,types,unittest,time,fcntl
from pathlib import Path
from unittest.mock import patch,Mock
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from light import build,install
import test_policy
from response import tests as existing
files=build.assemble()
def module(src):
    out=types.ModuleType('private_simulation')
    exec(compile(src,'<simulated>','exec'),out.__dict__)
    return out
cpu=module(files[1])
prior=module(build.response.render())
test_policy.g=cpu
BaselineChecks=test_policy.Policy
BaseSimulations=test_policy.Sim

class Light(unittest.TestCase):
    def setUp(self):
        sim=test_policy.Sim()
        self.addCleanup(sim.doCleanups)
        sim.setUp()
        self.sim=sim
        self.d=d=sim.d
        paths=[d/f'policy{k}'for k in [0,6,12]]
        for p in paths:
            p.mkdir()
            (p/'scaling_min_freq').write_text('300000')
        sim.patch('POL',paths)
        for k in ('LIGHT_SWITCH','LIGHT_WAKE','LIGHT_RECEIPT'):
            sim.patch(k,d/k)
        (d/'power1_label').write_text('Total System Power')
        (d/'power1_input').write_text('12500000')
        cpu.LIGHT_SWITCH.write_text('5')
        cpu.LIGHT_WAKE.write_text('1')
        cpu.MODE.write_text('H')
        sim.work=1.18
        self.step=sim.step
        self.assertEqual(self.step(),2100)
        thermal=self.thermal=module(files[0])
        thermal.EY_RECEIPT=cpu.LIGHT_RECEIPT
        thermal.EY_POWER=cpu.AC
        thermal.EY_PANEL=cpu.PANEL
        thermal.EY_OWN=cpu.OWN
        thermal.EY_CONTROL=cpu.LIGHT_WAKE
        self.enterContext(patch.object(thermal.time,'clock_gettime',side_effect=lambda _:sim.t))
        self.addCleanup(thermal.ey_wake.close)
    def permit(self,temp=54):
        return self.thermal.ey_light(cpu.REQ,int(cpu.REQ.read_text()),cpu.POL,temp)//1000
    def activate(self,level=4608):
        for _ in range(4):
            if self.step()==level:return
        self.fail('no high request')
    def test_modes(self):
        self.activate()
        for word,clock in [(1,3240),(2,3696),(3,4044),(4,4308),(5,4608)]:
            cpu.LIGHT_SWITCH.write_text(str(word))
            self.assertEqual(self.step(),clock)
            self.assertEqual(self.permit(),clock)
        for v in ['0','','99','x','01']:
            cpu.LIGHT_SWITCH.write_text(v)
            self.assertEqual(self.step(),2964)
    def test_expiring_request(self):
        cpu.LIGHT_SWITCH.write_text('e')
        self.activate()
        os.utime(cpu.LIGHT_SWITCH,(time.time()-120,)*2)
        self.assertEqual(self.step(),2964)
    def test_disable(self):
        self.activate()
        cpu.LIGHT_WAKE.write_text('0')
        self.assertEqual(self.permit(),2100)
        self.assertEqual(self.step(),2964)
    def test_only_one(self):
        self.activate()
        self.sim.work=2.
        self.assertLessEqual(self.step(),2964)
        self.sim.work=16.
        self.assertEqual([self.step()for _ in range(4)],[2964,2964,2652,2652])
        self.sim.work=.2
        self.assertEqual([self.step()for _ in range(2)],[2652,2100])
    def test_expires(self):
        self.activate()
        self.sim.t+=.39
        self.assertEqual(self.permit(),2100)
        for _ in range(38):self.step()
        self.assertEqual(self.step(),2964)
        self.assertIsNone(self.sim.s.light.start)
    def test_power_draw(self):
        (self.d/'power1_input').write_text('25000000')
        for _ in range(4):self.assertLessEqual(self.step(),2964)
        (self.d/'power1_input').write_text('13500000')
        self.activate()
        (self.d/'power1_input').write_text('35000000')
        self.assertEqual(self.step(),2964)
    def test_no_meter(self):
        (self.d/'power1_label').write_text('unknown')
        for _ in range(5):self.assertLessEqual(self.step(),2964)
    def test_thermal_drop(self):
        self.activate()
        self.assertEqual(self.permit(66),2100)
        self.assertEqual(self.permit(None),2100)
        self.assertEqual(self.step(die_c=66),2964)
        self.assertEqual(self.step(die_c=72),2304)
        self.assertEqual(self.step(die_c=76),2100)
    def test_pinned(self):
        self.activate()
        (cpu.POL[1]/'scaling_min_freq').write_text('2652000')
        self.assertEqual(self.permit(),2100)
        self.assertEqual(self.step(),2964)
    def test_missing_receipt(self):
        self.activate()
        for raw in ['[4608000, 0, 0]','null','not a receipt']:
            cpu.LIGHT_RECEIPT.write_text(raw)
            self.assertEqual(self.permit(),2100)
        cpu.LIGHT_RECEIPT.unlink()
        self.assertEqual(self.permit(),2100)
    def test_ac(self):
        self.activate()
        cpu.AC.write_text('0')
        self.assertEqual(self.permit(),2100)
        self.assertEqual(self.step(),2100)
    def test_blanked(self):
        self.activate()
        cpu.PANEL.write_text('0')
        self.assertEqual(self.permit(),2100)
        self.assertEqual(self.step(),2100)
    def test_external(self):
        self.activate()
        cpu.REQ.write_text('4044000\n')
        self.assertEqual(self.permit(),4044)
        self.assertEqual(self.step(),4044)
        self.assertEqual(self.sim.status,'external control')
        cpu.restore()
        self.assertEqual(int(cpu.REQ.read_text()),4044000)
    def test_crash(self):
        self.activate()
        cpu.restore()
        self.assertEqual(int(cpu.REQ.read_bytes()),2100000)
        self.assertFalse(cpu.OWN.exists())
    def test_inhibit(self):
        self.activate()
        with cpu.HOLD.open('rb') as f:
            fcntl.flock(f,fcntl.LOCK_SH)
            self.assertEqual(self.step(),2100)
            self.assertEqual(self.sim.status,'inhibited')
    def test_same_thermal_logic(self):
        for key in ('decide','apply','fan_decide','read','restore_safe','initial_request','steps','release_fans'):
            self.assertEqual(getattr(prior,key).__code__,getattr(self.thermal,key).__code__)
        self.assertEqual(prior.FanAssist.step.__code__,self.thermal.FanAssist.step.__code__)
        self.assertEqual(prior.DEFAULTS,self.thermal.DEFAULTS)

class FullLoop(existing.Timing):
    def setUp(self):
        with patch.object(existing.build,'render',return_value=files[0].decode()):
            super().setUp()
        self.n['EY_RECEIPT']=self.n['REQUEST'].parent/'light-ok'
        for p in self.paths:(p/'scaling_min_freq').write_text('300000')
    def test_fresh_then_lost(self):
        n=self.n
        clock=time.clock_gettime
        entry=clock(time.CLOCK_BOOTTIME)
        def renew():
            n['EY_RECEIPT'].write_text(json.dumps([4608000,clock(time.CLOCK_BOOTTIME),entry]))
        def check_loop(*args):
            state=json.loads(n['STATE'].read_bytes())
            self.stamps.append((state['cap_khz'],state['requested_khz'],
                                [int((p/'scaling_max_freq').read_text()) for p in self.paths]))
            if len(self.stamps)==1:
                self.issue(4608000)
            elif len(self.stamps)>=27 or state['requested_khz']==2100000:
                raise existing.Stop()
            if state['cap_khz']==4608000:
                n['EY_RECEIPT'].write_text(json.dumps([4608000,entry-1,entry-1]))
            else:renew()
        n['ey_wake'].before_next=check_loop
        with self.assertRaises(existing.Stop):n['run']()
        self.assertEqual(self.stamps[0],(1992000,2100000,[1992000,1992000,1980000]))
        self.assertGreater(len(self.stamps),10)
        self.assertEqual(self.stamps[-2],(4608000,4608000,[4380000,4380000,4608000]))
        self.assertEqual(self.stamps[-1],self.stamps[0])
        self.assertTrue(all(i[0]<=i[1]for i in self.stamps))

class DrySetup(unittest.TestCase):
    def simulate(self,fail=None):
        m,_=install.setup()
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            m.STATE=d/'state'
            m.ENABLE=m.STATE/'level'
            m.TARGETS=tuple(d/f'target{i}' for i in range(4))
            m.layout=Mock()
            m.verified=Mock()
            m.stock=lambda:True
            m.restart_check=Mock(side_effect=[ValueError('mock failure'),None] if fail=='add' else None)
            with patch.object(os,'fchown',lambda *a:None):
                with self.assertRaises(RuntimeError):m.add(files[:-1])
                if fail=='add':
                    with self.assertRaises(ValueError):m.add(files)
                else:
                    m.add(files)
                    self.assertEqual(m.ENABLE.read_text(),'0')
                    self.assertEqual(tuple(p.read_bytes() for p in m.TARGETS),files)
                    if fail=='remove':
                        m.restart_check.side_effect=[ValueError('mock failure'),None]
                        with self.assertRaises(ValueError):m.remove()
                        self.assertEqual(tuple(p.read_bytes() for p in m.TARGETS),files)
                        self.assertEqual(m.ENABLE.read_text(),'0')
                        m.restart_check=Mock()
                    m.remove()
                self.assertFalse(list(d.iterdir()))
    def test_setup(self):self.simulate()
    def test_rollback(self):self.simulate('add')
    def test_failed_removal(self):self.simulate('remove')
if __name__=='__main__':unittest.main()
