"""Controller and analyzer tests with synthetic negative controls. No benchmarks."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'lab'),str(BASE/'qos')]
import guard,enter,runner,analyze,experiment
class Conditions(unittest.TestCase):
    def row(self):
        return dict(ac=1,capacity=100,bt=24000,die=41000,soc=41000,uw=10000000,
                    in_uw=11000000,elapsed=.002,profile='balanced',ctl='ready',thermal_alert=False)
    def test_envelope(self):
        row=self.row()
        self.assertIs(guard.check(row,True),row)
        for key,value in dict(ac=0,capacity=15,bt=41000,die=68000,soc=100,uw=126000000,
                    in_uw=-1,elapsed=.25,profile='unknown',ctl='inhibited',thermal_alert=True).items():
            with self.subTest(key=key),self.assertRaises(guard.Stop):
                guard.check({**row,key:value})
    def test_start_stricter(self):
        for change in (dict(uw=40000000),dict(soc=52000)):
            row={**self.row(),**change}
            guard.check(row)
            with self.assertRaises(guard.Stop):guard.check(row,True)
    def test_memory(self):
        for kb,psi,ok in [(26*2**20,.1,True),(19*2**20,0,False),(120*2**20,.50,False)]:
            with patch.object(guard,'small',side_effect=[f'MemAvailable: {kb} kB',f'some avg10={psi}']):
                if ok:self.assertEqual(guard.memory(),(kb//1024,psi))
                else:
                    with self.assertRaises(guard.Stop):guard.memory()
    def test_related_but_distinct_limits(self):
        lim=guard.limits(2048,30,64)
        self.assertEqual(lim['memory.max'],2<<30)
        self.assertEqual(lim['memory.swap.max'],0)
        with self.assertRaises(guard.Stop):guard.limits(10240,30,64)
        with self.assertRaises(guard.Stop):guard.limits(128,100,4096)
    def test_cpu_shape(self):
        online=b'cpu 1 2 3 4 5 6 7 8\n'+b''.join(f'cpu{i} 1 2 3 4 5 6 7 8 1 2\n'.encode() for i in range(18))
        import io
        with patch.object(Path,'open',return_value=io.BytesIO(online)):
            self.assertEqual(guard.cputime(),[27]*18)
        with patch.object(Path,'open',return_value=io.BytesIO(online[:24])):
            with self.assertRaises(guard.Stop):guard.cputime()
    def test_memory_high_and_pids(self):
        s={'memory.events':dict(high=0,max=0,oom=0,oom_kill=0),'pids.events':dict(max=0)}
        self.assertTrue(enter.clean(s))
        for kind in s:
            for key in s[kind]:
                d=copy.deepcopy(s)
                d[kind][key]=1
                self.assertFalse(enter.clean(d))
    def test_retire_nonowner(self):
        with self.assertRaises(guard.Stop):runner.retire('background.slice',1)
        with self.assertRaises(guard.Stop):runner.retire('eye2.slice',2)
    def test_limits_drift(self):
        with tempfile.TemporaryDirectory(dir=BASE/'tests') as d:
            c=Path(d)
            (c/'cpu.weight').write_text('30\n')
            guard.expect(c,{'cpu.weight':30})
            with self.assertRaises(guard.Stop):guard.expect(c,{'cpu.weight':100})
    def test_command(self):
        job=runner.Job(BASE/'lab/guest.py',dict())
        args=runner.box(job,Path('/spec'))
        for flag in ('--unshare-all','--die-with-parent','--clearenv','--cap-drop'):self.assertIn(flag,args)
        for flag in ('--bind','--share-net','--dev-bind','/dev/shm','/sys'):self.assertNotIn(flag,args)
        self.assertEqual(args.count('--size'),2)
        for i,arg in enumerate(args):
            if arg=='--tmpfs':
                self.assertEqual(args[i-2],'--size')
                self.assertLessEqual(int(args[i-1]),96<<20)
        with self.assertRaises(guard.Stop):runner.box(runner.Job(Path('/etc/passwd'),{}),Path('/spec'))
    def test_size(self):
        with tempfile.TemporaryFile(dir=BASE/'tests') as fp:
            fp.write(b'a'*314);fp.flush()
            with self.assertRaises(guard.Stop):runner.bounded(fp,313)

class Integrals(unittest.TestCase):
    def test_linear(self):
        self.assertAlmostEqual(analyze.energy([(0,3),(.5,4),(2,7)],.25,1.75),7.5)
        self.assertAlmostEqual(analyze.energy([(-.1,3),(1,3),(3,3)],0,1.3),3.9)
    def test_missing(self):
        for a,b in [(-.4,2),(2,2),(1,4)]:
            with self.assertRaises(ValueError):analyze.energy([(0,1),(3,2)],a,b)
        with self.assertRaises(ValueError):analyze.energy([(0,1),(0,6),(4,4)],1,2)
    def test_stale(self):
        self.assertEqual(analyze.hold([(0,1),(1,3),(2,3),(3.5,8)]),2.5)
    def test_p95(self):
        self.assertEqual(analyze.quantile(list(range(1,21)),.95),19)
        self.assertEqual(analyze.quantile([3,10,2],.95),10)
    def test_link_shift(self):
        rows=[dict(uw=a*1000000,in_uw=b*1000000,batt_uw=c*1000000) for a,b,c in
              [(7,10,0),(10,12,2),(10,9,0),(9,18,-2),(20,11,0)]]
        self.assertEqual(analyze.links(rows),dict(links=3,misses=0,worst_w=0.))
        rows[-1]['uw']+=1001
        self.assertEqual(analyze.links(rows)['misses'],1)
if __name__=='__main__':
    unittest.main()
