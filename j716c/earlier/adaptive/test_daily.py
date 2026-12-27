"""Only synthetic work and temporary measurements. No policy writes or live jobs."""
import io,json,sys,tempfile,unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import development as dev
import default as daily
import gated as gate
from cadence import bursts

class Spaced(unittest.TestCase):
    def setUp(self):
        self.ref=dev.reference()
        self.trace=[dict(t=i/10,W=10+i%2,C=40,mode='S',request=2100,applied=2100,
                         high=[1992,1992,1980]) for i in range(660)]
        self.tasks=[]
        r=self.ref['linux']
        for start in (5,35.02):
            a=round(start*1e9)
            doc=dict(workers=1,sources=r['inputs'],files=r['binaries'],checks=r['checks'],
                     laps=[100000000]*4,start=a+3000000,test=a+403000000,end=a+413000000)
            self.tasks.append(dict(argv=dev.builds.command('serial'),value=json.dumps(doc),
                                   begin=start,end=start+.5))
    def measure(self):
        return dev.measure('S1',self.tasks,self.trace,self.ref)
    def test_order(self):
        group=set(('S1','S4','H1','H4'))
        self.assertEqual(len(dev.ORDER),16)
        for i in range(4):
            self.assertEqual(set(dev.ORDER[i::4]),group)
            self.assertEqual(set(dev.ORDER[4*i:4*i+4]),group)
    def test_native_time_and_energy(self):
        item=self.measure()
        x=dev.summarize([item]*4)
        self.assertAlmostEqual(x['system_J'],630.)
        self.assertAlmostEqual(item['cycles'][0]['J'],78.75)
        # The second start is 20 ms into the rising half of a 200 ms wave.
        self.assertAlmostEqual(item['cycles'][1]['J'],78.75+.02*.8)
        self.assertAlmostEqual(x['J'],78.75+.02*.4)
        self.assertAlmostEqual(x['total_s'],.41)
        self.assertEqual((x['raised'],x['jobs']),(0,8))
    def test_changed_file(self):
        artifact=json.loads(self.tasks[0]['value'])
        artifact['files']['membench']='bad'
        self.tasks[0]['value']=json.dumps(artifact)
        with self.assertRaisesRegex(RuntimeError,'changed build'):self.measure()
    def test_interval(self):
        self.tasks[1]['begin']+=1
        with self.assertRaisesRegex(RuntimeError,'interval'):self.measure()
    def test_raised_control(self):
        self.trace[100]['request']=2304
        with self.assertRaisesRegex(RuntimeError,'stock ceiling'):self.measure()

class Bursts(unittest.TestCase):
    def setUp(self):
        self.inputs=bursts.source()
        self.trace=[dict(t=i/10,W=10+i%2,C=40,mode='H',applied=2100,request=2100,state='ready',high=[1992,1992,1980])
                    for i in range(601)]
        jobs=[]
        for i,k in enumerate(bursts.schedule(0)):
            a=5+bursts.GAP*i
            if k in bursts.SIZES:
                n=bursts.SIZES[k]
                work=n*1048576*192e-9
                out=dict(kernel=0,policy=0,threads=1,chunks=n,iters=1048576,workers=[[1,1,n]],checksum=n,
                         GFLOPs=work,rate=2*work,t0=a,t1=a+.5)
            else:
                a0=round(a*1e9)
                ref=self.inputs
                out=dict(workers=dev.builds.OPTIONS[k],sources=ref['inputs'],files=ref['binaries'],checks=ref['checks'],
                         laps=[100000000]*4,start=a0+3000000,test=a0+403000000,end=a0+413000000)
            jobs.append(dict(begin=a,end=a+.5,argv=bursts.command(k),value=json.dumps(out)))
        self.e=dict(i=0,jobs=jobs)
    def get(self):return bursts.score(self.e,self.trace,self.inputs)
    def test_schedule(self):
        for i in range(0,len(bursts.ORDER),3):
            self.assertEqual(set(bursts.ORDER[i:i+3]),set('ABC'))
            self.assertEqual(bursts.schedule(i),bursts.schedule(i+1))
            self.assertEqual(bursts.schedule(i),bursts.schedule(i+2))
            self.assertEqual({bursts.schedule(i).count(k) for k in bursts.TYPES},{3})
    def test_energy(self):
        base=self.get()
        self.assertEqual(base['s'],7.5)
        self.assertAlmostEqual(base['energy'],567.)
        self.assertEqual(base['returned'],0)
        bursts.confirm(dict(A=[base],B=[base]))
        with self.assertRaisesRegex(RuntimeError,'checksum'):bursts.confirm(dict(A=[base],B=[dict(base,tiny_checksum=-1)]))
    def test_readback(self):
        for t in self.trace[51:57]:
            t.update(request=2304,applied=2304,high=[2304,2304,2256])
        measured=self.get()
        self.assertAlmostEqual(measured['raised_s'],.1)
        self.assertAlmostEqual(measured['return_s'],.2)
        self.assertEqual(measured['returned'],1)
    def test_schedule_bounds(self):
        self.e['jobs'][1]['begin']+=.86
        with self.assertRaisesRegex(RuntimeError,'start time drift'):self.get()
    def test_precondition(self):
        self.trace[49]['request']=2304
        with self.assertRaisesRegex(RuntimeError,'started'):self.get()

