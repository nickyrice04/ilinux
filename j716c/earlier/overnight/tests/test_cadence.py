import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from cadence.study import check,SHA

def make(n=1440):
    start=10**11
    data=[dict(event='ready',drive='timer',mode='packed',fixture=SHA,check=3576079247),
          dict(event='start'),dict(event='end')]
    for i in range(n):
        t=start+i*10**9//120
        data.append(dict(i=i,start=t,work=t+2000,commit=t+4000,shown=t+8340000,seq=i,flags=3,
                         period=8333333,lost=0,encode=400,submit=200,wait=1200))
    data.append(dict(event='complete',start=start,end=start+12*10**9,cpu_ns=69900000,commits=n,missed=1440-n))
    return data
def assess(data):return check(data,'timer','packed')
class Validate(unittest.TestCase):
    def test_period(self):
        v=assess(make())
        self.assertEqual(v['commits'],1200)
        self.assertEqual(v['presented'],1200)
        self.assertTrue(v['valid_time'])
        self.assertEqual(v['work_over_8ms'],0)
        self.assertAlmostEqual(v['commit_to_present_p50_ms'],8.336)
    def test_drop(self):
        d=make()
        d[555].update(lost=1,shown=0)
        v=assess(d)
        self.assertEqual((v['discarded'],v['presented'],v['over_one_and_half_intervals']),(1,1199,1))
    def test_clock(self):
        d=make()
        d[1200]['shown']=d[1200]['commit']-1
        v=assess(d)
        self.assertNotIn('delta_p99_ms',v)
        self.assertFalse(v['valid_time'])
    def test_event_order(self):
        d=make()
        d[152]['i']=137
        with self.assertRaises((ValueError,RuntimeError)):assess(d)
    def test_partial(self):
        d=make()
        del d[-2]
        with self.assertRaises((ValueError,RuntimeError)):assess(d)
    def test_static(self):
        d=make(1)
        d[0].update(drive='still',mode='passive',check=0)
        d[-1].update(missed=0)
        self.assertEqual(check(d,'still','passive')['updates_after_initial'],0)
    def test_empty_work(self):
        d=make()
        d[49].update(wait=0)
        with self.assertRaises((ValueError,RuntimeError)):assess(d)
if __name__=='__main__':unittest.main()
