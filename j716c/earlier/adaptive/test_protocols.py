"""Checks of the optional CPU/GPU and video comparisons without running a workload."""
import json,sys,unittest
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import mixed,graphics,clip,arithmetic,placement,default
import residency
import bandwidth
import transfer
import foreground as fg
import levels

class Levels(unittest.TestCase):
    def test_ceiling_schedule(self):
        self.assertEqual(levels.schedule('231'),[3696,4044,3240])
        for sequence in ('','11S2','40','3'*25):
            with self.assertRaises(RuntimeError):levels.schedule(sequence)
    def test_same_mixed_case(self):
        self.assertEqual(levels.command('mixed'),(mixed.argv('H1',45)[1],1,60))
        job,n,period=levels.command('series')
        self.assertEqual((n,period),(4,34))
        self.assertEqual(job,default.fixed_cmd('work',1)[0])
        with self.assertRaises(RuntimeError):levels.command('unknown')

class Foreground(unittest.TestCase):
    def test_same_tasks(self):
        for k in fg.PLAN:
            args=fg.encode_cmd(k)
            self.assertEqual(args[-len(fg.encode.FF)+1:],fg.encode.FF[1:])
            self.assertEqual(fg.mode(k),'S' if k=='S' else 'H')
            self.assertEqual('--efficient' in args,k in 'ZL')
            self.assertEqual(fg.NICE in args,k in 'LN')
        self.assertEqual(fg.assignment('Z'),dict(cpus=list(range(12)),nice=0))
        self.assertEqual(fg.assignment('N'),dict(cpus=list(range(18)),nice=10))
    def test_build_validation(self):
        expected=fg.builds.verify()
        v=dict(workers=4,sources=expected['inputs'],files=expected['binaries'],
               checks=expected['checks'],start=1,test=290000000,end=300000000,laps=[100000000]*4)
        work=dict(encoder=fg.encode_cmd('Z'),start=1,stop=13,hash=fg.encode.KNOWN,
            build=[dict(begin=x+1.001,end=x+1.401,argv=fg.builds.command('parallel'),value=json.dumps(v),
                        foreground=fg.assignment('H'),encoder=fg.assignment('Z')) for x in fg.OFFSETS])
        def check(**opts):
            job=dict(begin=.9,end=13.1,argv=fg.worker_cmd('Z'),value=json.dumps(dict(work,**opts)))
            return fg.check_work(job,'Z',expected)
        self.assertAlmostEqual(check()['build_ms'],400)
        for item in (dict(hash=''),dict(stop=9),dict(encoder=fg.encode_cmd('L'))):
            with self.assertRaises(RuntimeError): check(**item)
        for item in (dict(begin=0),dict(end=14),dict(value=json.dumps(dict(v,files={}))),
                     dict(foreground=fg.assignment('Z')),dict(encoder=fg.assignment('L'))):
            jobs=work['build'].copy()
            jobs[1]=dict(jobs[1],**item)
            with self.assertRaises(RuntimeError): check(build=jobs)

class PlacementTransfer(unittest.TestCase):
    def test_identical_program(self):
        for first,spread in [('H','P'),('S','Q'),('h','p'),('s','q')]:
            cmd=transfer.command(spread)
            self.assertEqual(cmd[:3],['/usr/bin/taskset','-c','2,8,15,4,9,16'])
            self.assertEqual(cmd[3:],transfer.command(first))
        for order in ('', 'H'*37, 'B'):
            with self.assertRaises(RuntimeError):transfer.plan(order)

    def test_decode_control(self):
        row=dict(n_threads=6,n_prompt=0,n_depth=0,n_gen=128,n_gpu_layers=0,devices='none',
                 no_kv_offload=True,no_op_offload=1,build_number=10280,
                 n_batch=2048,n_ubatch=512,model_filename='fixture.gguf',
                 samples_ns=[1000000000,2000000000],avg_ts=96)
        def verify(tag='H',**kw):
            job=dict(argv=transfer.command('H'),value=json.dumps(dict(row,**kw)),begin=5,end=8.1)
            return transfer.validate(job,tag)
        self.assertEqual(verify(),96)
        for opts in [dict(devices='auto'),dict(n_threads=5),dict(no_op_offload=0),dict(n_gpu_layers=1),
                     dict(tag='P'),dict(avg_ts=95),dict(n_gen=129),dict(samples_ns=[1])]:
            with self.assertRaises(RuntimeError):verify(**opts)

