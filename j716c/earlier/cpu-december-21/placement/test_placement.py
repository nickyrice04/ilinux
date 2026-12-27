"""Synthetic telemetry only. Does not launch a compiler or change affinity."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import analysis as a


class Pairs(unittest.TestCase):
    def setUp(self):
        self.order='ABBABAAB'
        self.rows=[]
        for i,key in enumerate(self.order):
            a=8.+40*i
            span=4 if key=='A' else 5
            fg=dict(nice=0,mask=list(range(18)),
                    checks=[dict(file=12 if j%2==0 else 14,seconds=.15 if key=='A' else .12,
                                 at=.16+.4*j,cpu=.1) for j in range(6)])
            result=dict(outputs=list(range(16)),operations=48,passes=3,nice=10,threads=8,
                        mask=list(range(18 if key=='A' else 12)),seconds=span-.1,
                        child_cpu=span*7.-.6,foreground=fg)
            self.rows.append(dict(mode=key,s=span,initial=44.,start=a,end=a+span,cpu=span*7.,output=result))
        self.trace=[]
        for i in range(1210):
            t=i/4.
            busy=sum(max(0.,min(t-r['start'],r['s'])) for r in self.rows)
            w=10.+10.*sum(r['start']<=t<r['end'] for r in self.rows)
            self.trace.append(dict(t=t,cpu_s=busy*7.+t*.12,W=w,input_W=w,pack_W=0.,ac=1,soc=99,
                                   panel=240,battery_C=33.,thermal_fans=False,temp=45.,C=45.))

    def run_pairs(self):
        return a.inspect(self.order,self.rows,self.trace,True)

    def test_valid(self):
        r=self.run_pairs()
        self.assertTrue(r['complete'])
        self.assertAlmostEqual(r['percent']['s'],25.)
        self.assertAlmostEqual(r['percent']['syntax_total_ms'],-20.)
        self.assertAlmostEqual(r['median']['A']['syntax_max_ms'],150.)

    def test_changed_object(self):
        self.rows[-1]['output']['outputs'][0]=-1
        with self.assertRaises(ValueError):self.run_pairs()

    def test_mask(self):
        self.rows[1]['output']['foreground']['mask'].pop()
        with self.assertRaises(ValueError):self.run_pairs()

    def test_interference(self):
        self.rows[-1]['output']['child_cpu']=1.
        self.assertFalse(self.run_pairs()['complete'])

    def test_bubblewrap(self):
        self.rows[0]['cpu']=.002
        self.assertAlmostEqual(a.compile_cpu(self.rows[0]),28.)
        self.assertTrue(self.run_pairs()['complete'])

    def test_new_protocol(self):
        self.rows[0]['wrapper_cpu']=.005
        self.assertTrue(self.run_pairs()['complete'])
        self.rows[0]['cpu']=1.
        with self.assertRaises(ValueError):self.run_pairs()

    def test_missing_syntax_cpu(self):
        self.rows[0]['output']['foreground']['checks'][2]['cpu']=0
        with self.assertRaises(ValueError):self.run_pairs()

    def test_temperatures(self):
        self.rows[1]['initial']=52.
        self.assertFalse(self.run_pairs()['complete'])

    def test_ended(self):
        self.rows[-1]['output']['foreground']['checks'][-1]['at']=20.
        with self.assertRaises(ValueError):self.run_pairs()

    def test_pilot(self):
        r=a.inspect('AB',self.rows[:2],self.trace,True)
        self.assertFalse(r['complete'])

    def test_original(self):
        for r in self.rows:del r['output']['foreground']
        d=a.inspect(self.order,self.rows,self.trace)
        self.assertTrue(d['complete'])
        self.assertNotIn('syntax_total_ms',d['percent'])


if __name__=='__main__':unittest.main()
