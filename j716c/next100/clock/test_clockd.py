"""The C rules against the installed manager's own Python, plus the policy table. No hardware."""
import ctypes as C, importlib.util, math, os, random, unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
H=Path(__file__).resolve().parent
_l=SourceFileLoader('vendor_thermald','/usr/local/lib/ilinux/thermald')
V=importlib.util.module_from_spec(importlib.util.spec_from_loader(_l.name,_l)); _l.exec_module(V)
L=C.CDLL(str(H/'work/libclockd.so')); D=C.c_double
class Cfg(C.Structure): _fields_=[(k,D) for k in 'high low hard raise_s hold_s engage setpoint gain rise fall release release_s most'.split()]
class Ctl(C.Structure): _fields_=[('cap',C.c_long),('cool',C.c_int),('hold',D),('aim',D),('prev',D),('due',D),('held',D),('hot',D),('stuck',C.c_int)]
class Fan(C.Structure): _fields_=[('on',C.c_bool),('level',D),('calm',C.c_int),('floor',D)]
class Pol(C.Structure): _fields_=[('name',C.c_char_p),('khz',C.c_long),('c',Cfg),('hint',C.c_int)]
L.decide.argtypes=[D,C.POINTER(Ctl),C.c_long,C.POINTER(C.c_long),C.c_int,C.POINTER(Cfg),D,C.c_bool]
L.fan_decide.argtypes=[D,C.POINTER(Fan),C.POINTER(Cfg)]+[C.POINTER(C.c_int)]*3+[C.c_int]
L.steer.argtypes=[D,C.POINTER(Ctl),C.c_long,C.POINTER(C.c_long),C.c_int,C.POINTER(Cfg),D]
class Pace(C.Structure): _fields_=[('busy',C.c_int),('rest',C.c_int),('steady',C.c_bool)]
L.pace.argtypes=[C.POINTER(Pace),D]; L.pace.restype=C.c_bool
L.choose.argtypes=[C.c_bool,C.c_bool,C.c_char]; L.choose.restype=C.POINTER(Pol)
def avail(n): return [int(x) for x in Path(f'/sys/devices/system/cpu/cpufreq/policy{n}/scaling_available_frequencies').read_text().split()]
LAD=sorted({x for n in (0,6,12) for x in avail(n) if x>=1344000}); ARR=(C.c_long*len(LAD))(*LAD); TOP=LAD[-1]
SAFE=max(x for x in LAD if x<=2100000); FULL=99999999
EV={None:0,'sensor-lost':1,'hard':2,'down':3,'up':4}
def pycfg(c):
    d=dict(V.DEFAULTS); d.update(die_high_c=c.high,die_low_c=c.low,die_hard_c=c.hard); return d
def walk(r,t):
    if r.random()<.02: return r.uniform(30,115)
    return max(25,min(118,t+r.gauss(0,3)))
