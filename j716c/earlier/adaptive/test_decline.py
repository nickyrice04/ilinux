"""The mixed trial can witness a protective hold. It must never guess one."""
import json, unittest, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import decline as d

class Decline(unittest.TestCase):
    def setUp(self):
        t=100.
        self.s=dict(t=t,die_c=55.,requested_khz=2100000,cap_khz=1992000,fans_rpm=[0,0],
                    events=dict(up=9),config=dict(safe_mhz=2100,floor_mhz=1344,fan_assist=True),
                    fan_assist=dict(status='idle',engaged=False))
        st=dict(profile='H',state='work',request_khz=4044000,since=27)
        self.w=dict(ac=1,panel=240,when=30.,wall=100.,decision=self.s.copy(),info=st,
                    receipt=[4044000,29.95,27],requested=4044000,low=d.STOCK,high=d.STOCK)
        proof=dict(witness=self.w,wall=100.1,thermal=self.s,when=30.1,request=2100000)
        self.low=dict(request=2100,applied=2100,high=d.STOCK,t=30.1,state='telemetry unavailable',
                      mode='H',ac=1,panel=240,fans=[0,0],C=54.,temp=55.,observed_stock=proof)
        self.before=dict(t=29.94,request=4044,applied=4044,high=[4044,4044,3984],mode='H',state='work')
        self.after=dict(t=35.1,mode='H',state='observing')
        self.seq=[self.before,self.low,self.after]
    def reject(self):
        with self.assertRaises(RuntimeError):d.review(self.seq,4044)
    def test_direct_witness(self):
        held=dict(self.low,t=30.2,state='guard hold',observed_stock=dict(self.low['observed_stock'],when=30.2))
        x=d.review(self.seq[:2]+[held,self.after],4044)
        self.assertEqual((x['count'],x['seconds'],x['holds'][0]['raised_min']),(1,5.,True))
        self.w.update(low=[300]*3)
        self.assertFalse(d.review(self.seq,4044)['holds'][0]['raised_min'])
    def test_no_guard(self):
        self.assertEqual(d.review([self.before,self.after],4044)['count'],0)
    def test_explicit_heat_reduction(self):
        self.s['die_c']=self.w['decision']['die_c']=self.low['C']=self.low['temp']=67.334
        self.assertEqual(d.review(self.seq,4044)['count'],1)
        self.w['decision']['die_c']=73.
        self.reject()
    def test_in_flight_step(self):
        row=dict(when=30.055,thermal=dict(self.s,requested_khz=4044000,cap_khz=2304000),
                 panel=240,ac=1,high=[2304,2304,2292],C=51,wall=100.05,request=2100000)
        self.low['observed_stock']['in_flight']=[row]
        self.assertEqual(d.review(self.seq,4044)['count'],1)
        for k,v in [('when',29.97),('high',[2652,2652,2580]),('C',67),('request',4044000)]:
            prev=row[k]
            row[k]=v
            self.reject()
            row[k]=prev
    def test_no_receipt(self):
        self.w['receipt'][1]=29
        self.reject()
    def test_wrong_limit(self):
        self.w['receipt'][0]=4608000
        self.reject()
    def test_unconfirmed(self):
        self.before.update(applied=2100)
        self.reject()
    def test_unrelated_error(self):
        self.low.pop('observed_stock')
        self.reject()
    def test_not_at_stock(self):
        for k,v in [('applied',2964),('request',4044),('high',[2964]*3),('ac',0),('mode','J')]:
            with self.subTest(k=k):
                prev=self.low[k]
                self.low[k]=v
                self.reject()
                self.low[k]=prev
    def test_no_recovery(self):
        self.after.update(t=35.9)
        self.reject()
        del self.seq[-1]
        self.reject()
    def test_fans_and_events(self):
        for k,v in [('fan_assist',{'status':'idle','engaged':True}),('fans_rpm',[0]),
                    ('events',dict(down=1)),('events',{'sensor-lost':1}),('events',{'hard':1}),
                    ('t',91),('die_c',76),('cap_khz',2652000)]:
            with self.subTest(k=k):
                prev=self.s[k]
                self.s[k]=v
                self.reject()
                self.s[k]=prev
    def test_wrong_witness(self):
        for k,v in [('ac',0),('requested',2652000),('when',26.),('panel',0),('high',[2964]*3)]:
            with self.subTest(k=k):
                prev=self.w[k]
                self.w[k]=v
                self.reject()
                self.w[k]=prev
if __name__=='__main__':unittest.main()
