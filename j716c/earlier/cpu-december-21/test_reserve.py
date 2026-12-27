"""Only simulated control files and telemetry. Exercise the actual requester."""
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
import tempfile,sys,unittest,random,json,os
sys.path.insert(0,str(Path(__file__).resolve().parent))
import generate

def build(text):
    module=ModuleType('simulation')
    exec(compile(text,'simulation','exec'),module.__dict__)
    return module

class Value:
    def __init__(self,x):self.x=x
    def read_bytes(self):return str(self.x).encode()
    def read_text(self):return str(self.x)
    def __truediv__(self,_):return self

class Test(unittest.TestCase):
    def setUp(self):
        self.mod=m=build(generate.image())
        self.clock=1000.
        self.watts=15.
        self.t=48.
        self.busy=12.
        self.top=1.
        self.tip=True
        self.rec=[]
        m.CLOCK=lambda:self.clock
        m.POL=[Value(300000) for _ in range(3)]
        m.AC=Value(1)
        m.PANEL=Value(240)
        m.STATE=Value('{}')
        m.health=lambda state,now:self.t
        m.light_budget=lambda _:self.watts
        m.balanced=lambda:True
        m.cadence=lambda:b'2'
        m.light_control=lambda p:b'2' if p==m.LIGHT_SWITCH else b'1'
        m.counters=lambda:(self.clock,[])
        m.utilization=lambda a,b:(self.busy,self.top)
        m.request=lambda f:(2100000,1)
        m.change=lambda fd,prev,n:(n*1000,prev[1]+1)
        m.atomic=lambda path,data:self.rec.append(json.loads(data))
        g=self.g=m.Governor(None,None,Value(48000))
        g.next_check=g.last_change=1e9
        self.reserve=m.reserve_active
        m.reserve_active=lambda:self.tip
    def step(self,code=b'H'):
        self.clock+=.1
        self.g.last_change=self.clock
        r=self.g.evaluate(self.clock,code)
        return self.g.token[0]//1000,r
    def runseq(self,n=80,code=b'H'):
        return [self.step(code)[0] for _ in range(n)]
    def test_peak(self):
        seq=self.runseq(300)
        self.assertTrue(56<=seq.count(2964)<=60)
        self.assertEqual(seq[-1],2652)
        self.assertFalse(self.rec)
        self.assertIn(2964,self.runseq(10))
    def test_expiry(self):
        self.assertEqual(self.runseq(5)[-1],2964)
        self.tip=False
        self.assertEqual(self.step()[0],2652)
    def test_warm(self):
        self.t=55
        self.assertEqual(self.runseq(10)[-1],2652)
        self.t=48
        self.assertEqual(self.step()[0],2964)
        self.t=62
        self.assertEqual(self.step()[0],2652)
        self.t=48
        self.assertEqual(self.step()[0],2652)
    def test_single(self):
        self.busy=1
        seq=self.runseq(75)
        self.assertTrue(48<=seq.count(3696)<=50)
        self.assertEqual(seq[-1],2964)
        self.assertTrue(all(0<=x[1]-x[2]<4.9 and x[0]==3696000 for x in self.rec))
        self.assertEqual(self.runseq(30)[-1],3696)
    def test_single_fallback(self):
        self.busy=1.
        self.assertEqual(self.runseq(30)[-1],3696)
        self.watts=23
        self.assertEqual(self.step()[0],2964)
        self.watts=15
        self.assertEqual(self.step()[0],2964)
    def test_noneligible(self):
        for key in ('ac','panel','profile','temp','mode','power','minimum','guard','wake','stock','efficient'):
            with self.subTest(key=key):
                self.setUp()
                m=self.mod
                if key=='ac':m.AC.x=0
                if key=='panel':m.PANEL.x=0
                if key=='profile':m.balanced=lambda:False
                if key=='temp':self.t=72
                if key=='power':self.watts=44
                if key=='guard':self.g.hot.x=78000
                if key=='wake':m.light_control=lambda _:b'0'
                if key=='minimum':m.POL[0].x=1344000
                seq=self.runseq(10,{'mode':b'A','stock':b'S','efficient':b'J'}.get(key,b'H'))
                self.assertLessEqual(max(seq[4:]),2652)
                if key in ('ac','panel','profile','guard','stock'):self.assertLessEqual(max(seq),2100)
    def test_key(self):
        m=self.mod
        with tempfile.TemporaryDirectory() as folder:
            m.RESERVE_KEY=p=Path(folder)/'selection'
            self.assertFalse(self.reserve())
            p.write_bytes(b'T')
            p.chmod(0o600)
            self.assertTrue(self.reserve())
            p.chmod(0o622)
            self.assertFalse(self.reserve())
            p.chmod(0o600)
            for data in (b'',b'K',b'TT',b'T\n',b'1'):
                p.write_bytes(data)
                self.assertFalse(self.reserve())
            p.write_bytes(b'T')
            for age in (-10,76,1000):
                t=m.time.time()-age
                os.utime(p,(t,t))
                self.assertFalse(self.reserve())
    def test_lapse(self):
        self.assertEqual(self.runseq(5)[-1],2964)
        self.clock+=1
        self.assertEqual(self.step()[0],2652)
    def test_fuzz(self):
        r=random.Random(758)
        m=self.mod
        for _ in range(15000):
            self.busy=r.uniform(.1,18.)
            self.top=min(self.busy,r.uniform(.2,1.))
            self.t=r.uniform(45,78)
            self.watts=r.uniform(7,53)
            self.g.hot.x=int(self.t*1000)
            m.AC.x=int(r.random()<.98)
            m.PANEL.x=240 if r.random()<.99 else 0
            value,_=self.step()
            if not m.AC.x or not m.PANEL.x or self.t>=76:self.assertEqual(value,2100)
            if self.t>=72:self.assertLessEqual(value,2304)
            if self.t>=67:self.assertLessEqual(value,2652)
            if value==3696:
                self.assertLess(self.t,66)
                self.assertLess(self.busy,1.85)
                self.assertLess(self.watts,31)
            self.assertIn(value,(2100,2304,2652,2964,3696))

if __name__=='__main__':unittest.main()
