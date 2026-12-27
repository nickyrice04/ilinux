"""No physical writes. Exercise the real unmodified iLinux decisions on fake sysfs."""
import difflib,json,os,sys,tempfile,time,unittest,threading
from pathlib import Path
from unittest.mock import Mock,patch
DIR=Path(__file__).resolve().parent
sys.path.insert(0,str(DIR))
import build,wake

def module(text):
    a=dict(__name__='simulation')
    exec(compile(text,'<simulation>','exec'),a)
    return a

class SameManager(unittest.TestCase):
    def test_code(self):
        v=build.BASE.read_text()
        p=build.render()
        code1=module(v)
        code2=module(p)
        self.assertEqual(p.split(build.NEW)[0],v.split(build.ORIGINAL)[0])
        self.assertEqual(code1['DEFAULTS'],code2['DEFAULTS'])
        for k in ('decide','apply','fan_decide','restore_safe','main','release_fans','read',
                  'policies','die_sensor','steps','config','initial_request'):
            self.assertEqual(code1[k].__code__,code2[k].__code__)
        self.assertEqual(code1['FanAssist'].step.__code__,code2['FanAssist'].step.__code__)

    def test_fallback(self):
        env=module(build.render())
        env['EY_HASH']='other'
        with patch.object(os,'execv') as start:
            env['ey_original']()
            self.assertEqual(start.call_count,1)
            self.assertEqual(start.call_args.args[0],str(build.BASE))

class Curves(unittest.TestCase):
    def setUp(self):
        self.mod=module(build.smart())
    def test_profiles(self):
        before=module((DIR.parent/'governor.py').read_text())
        self.assertEqual(self.mod['ADMITTED'],before['ADMITTED'])
        self.assertEqual(set(self.mod['MODES'])-set(before['MODES']),{b'H',b'J'})
        for code in before['MODES']:
            old,new=before['Demand'](),self.mod['Demand']()
            for i in range(300):
                args=(code,float(i%13),(i%8)/7,i%2==1,55+i%25)
                self.assertEqual(old.choose(*args),new.choose(*args))
    def test_tiers(self):
        for code,limit in [(b'H',2652),(b'J',2304)]:
            p=self.mod['Demand']()
            self.assertEqual([p.choose(code,1,.95,True,55) for _ in range(3)],[2100,2964,2964])
            self.assertEqual([p.choose(code,12,.96,True,59) for _ in range(4)],[2964,2964,limit,limit])
            self.assertEqual([p.choose(code,.5,.2,True,61) for _ in range(2)],[limit,2100])
            self.assertEqual(p.choose(code,18,.95,True,76),2100)
    def test_warm_bound(self):
        for code in [b'H',b'J']:
            p=self.mod['Demand']()
            for temp in range(50,90):
                r=p.choose(code,2,.9,True,temp)
                self.assertLessEqual(r,2100 if temp>=76 else 2304 if temp>=72 else 2652 if temp>=67 else 2964)

class Stop(Exception):pass