class Rules(unittest.TestCase):
    def test_vendor_defaults(self):
        c=L.choose(True,True,b'l').contents.c
        self.assertEqual([c.high,c.low,c.hard,c.raise_s,c.hold_s,c.engage,c.setpoint,c.gain,c.rise,c.fall,c.release,c.release_s],
          [V.DEFAULTS[k] for k in 'die_high_c die_low_c die_hard_c raise_after_s hard_hold_s fan_engage_c fan_setpoint_c fan_gain_rpm_per_c fan_rise_rpm_s fan_fall_rpm_s fan_release_c fan_release_s'.split()])
    def test_ceiling_matches(self):
        r=random.Random(7); n=0; seen=set()
        for trial in range(300):
            pol=L.choose(r.random()<.5,True,r.choice([b'l',b'b',b'p'])).contents; c=pol.c; cfg=pycfg(c)
            s=Ctl(SAFE,0,0); cap,cool,hold=SAFE,0,0.; t=50
            for k in range(400):
                t=walk(r,t); lost=r.random()<.01; req=r.choice([2100000,3696000,FULL]) if r.random()<.05 else pol.khz
                e=L.decide(math.nan if lost else t,s,req,ARR,len(LAD),c,float(k),False)
                cap,cool,hold,ev=V.decide(None if lost else t,cap,req,LAD,cfg,cool,hold,float(k))
                self.assertEqual((s.cap,s.cool,s.hold,e),(cap,cool,hold,EV[ev])); n+=1; seen.add(ev)
        self.assertEqual((n,seen),(120000,set(EV)))
    def test_fans_match(self):
        r=random.Random(8); lo,hi=[1350,1350],[5349,5777]; I=C.c_int*2; names={0:None,1:'release-sensor',2:'engage',3:'release'}; seen=set()
        for trial in range(300):
            c=L.choose(True,True,b'p').contents.c; cfg=pycfg(c); f=Fan(); st=(False,0.,0,0.); t=80
            for k in range(500):
                t=walk(r,t) if k<350 else max(40,t-1); lost=r.random()<.004; rpm=[r.choice([0,r.randrange(0,5300)])]*2
                e=L.fan_decide(math.nan if lost else t,f,c,I(*lo),I(*hi),I(*rpm),2)
                *st,ev=V.fan_decide(None if lost else t,*st,cfg,lo,hi,rpm)
                self.assertEqual((f.on,f.level,f.calm,f.floor,names[e]),(*st,ev)); seen.add(ev)
        self.assertEqual(seen,set(names.values()))
    def test_jump_only_when_cold(self):
        c=L.choose(True,True,b'b').contents.c
        for t,hold,want in ((60,0,TOP),(77,0,SAFE),(40,50,SAFE)):
            s=Ctl(SAFE,0,hold); L.decide(t,s,FULL,ARR,len(LAD),c,1.,True); self.assertEqual(s.cap,want,(t,hold))
    def test_never_above_request_or_hot(self):
        r=random.Random(9)
        for _ in range(100000):
            pol=L.choose(r.random()<.5,r.random()<.8,r.choice([b'l',b'b',b'p'])).contents; c=pol.c
            before=r.choice(LAD); s=Ctl(before,r.randrange(5),r.choice([0,99])); t=r.uniform(20,125); L.decide(t,s,pol.khz,ARR,len(LAD),c,5.,True)
            self.assertLessEqual(s.cap,max(SAFE,pol.khz)); self.assertIn(s.cap,LAD)
            if t>=c.hard: self.assertLessEqual(s.cap,SAFE)
            elif t>=c.high and before>LAD[0]: self.assertLess(s.cap,before)
    def test_large_overshoot_is_cut_at_once(self):
        c=L.choose(True,True,b'b').contents.c
        for t,steps in ((95.5,1),(97,2),(103,8)):
            s=Ctl(TOP,0,0); L.decide(t,s,FULL,ARR,len(LAD),c,1.,True); self.assertEqual(s.cap,LAD[-1-steps],t)
    def test_balanced_fans_stay_moderate(self):
        r=random.Random(5); lo,hi=[1350,1350],[5349,5777]; I=C.c_int*2; c=L.choose(True,True,b'b').contents.c; top=0
        for trial in range(200):
            f=Fan(); t=70
            for k in range(300):
                t=min(118,max(40,t+r.gauss(.1,3))); rpm=[r.randrange(0,4000)]*2; L.fan_decide(t,f,c,I(*lo),I(*hi),I(*rpm),2)
                if f.on and t<c.hard: top=max(top,f.level); self.assertLessEqual(f.level,max(.5,f.floor)+1e-9)
                if f.on and t>=c.hard: self.assertEqual(f.level,1)
        self.assertGreaterEqual(top,.5)
    def test_steer_limits(self):
        r=random.Random(12); events=set()
        for trial in range(400):
            pol=L.choose(r.random()<.5,True,r.choice([b'b',b'p'])).contents; c=pol.c; s=Ctl(r.choice(LAD)); t=r.uniform(30,110); stuck=0
            for k in range(300):
                t=walk(r,t); lost=r.random()<.01; before=s.cap
                e=L.steer(math.nan if lost else t,s,pol.khz,ARR,len(LAD),c,float(k)); events.add(e)
                self.assertIn(s.cap,LAD); self.assertLessEqual(s.cap,pol.khz)
                if lost or t>=c.hard: self.assertLessEqual(s.cap,SAFE); self.assertLessEqual(s.cap,before)
                elif t>=c.high: self.assertLessEqual(s.cap,before)
                stuck=stuck+1 if not lost and c.high<=t<c.hard else 0
                if s.cap<min(before,SAFE): self.assertGreaterEqual(stuck,5,'below the safe ceiling only after five hot seconds')
        self.assertEqual(events,{0,1,2,3,4})
    def test_steer_holds_after_hard_and_recovers(self):
        c=L.choose(True,True,b'b').contents.c; s=Ctl(TOP); L.steer(111,s,FULL,ARR,len(LAD),c,1.); self.assertEqual(s.cap,SAFE)
        for k in range(2,11): L.steer(60,s,FULL,ARR,len(LAD),c,float(k)); self.assertEqual(s.cap,SAFE,k)
        for k in range(11,22): L.steer(60,s,FULL,ARR,len(LAD),c,float(k))
        self.assertEqual(s.cap,TOP)
    def test_warm_start_reaches_full_soon(self):
        c=L.choose(True,True,b'b').contents.c; s=Ctl(2100000); t=87.; k=0
        seen=[]
        while k<20: k+=1; L.steer(t,s,FULL,ARR,len(LAD),c,float(k)); t=max(53,t-5); seen.append(s.cap)
        self.assertGreater(seen[4],3800000); self.assertEqual(seen[14],TOP)
    def test_one_jump_is_not_a_trend(self):
        c=L.choose(True,True,b'b').contents.c; s=Ctl(TOP); L.steer(50,s,FULL,ARR,len(LAD),c,1.); L.steer(87,s,FULL,ARR,len(LAD),c,2.); self.assertGreater(s.cap,4000000)
    def test_steer_leaves_cool_chip_alone(self):
        c=L.choose(True,True,b'b').contents.c; s=Ctl(TOP); r=random.Random(4)
        for k in range(500): L.steer(r.uniform(35,75),s,FULL,ARR,len(LAD),c,float(k)); self.assertEqual(s.cap,TOP)
    def test_build_does_not_cycle(self):
        """The fault of December 23: 1.3 GHz, full, 1.3 GHz during a long build. Heat model from work/fitdelay.py."""
        PT=[(0,12),(1.308,29),(1.98,43),(2.58,55),(3.18,66),(3.432,71),(3.648,76),(3.984,88),(4.332,104),(4.608,125)]
        def watts(k):
            f=k/1e6
            for (a,p),(b,q) in zip(PT,PT[1:]):
                if f<=b: return p+(q-p)*(f-a)/(b-a)
        def build(rule):
            c=L.choose(True,True,b'b').contents.c; s=Ctl(TOP); x=y=12.; q=[TOP]*12; t=60; out=[]
            for k in range(120):
                rule(t,s,FULL,ARR,len(LAD),c,float(k),*((True,) if rule is L.decide else ()))
                for j in range(10):
                    q.append(s.cap); p=watts(q.pop(0)); x+=.08*(p-x); y+=.00167*(p-y)
                    if j==5: t=57+.43*x+.07*y
                out.append(s.cap)
            return out
        self.assertGreater(sum(c<2200000 for c in build(L.decide)),40,'the model must show the old fault')
        o=build(L.steer); self.assertGreater(min(o),2800000); self.assertLess(max(o[60:])-min(o[60:]),500000)
    def test_hint_relaxes_only_for_steady_work(self):
        def run(cores): p=Pace(); return [L.pace(p,c) for c in cores]
        self.assertFalse(any(run([.15,.12,.18,.1]*30)),'typing')
        self.assertFalse(any(run([0,0,1.5,.3,0,0,0,4,9,0]*10)),'clicks and app starts')
        self.assertFalse(any(run([12]*4+[0]*5)),'a four second burst')
        self.assertEqual(run([.4]*10),[False]*4+[True]*6,'a call')
        self.assertTrue(all(run([.4]*5+[.15,.4,.05,.3,.12]*20)[4:]),'one quiet second does not flap')
        self.assertEqual(run([17]*20+[0,0,0])[-3:],[True,False,False],'full again two seconds after a build')
    def test_policy(self):
        def g(*a): p=L.choose(*a).contents; return p.khz,p.c.high,p.c.low
        self.assertEqual(g(True,True,b'l')[0],2100000); self.assertEqual(g(True,True,b'b'),(FULL,95,91)); self.assertEqual(g(True,True,b'p'),(FULL,104,100))
        self.assertEqual(g(False,True,b'l')[0],2100000); self.assertEqual(g(False,True,b'b'),(3696000,80,76)); self.assertEqual(g(False,True,b'p'),(FULL,92,88))
        for p in (b'l',b'b',b'p'): self.assertEqual(g(False,False,p)[0],2100000,'screen off on battery')
        self.assertEqual(g(True,True,b'\0'),g(True,True,b'b'))
        h=lambda *a:L.choose(*a).contents.hint
        self.assertEqual([h(ac,True,p) for ac in (True,False) for p in (b'l',b'b',b'p')],[0,100,100,0,50,100]); self.assertEqual(h(False,False,b'p'),0)
