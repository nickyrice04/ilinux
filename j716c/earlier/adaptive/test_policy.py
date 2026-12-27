"""Offline policy, stewardship and failure-path tests. All writes go to a temporary folder."""
from pathlib import Path
import fcntl, os, json, sys, unittest, tempfile, time
from unittest import mock
sys.path.insert(0,str(Path(__file__).resolve().parent))
import governor as g

class Policy(unittest.TestCase):
    def test_short_noise(self):
        p = g.Demand()
        for n in range(100):
            self.assertEqual(p.choose(b'A',4 if n%2 else .6,.3,True,48),2100)

    def test_single_thread(self):
        p = g.Demand()
        self.assertEqual([p.choose(b'A',1,.9,True,48) for _ in range(3)],[2100,2652,2652])

    def test_sustained(self):
        p = g.Demand()
        self.assertEqual([p.choose(b'A',16,.95,True,60) for _ in range(3000)],[2652]*3000)
        self.assertEqual([p.choose(b'A',.6,.3,True,48) for _ in range(3)],[2652,2100,2100])

    def test_idle(self):
        for mode, expected in [(b'A',2100),(b'D',1644),(b'I',1344)]:
            p = g.Demand()
            for i in range(25):
                result = p.choose(mode,.65,.25,True,50)
            self.assertEqual(result,expected)
            self.assertEqual(p.choose(mode,.65,.25,False,50),2100)
            self.assertEqual(p.choose(mode,9,1,True,50),2652)

    def test_headroom(self):
        p = g.Demand()
        self.assertEqual([p.choose(b'R',.2,.1,False,50) for _ in range(25)][-1],2652)
        self.assertEqual(p.choose(b'R',.2,.1,True,51),2100)

    def test_warm(self):
        p = g.Demand()
        seq = [58,68,65,73,67,64,62,60,76]
        self.assertEqual([p.choose(b'F',12,1,True,t) for t in seq],
                         [2964,2652,2652,2304,2304,2652,2652,2964,2100])

    def test_all_targets(self):
        for mode,(limit,low,arm) in g.MODES.items():
            for pin in [True,False]:
                p = g.Demand()
                for b in (0,.5,1,3,9,17.9):
                    for t in range(55,82):
                        r = p.choose(mode,b,min(1,b),pin,t)
                        self.assertIn(r,g.ADMITTED)
                        self.assertTrue(low<=r<=limit)
                        if t>=76: self.assertEqual(r,g.BASE)