class Timing(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        n=self.n=module(build.render())
        self.addCleanup(n['ey_wake'].close)
        for field in ('EY_OWN','REQUEST','STATE','CONFIG','EY_POWER','EY_PANEL','EY_CONTROL','sensor'):
            n[field]=root/field
        for k,value in [('EY_CONTROL','1'),('EY_POWER','1'),('EY_PANEL','240'),
                        ('REQUEST','2100000\n'),('sensor','53000')]:
            n[k].write_text(value)
        self.paths=[]
        # Read the actual step tables. Fake files receive every simulated write.
        for i in (0,6,12):
            path=root/f'policy{i}'
            path.mkdir()
            for k in ('scaling_available_frequencies','cpuinfo_max_freq'):
                (path/k).write_bytes((Path(f'/sys/devices/system/cpu/cpufreq/policy{i}')/k).read_bytes())
            (path/'scaling_max_freq').write_text('1992000')
            self.paths.append(path)
        n.update(RUN=root,die_sensor=lambda:n['sensor'],policies=lambda:self.paths,
                 fans=lambda:[0,0],syslog=Mock(),initial_request=lambda x:x,
                 fan_channels=lambda:[root/'fan1',root/'fan2'])
        for fan in n['fan_channels']():
            for suffix,value in [('_min',1000),('_max',7000),('_input',0)]:
                Path(str(fan)+suffix).write_text(str(value))
        self.stamps=[]

    def issue(self,khz):
        req,own=self.n['REQUEST'],self.n['EY_OWN']
        if khz>2100000:
            own.write_text(json.dumps({'from':[2100000,0],'pending':khz}))
        with req.open('r+b') as f:
            os.pwrite(f.fileno(),f'{khz}\n'.encode(),0)
        if khz>2100000:
            temp=own.with_suffix('.tmp')
            temp.write_text(json.dumps({'from':[khz,req.stat().st_mtime_ns],'pending':None}))
            temp.replace(own)
        else:
            own.unlink(missing_ok=True)

    def test_loop(self):
        n=self.n
        wakeup=n['ey_wake']
        wait=wakeup.before_next
        def sleeping(*args):
            state=json.loads(n['STATE'].read_bytes())
            self.stamps.append((time.monotonic(),state['cap_khz'],state['requested_khz'],
                        [int((p/'scaling_max_freq').read_text())for p in self.paths]))
            if len(self.stamps)>7 or (len(self.stamps)>1 and state['requested_khz']==2100000):
                raise Stop()
            wait(*args)
        wakeup.before_next=sleeping
        def scenario():
            time.sleep(.04)
            self.issue(2964000)
            time.sleep(.48)
            self.issue(2100000)
        sender=threading.Thread(target=scenario)
        sender.start()
        try:
            with self.assertRaises(Stop):n['run']()
        finally:
            sender.join()
        self.assertEqual([x[1] for x in self.stamps],[1992000,2304000,2652000,2964000,1992000])
        self.assertEqual(self.stamps[-2][3],[2964000,2964000,2880000])
        self.assertEqual(self.stamps[-1][3],[1992000,1992000,1980000])
        start=self.stamps[0][0]
        elapsed=[round(x[0]-start,3)for x in self.stamps]
        self.assertLess(elapsed[-1],.85)
        self.assertGreater(min(b-a for a,b in zip(elapsed,elapsed[1:])),.085)
        print('Simulated 1.992→2.304→2.652→2.964→1.992 GHz times',elapsed)

    def no_rush(self,hot=55,ok=True):
        n=self.n
        with patch.object(time,'sleep') as sleep,patch.object(n['select'],'select',return_value=([],[],[])):
            n['ey_wake'].before_next(n['REQUEST'],2964000,2304000,hot,ok)
            self.assertTrue(.97<=sleep.call_args[0][0]<=1.)
    def test_warm(self):
        self.issue(2964000)
        self.no_rush(72)
        self.no_rush(110)
        self.no_rush(None)
    def test_ineligible(self):
        self.issue(2964000)
        self.no_rush(ok=False)
    def test_off(self):
        self.issue(2964000)
        self.n['EY_CONTROL'].write_text('0')
        self.no_rush()
    def test_no_mains(self):
        self.issue(2964000)
        self.n['EY_POWER'].write_text('0')
        self.no_rush()
    def test_missing(self):
        self.issue(2964000)
        self.n['EY_OWN'].unlink()
        self.no_rush()
    def test_other_client(self):
        self.issue(2964000)
        os.utime(self.n['REQUEST'],(1,1))
        self.no_rush()
    def test_watch_fails(self):
        with patch.object(self.n['ey_wake'],'watch',side_effect=OSError):
            self.issue(2964000)
            self.no_rush()
    def test_panel_asleep(self):
        self.issue(2964000)
        self.n['EY_PANEL'].write_text('0')
        self.no_rush()

if __name__=='__main__':
    unittest.main()