class Seen(C.Structure): _fields_=[('release',C.c_char_p),('policies',C.c_int),('others',C.c_int),('strange',C.c_int),('sensors',C.c_int),('fans',C.c_int),('trip',D)]
L.unfamiliar.argtypes=[C.POINTER(Seen)]; L.unfamiliar.restype=C.c_char_p
L.kernel_trip.argtypes=[C.POINTER(Seen)]; L.kernel_trip.restype=D
L.yield_to_kernel.argtypes=[Cfg,D]; L.yield_to_kernel.restype=Cfg
R58,R79,RCLK,R100=b'7.3.0-1-58-ARCH',b'7.3.0-1-79-ARCH',b'7.3.0-1-79-clk1-ARCH',b'7.3.0-1-100-ARCH'
def cfgs(): return {(ac,p):L.choose(ac,True,p).contents.c for ac in (True,False) for p in (b'l',b'b',b'p')}
def vals(c): return [getattr(c,k) for k,_ in Cfg._fields_]
class Kernels(unittest.TestCase):
    """One program on 58, 79, 79 with clock gating and 100."""
    def test_58_is_unchanged(self):
        m=Seen(R58,3,0,0,1,2,0); self.assertIsNone(L.unfamiliar(m)); self.assertEqual(L.kernel_trip(m),0)
        for k,c in cfgs().items(): self.assertEqual(vals(L.yield_to_kernel(c,0)),vals(c),k)
    def test_79_stays_below_the_kernel(self):
        for r in (R79,RCLK,R100):
            for trip in (100.,0.): m=Seen(r,3,0,0,1,2,trip); self.assertIsNone(L.unfamiliar(m)); self.assertEqual(L.kernel_trip(m),100)
        self.assertEqual(L.kernel_trip(Seen(R79,3,0,0,1,2,95.)),95,'a lower limit in force wins')
        for k,c in cfgs().items():
            n=L.yield_to_kernel(c,100)
            if c.high<=101: self.assertEqual(vals(n),vals(c),k); continue
            self.assertEqual((n.high,n.low,n.hard,n.setpoint),(101,97,110,97)); self.assertTrue(n.release<n.engage<n.setpoint,k); self.assertEqual((n.most,n.engage,n.release),(c.most,c.engage,c.release))
    def test_anything_else_is_unfamiliar(self):
        ok=dict(release=R79,policies=3,others=0,strange=0,sensors=1,fans=2,trip=100.)
        for change,why in (({'release':b'7.3.0-1-80-ARCH'},b'unknown kernel'),({'release':b'7.3.0-1-79'},b'unknown kernel'),({'release':b''},b'unknown kernel'),
                ({'policies':2},b'unknown CPU clocks'),({'others':1},b'unknown CPU clocks'),({'strange':1},b'unknown CPU clocks'),({'sensors':0},b'no hot spot sensor'),
                ({'sensors':2},b'more than one hot spot sensor'),({'fans':0},b'unknown fans'),({'fans':3},b'unknown fans'),({'trip':85.},b'unknown kernel heat limit')):
            self.assertEqual(L.unfamiliar(Seen(**{**ok,**change})),why,change)
    def test_with_the_kernels_own_limit(self):
        """Performance on AC, 18 busy cores for ten minutes, on 79. The heat model of test_build_does_not_cycle, a warm room added."""
        PT=[(0,12),(1.308,29),(1.98,43),(2.58,55),(3.18,66),(3.432,71),(3.648,76),(3.984,88),(4.332,104),(4.608,125)]
        P=avail(12)
        def watts(k):
            f=k/1e6
            for (a,p),(b,q) in zip(PT,PT[1:]):
                if f<=b: return p+(q-p)*(f-a)/(b-a)
        def run(c,room,noise):
            r=random.Random(3)
            s=Ctl(TOP); x=y=12.; q=[TOP]*12; t=60+room; state=0; crossed=False; ref=t; work=held=0; top=0
            for k in range(600):
                L.steer(t,s,FULL,ARR,len(LAD),c,float(k))
                thr=t>=(80 if crossed else 100); up=t>105 or (t>101 and t>ref); down=t<97 and t<ref   # 79: gov_step_wise.c, macsmc_hwmon_die_trend_rule
                if thr: state=min(state+1,len(P)-1) if up or not crossed else max(state-1,1) if down else state
                elif down: state=0
                crossed=thr; ref=t; real=min(s.cap,P[len(P)-1-state])
                held+=real<s.cap; work+=real/1e6; top=max(top,t)
                for j in range(10):
                    q.append(real); p=watts(q.pop(0)); x+=.08*(p-x); y+=.00167*(p-y)
                    if j==5: t=57+room+.43*x+.07*y+r.gauss(0,noise)
            return round(work/600,2),held,round(top,1)
        for room,noise in ((0,0),(4,0),(8,0),(0,.7),(4,.7),(8,.7),(0,1.5),(4,1.5),(8,1.5)):
            c=L.choose(True,True,b'p').contents.c; old=run(c,room,noise); new=run(L.yield_to_kernel(c,100),room,noise)
            if 'SHOW' in os.environ: print(f'  room +{room}, noise {noise}: mean GHz, seconds held by the kernel, hottest: as installed {old}, adapted {new}')
            self.assertGreater(old[1],500,'the model must show the kernel holding the clocks'); self.assertLess(new[1],30); self.assertLessEqual(new[2],old[2]+.1); self.assertGreater(new[0],old[0]*.99)
if __name__=='__main__': unittest.main()