class Sim(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        self.d = d
        for name in ('REQ','STATE','MODE','HOLD','OWN','AC','PANEL','STATUS'):
            self.patch(name,d/name)
        g.REQ.write_text('2100000\n')
        g.AC.write_text('1\n')
        g.PANEL.write_text('240')
        g.MODE.write_bytes(b'A')
        g.HOLD.touch()
        (d/'temp').write_text('53000')
        self.base = dict(die_c=53,requested_khz=2100000,fan_assist=dict(status='idle',engaged=False),
                         fans_rpm=[0,0],events={},config=dict(safe_mhz=2100,floor_mhz=1344,fan_assist=True))
        self.t = 100
        self.work = 10
        self.patch('CLOCK',lambda: self.t)
        self.patch('counters',lambda: (self.t,[self.work]*19))
        self.patch('utilization',lambda old,cur: (self.work,min(1,self.work)))
        self.patch('balanced',lambda: True)
        self.patch('pinned',lambda: True)
        self.patch('UID',os.getuid())
        safe = g.safe_open
        self.patch('safe_open',lambda path, flags, owner: safe(path,flags,os.getuid()))
        self.fd = os.open(g.REQ,os.O_RDWR)
        self.addCleanup(os.close,self.fd)
        self.hold = os.open(g.HOLD,os.O_RDONLY)
        self.addCleanup(os.close,self.hold)
        self.s = g.Governor(self.fd,self.hold,d/'temp')
        self.s.next_check=100000
        self.assertEqual(self.step(),2100)

    def patch(self,key,value):
        obj = mock.patch.object(g,key,value)
        obj.start()
        self.addCleanup(obj.stop)

    def step(self,**overrides):
        self.t+=.2
        values = self.base | dict(t=time.time(),requested_khz=int(g.REQ.read_text())) | overrides
        g.STATE.write_text(json.dumps(values))
        self.status = self.s.tick()
        return int(g.REQ.read_text())//1000

    def boost(self):
        self.assertEqual(self.step(),2652)
        self.assertTrue(g.OWN.exists())

    def test_ac_removal(self):
        self.boost()
        g.AC.write_text('0')
        self.assertEqual(self.step(),2100)
        self.assertFalse(g.OWN.exists())
        self.assertEqual(self.step(),2100)

    def test_display(self):
        self.boost()
        g.PANEL.write_text('0')
        self.assertEqual(self.step(),2100)

    def test_sensor(self):
        self.boost()
        (self.d/'temp').unlink()
        self.assertEqual(self.step(),2100)
        self.assertEqual(self.status,'telemetry unavailable')

    def test_recovery(self):
        self.boost()
        self.assertEqual(self.step(die_c=76),2100)
        for _ in range(30):
            self.assertEqual(self.step(die_c=57),2100)
        self.assertEqual(self.step(die_c=63),2100)
        self.assertEqual(self.step(die_c=63),2100)
        self.assertIn(self.step(die_c=60),(2100,2652))
        self.assertEqual(self.step(die_c=60),2652)

    def test_thermal_event(self):
        self.boost()
        self.assertEqual(self.step(events={'down':1}),2100)

    def test_stale(self):
        self.boost()
        self.assertEqual(self.step(t=time.time()-6),2100)

    def test_bad_fans(self):
        self.boost()
        self.assertEqual(self.step(fans_rpm=[]),2100)

    def test_suspend_gap(self):
        self.boost()
        self.t+=4
        self.assertEqual(self.step(),2100)

    def test_power_saver(self):
        self.boost()
        self.patch('balanced',lambda:False)
        self.s.next_profile = 0
        self.assertEqual(self.step(),2100)

    def test_already_warm(self):
        self.assertEqual(self.step(die_c=67),2100)

    def test_override(self):
        self.boost()
        g.REQ.write_text('3000000\n')
        self.assertEqual(self.step(),3000)
        self.assertEqual(self.status,'external control')
        g.restore()
        self.assertEqual(int(g.REQ.read_text()),3000000)
        g.REQ.write_text('2100000\n')
        self.assertEqual(self.step(),2100)
        self.assertEqual(self.step(),2100)
        g.MODE.write_bytes(b'E')
        self.assertEqual(self.step(),2100)
        self.assertEqual(self.step(),2304)

    def test_external_same_frequency(self):
        self.boost()
        stamp = g.REQ.stat().st_mtime_ns
        os.utime(g.REQ,ns=(stamp,stamp+10000))
        g.restore()
        self.assertEqual(int(g.REQ.read_text()),2652000)

    def test_killed(self):
        self.boost()
        g.restore()
        self.assertEqual(int(g.REQ.read_text()),2100000)
        self.assertFalse(g.OWN.exists())
        g.restore()

    def test_torn_receipt(self):
        g.OWN.write_text(json.dumps(dict(pending=2652000,**{'from':self.s.token})))
        g.REQ.write_text('2652000\n')
        g.restore()
        self.assertEqual(int(g.REQ.read_text()),2100000)

    def test_lease(self):
        self.boost()
        with g.HOLD.open('rb') as h:
            fcntl.flock(h,fcntl.LOCK_SH)
            self.assertEqual(self.step(),2100)
            self.assertEqual(self.status,'inhibited')
            g.REQ.write_text('3000000\n')
            self.assertEqual(self.step(),3000)
            g.REQ.write_text('2100000\n')
            self.assertEqual(self.step(),2100)
        self.assertEqual(self.step(),2100)
        self.assertEqual(self.step(),2652)

    def test_missing_mode(self):
        self.boost()
        g.MODE.unlink()
        self.assertEqual(self.step(),2100)

    def test_stopped(self):
        self.boost()
        g.MODE.write_bytes(b'S')
        self.assertEqual(self.step(),2100)
        self.assertEqual(self.step(),2100)
        self.assertFalse(g.OWN.exists())

    def test_invalid_mode(self):
        self.boost()
        g.MODE.write_bytes(b'F\njunk')
        self.assertEqual(self.step(),2100)

    def test_untrusted_path(self):
        self.boost()
        g.MODE.unlink()
        g.MODE.symlink_to(g.AC)
        self.assertEqual(self.step(),2100)
        self.assertEqual(g.AC.read_bytes(),b'1\n')

    def test_unapproved_target(self):
        with self.assertRaises(RuntimeError):
            g.write(self.fd,self.s.token,4500)
        self.assertEqual(int(g.REQ.read_text()),2100000)

    def test_external_unchanged(self):
        self.boost()
        g.REQ.write_text('99999999\n')
        g.restore()
        self.assertEqual(int(g.REQ.read_text()),99999999)

if __name__=='__main__':
    unittest.main()