class FixedGate(unittest.TestCase):
    def setUp(self):
        self.trace=[dict(t=i/10,W=10+i%2,C=40,mode='S',applied=2100,request=2100,
                    high=[1992,1992,1980])for i in range(251)]
        self.rows=[dict(event='ready',mode='default',version=1),dict(event='start'),dict(event='end')]
        self.rows.extend(dict(blocks=k,elapsed_ns=k*50000,thread_ns=k*49980) for k in gate.LEVELS)
        self.rows.append(dict(event='complete',checksum=17465344))
        self.task=dict(ready=2,begin=8,end=8+131072*.00005,drain=8+131072*.00005+6.01,
                       argv=gate.command('S'),mask=list(range(18)))
    def expect(self):
        self.task['value']='\n'.join(json.dumps(v) for v in self.rows)
        return gate.measure(self.task,'S',self.trace)
    def test_comparison(self):
        metrics=self.expect()
        self.assertAlmostEqual(metrics['system over 15s'],157.5)
        self.assertAlmostEqual(metrics['131072 blocks'],6553.6)
        self.assertEqual(gate.source()['reference']['131072 blocks'],3134.715791)
    def test_design(self):
        groups=gate.schedule()
        self.assertEqual({len(set(groups[i::4])) for i in range(4)},{4})
        self.assertEqual({len(set(groups[i:i+4])) for i in range(0,16,4)},{4})
        self.assertEqual(len({groups[i:i+2] for i in range(16)if i%4!=3}),12)
        self.assertEqual(gate.command('S'),gate.command('H'))
        self.assertEqual(gate.wanted('P'),[17])
        self.assertEqual(gate.wanted('M'),[11])
    def test_cursor(self):
        self.task['mask']=[11]
        with self.assertRaisesRegex(RuntimeError,'command'):self.expect()
    def test_changed_output(self):
        self.rows[-1]['checksum']=0
        with self.assertRaisesRegex(RuntimeError,'checksum'):self.expect()
    def test_changed_interval(self):
        self.rows[-2]['elapsed_ns']-=51000000
        with self.assertRaisesRegex(RuntimeError,'native timing'):self.expect()
    def test_power_gap(self):
        self.trace=self.trace[:100]+self.trace[110:]
        with self.assertRaises((ValueError,RuntimeError)):self.expect()

class Session(unittest.TestCase):
    """Test the reporting path, including timing settings and unchanged selector receipts."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)
        start=dict(MainPID='10',NRestarts='0',CPUUsageNSec='0')
        files=dict(active=['1'],level=['2'],mode=['H'])
        snapshot=dict(files=files)
        self.events=[dict(event='begin',original='adaptive',level=3696,wake='1',timing='standard',t=0,service=start),
                     dict(event='plan',settle_samples=11,start=snapshot,order=daily.ORDER,source=daily.mixed.sources())]
        def counters(t):
            return dict(t=t,hz=100,span_s=.002,idle_us=[int(t*500000)]*18,
                        freq=[[[300,round(t*100)],[limit,0]]for limit in (1992,1992,1980)])
        def job(t,d):
            return dict(job=dict(begin=t,end=t+d),
                        kernel=[counters(t),counters(t+d),counters(t+d+9)])
        self.mock_rate=dict(blocks=1000000,worker=20000,ticks=5400,on_time=5400,late=0,
                 skipped=0,chains=21600,cycle_system_J=1200,response_us_p99=2999)
        self.fixed=dict(restored_s=0)
        def probes(t,label):
            for task,n in (('work',1),('encode',16)):
                self.events.append(dict(event='probe',kind=task,threads=n,label=label,mode='H',
                                   horizon=daily.fixed_cmd(task,n)[1],metrics=self.fixed,**job(t,5)))
                t+=25
        probes(8,'early')
        for i in range(30):
            self.events.append(dict(event='cycle',tag='H1',code='H',i=i,metrics=self.mock_rate,
                                    **job(60+60*i,45)))
        probes(1868,'late')
        self.events.append(dict(event='unchanged',mode='adaptive',level=3696,t=1920,final=snapshot))
        (self.path/'complete').write_text(json.dumps(start))
        row=dict(high=[1992,1992,1980],low=[300]*3,W=12.,request=2100,applied=2100,
                 fans=[0,0],ac=1,panel=240,mode='H',C=40,temp=39,age=.1,state='ready',events={})
        tail=json.dumps(row)[1:]
        with (self.path/'data.jsonl').open('w') as f:
            for i in range(19201):f.write('{"t":'+str(i/10)+','+tail+'\n')
    def check_result(self):
        (self.path/'events.jsonl').write_text(''.join(json.dumps(v)+'\n'for v in self.events))
        with patch.object(daily,'metrics',return_value=self.fixed),patch.object(daily,'validate_fixed'), \
             patch.object(daily.mixed,'measure',return_value=self.mock_rate),redirect_stdout(io.StringIO()):
            return daily.report(self.path)
    def test_complete(self):
        result=self.check_result()
        self.assertEqual(result['separation'],dict(work=1860,encode=1860))
        self.assertEqual(result['recovery']['jobs'],34)
        self.assertEqual(result['metrics']['H1']['totals']['on_time'],162000)
    def test_timing(self):
        self.events[0]['timing']='early'
        with self.assertRaisesRegex(RuntimeError,'response selection'):self.check_result()
        self.events[1]['start']['files']['timing']=['1']
        self.assertEqual(self.check_result()['unchanged_seconds'],1920)
    def test_abbreviated_initial_wait(self):
        self.events[1]['settle_samples']=81
        with self.assertRaisesRegex(RuntimeError,'baseline'):self.check_result()
    def test_changed_receipt(self):
        self.events[-1]['final']={}
        with self.assertRaisesRegex(RuntimeError,'session changed'):self.check_result()
if __name__=='__main__':unittest.main()