class Bandwidth(unittest.TestCase):
    def test_paired_arrays(self):
        from simd import build
        variant=build.rewritten()
        original=build.SRC.read_text()
        self.assertEqual(variant.count('stream_segment('),4)
        self.assertEqual(variant.count('BARRIER();'),original.count('BARRIER();'))
        self.assertEqual(variant.split('static void run_stream')[1],
                         original.split('static void run_stream')[1])
        self.assertEqual(set(build.OPTIONS.values()),{(0,0),(1,0),(0,1),(1,1)})

    def test_all_masks(self):
        self.assertEqual(set(bandwidth.CORES),set(range(18)))
        self.assertEqual(bandwidth.cmd('H',10),bandwidth.match.work('stream',6))
        self.assertEqual(bandwidth.cmd('T',10),bandwidth.match.work('stream',18))
        self.assertEqual(bandwidth.cmd('P',10)[3:],bandwidth.cmd('H',10))
        for k in bandwidth.PLAN:
            command=bandwidth.cmd(k,60)
            self.assertEqual(command[-4:],['-m','1024','-r','60'])
        for n in (6,9,12,15):
            self.assertEqual([sum(i//6==q for i in bandwidth.CORES[:n])for q in range(3)],[n//3]*3)
    def test_results(self):
        job=dict(argv=bandwidth.cmd('P',10))
        strings=[json.dumps(dict(bench='mem',test='stream_'+op,array_MiB=1024,threads=6,
                                 reps=9,unit='GB/s',best=222,median=215,worst=200))
                 for op in ('copy','scale','add','triad')]
        job['value']='\n'.join(strings)
        self.assertEqual(bandwidth.rates(job,'P',10)['add'],215)
        for tag,r in [('P',60),('H',10)]:
            with self.assertRaises(RuntimeError):bandwidth.rates(job,tag,r)
        with self.assertRaises(ValueError):bandwidth.rates(dict(job,value='\n'.join(strings[:-1])),'P',10)

class Residency(unittest.TestCase):
    def sample(self,t,counts,idle):
        return dict(t=t,hz=100,span_s=.001,idle_us=[idle]*18,
                    freq=[list(map(list,zip([300,s,2652,4044],counts))) for s in residency.STOCK])
    def test_counter_differences(self):
        a=self.sample(1,[20,2,30,0],10000)
        b=self.sample(3,[120,22,60,50],1510000)
        c=self.sample(6,[420,22,60,50],4410000)
        x=residency.stages([a,b,c])
        self.assertEqual(x['work']['idle_cpu_pct'],75)
        self.assertEqual(x['work']['group6']['minimum_pct'],50)
        self.assertEqual(x['work']['group12']['above_stock_pct'],40)
        self.assertEqual(x['work']['group0']['above_2964_pct'],25)
        self.assertEqual(x['rest']['group0']['top_MHz'],300)
    def test_invalid_counters(self):
        a=self.sample(1,[20,2,30,0],10000)
        b=self.sample(3,[120,22,60,50],1510000)
        for bad in [dict(b,t=10),dict(b,hz=50),dict(b,span_s=.4),dict(b,idle_us=[0]*18),
                    self.sample(3,[19,123,60,50],1510000),dict(b,freq=b['freq'][:2])]:
            with self.assertRaises(ValueError):residency.compare(a,bad)

class Mixed(unittest.TestCase):
    def test_reference_control(self):
        v=default.mac_periods()
        self.assertEqual(v['totals']['on_time'],132941)
        self.assertEqual(v['totals']['late'],29044)
        self.assertAlmostEqual(v['mean_W'],33.092217,places=6)
    def test_count_real_transitions(self):
        item=dict(job={'begin':0,'end':2},kernel=[{'t':10}])
        off=dict(high=[1992,1992,1980],low=[300]*3,W=11.0,request=2100,applied=2100)
        on=dict(off,high=[2964]*3,request=2964,applied=2964)
        data=[dict(on if i<23 else off,t=i/10)for i in range(101)]
        x=default.transitions([item],data)
        self.assertEqual(x['rose_and_returned'],1)
        self.assertAlmostEqual(x['max_return_s'],.3)
        self.assertEqual((x['tail_samples'],x['stock_tail_pct']),(41,100))
        y=default.transitions([item],[dict(off,t=q['t'])for q in data])
        self.assertEqual(y['rose_and_returned'],0)
        with self.assertRaises(RuntimeError):default.transitions([item],[dict(on,t=q['t'])for q in data])
    def test_same_concurrency(self):
        self.assertEqual(default.ORDER,['H1']*30)
        self.assertEqual(default.DURATION,45)
        row=dict(blocks=1000000,worker=20000,ticks=5400,on_time=5400,late=0,
                 skipped=0,chains=21600,cycle_system_J=1200,response_us_p99=3300)
        events=[dict(job={'begin':i*60.125})for i in range(30)]
        x=default.comparison([row]*30,events)
        self.assertAlmostEqual(x['max_gap_s'],.125)
        self.assertAlmostEqual(x['interval_overhead_s'],.125*29)
        self.assertAlmostEqual(x['mac_on_time_pct'],100*132941/162000)
        self.assertAlmostEqual(x['worker_rate_vs_mac'],20000/41752.376787)
        self.assertAlmostEqual(x['system_efficiency_vs_mac'],1000000/1200/946.063524)
        for data,jobs in (([row]*29,events[:-1]),([dict(row,chains=3)]*30,events),
                          ([row]*30,events[::-1])):
            with self.assertRaises(RuntimeError):default.comparison(data,jobs)
    def test_submissions(self):
        f={'chains':956,'gpu_host_us':[400,500,600,700]}
        good=[{'ticks':120},{'ticks':119}]
        mixed.gpu_progress(f,good)
        for head,parts in [(dict(f,chains=960),good),(f,[]),
                           (dict(f,gpu_host_us=[0,1,2,3]),good),
                           (dict(f,chains=480),[{'ticks':120},{'ticks':0}])]:
            with self.assertRaises(RuntimeError):mixed.gpu_progress(head,parts)
    def test_same_argv(self):
        for tag in ('S1','H1','H2','J1','B1','R1'):
            mode,args=mixed.argv(tag,45)
            self.assertEqual(args[1:],['45',tag[1],'default','4'])
            self.assertIn(mode,'SHJ')
            self.assertIn('reference' if tag[0] in 'BR' else 'ordered',args[0])
    def test_reject_bad_plan(self):
        for tag,secs in [('H10',45),('H9',8),('X1',15),('H1',55)]:
            with self.assertRaises(RuntimeError):mixed.argv(tag,secs)
    def test_summary(self):
        row=dict(blocks=8,ticks=10,on_time=8,late=1,skipped=1,chains=36,cycle_system_J=2)
        second=dict(row,blocks=12,cycle_system_J=8)
        result=mixed.summary([row,second])
        self.assertEqual(result['worker_efficiency'],2.)
        self.assertEqual(result['on_time_pct'],80.)
        self.assertEqual(result['per_kJ'],1600.)
        with self.assertRaises(RuntimeError):mixed.summary([dict(row,ticks=11)])
    def test_native_files(self):
        original=mixed.TREE/'build/match/raw/e1-mixed/work-01.out'
        data=list(map(json.loads,original.read_text().splitlines()))
        h,r,f=mixed.pace_report.validate(data)
        self.assertEqual((h['workers'],h['seconds'],h['chains'],len(r)),(1,45,4,45))
        self.assertEqual(5400,f['serviced']+f['skipped'])
        with self.assertRaises((ValueError,RuntimeError)):
            mixed.pace_report.validate([h,*r,dict(f,chains=0)])

class Graphics(unittest.TestCase):
    def job(self,tag,renderer='Apple M5 Max',**change):
        name=graphics.MODES[tag]
        m=dict(bench='glbench',size='2592x1458',test=name,unit=graphics.GOLD[name]['unit'],
               iterations=10,seconds=2,value=1)
        m.update(change)
        return dict(argv=[str(graphics.GL),tag],begin=1,end=3.4,
            value=json.dumps(dict(bench='glbench-info',renderer=renderer))+'\n'+json.dumps(m))
    def test_valid(self):
        for tag in graphics.MODES:
            head,row=graphics.validate(self.job(tag),tag)
            self.assertEqual(row['test'],graphics.MODES[tag])
    def test_wrong_geometry_or_backend(self):
        for change in (dict(renderer='llvmpipe'),dict(renderer='Apple software'),dict(size='1080p'),
                       dict(seconds=1.9),dict(seconds=3),dict(value=float('inf')),dict(test='alu')):
            with self.assertRaises(RuntimeError):graphics.validate(self.job('upload',**change),'upload')
    def test_process_only(self):
        job=self.job('draws')
        with self.assertRaises(RuntimeError):graphics.validate(job,'draws','P')
        job['argv']=graphics.command('draws','P')
        graphics.validate(job,'draws','P')
        with self.assertRaises(RuntimeError):graphics.validate(job,'draws','R')
        with self.assertRaises(RuntimeError):graphics.command('alu','P')
    def test_order(self):
        labels=['S','H']
        cases=list(graphics.cases(labels,list(graphics.MODES),4))
        self.assertEqual(len(cases),40)
        for name in graphics.MODES:
            order=''.join(x[2]for x in cases if x[1]==name)
            self.assertIn(order,('SHHSSHHS','HSSHHSSH'))

class Video(unittest.TestCase):
    def test_placement_validates(self):
        labels='SHBFJEMRTN'
        metadata=placement.validate(labels)
        self.assertEqual(set(labels),set(metadata))
        for tag in labels:
            args=placement.cmd(tag)
            self.assertEqual(args[-len(placement.encode.FF)+1:],placement.encode.FF[1:])
            self.assertEqual(args[0]==placement.AFFINITY,metadata[tag]['cpus']!='all')
    def test_placement_rejects(self):
        for s in ('', 'SS.','X','L','S'*33):
            with self.assertRaises(RuntimeError):placement.validate(s)
    def test_efficient_command(self):
        record=placement.validate('W')['W']
        self.assertEqual(record['cpus'],'0-11')
        self.assertEqual(record['option'],'candidate')
    def test_streams(self):
        self.assertEqual(clip.expected_bytes('cpu'),60272926)
        self.assertEqual(clip.expected_bytes('ave'),55953788)
        for kind in ('cpu','ave'):
            x=clip.expected(kind)
            self.assertEqual(x['frames'],1440)
            self.assertEqual(x['sha256'],clip.DIGEST[kind])
            self.assertLessEqual(x['max_gop'],30)
    def test_no_overwrite(self):
        for key,(code,kind,native,n) in clip.OPTIONS.items():
            options=clip.args(key,'generated.h264')
            self.assertIn('-n',options)
            self.assertIn('-xerror',options)
            self.assertIn('-nostdin',options)
            self.assertEqual(options[-1],'generated.h264')
            self.assertIn('libx264' if kind=='cpu' else 'h264_v4l2m2m',options)
            self.assertEqual('-filter_threads' in options,bool(n))
            self.assertEqual(clip.NATIVE in options,native)
            self.assertEqual(placement.AFFINITY in options,key in ('U','P','E','Q') or key in clip.AFFINITY)
            if key in clip.AFFINITY:
                self.assertEqual(kind,'ave')
                self.assertEqual(options[:3],[placement.AFFINITY,'-c',clip.AFFINITY[key]])
                self.assertEqual(options[3:],clip.args('K','generated.h264'))
            self.assertEqual('--efficient' in options,key in ('W','Z'))
            self.assertEqual('-num_capture_buffers' in options,key in clip.QUEUE)
            if kind=='cpu':
                self.assertEqual(options[:len(placement.prefix(key))],placement.prefix(key))
    def test_arithmetic(self):
        result=dict(threads=18,chunks=29700,iters=1048576,checksum=2989735056000,GFLOPs=5979.3997824)
        ref=dict(job=dict(value=json.dumps(result)),threads=18,kind='work',code='S',horizon=17)
        arithmetic.check_job(dict(ref,kind='vector',code='H'),ref)
        with self.assertRaises(RuntimeError):
            arithmetic.check_job(dict(ref,job=dict(value=json.dumps(dict(result,checksum=1)))),ref)

if __name__=='__main__':unittest.main()
