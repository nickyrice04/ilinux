"""Replay the Mac peak and STREAM arguments from a cool desktop with automatic scaling.

Short command timings include calibration in the trace only. Kernel throughput is
from the executable itself. Do not infer per-kernel energy from these short samples.
"""
import argparse,hashlib,json,math,statistics as st,sys,time
from collections import defaultdict
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import need,sha,lab,c,capture,line,recover,MODEL
MB=lab.BENCH.with_name('membench')
MEM_PIN='e5f0befcbbb3e20c4522d019ad0e336a00f3218a3f058d783c39e5dae8877dd8'
BENCH_PIN='4f91fc3b790eac0c4605a21aed11548989e5fcdcdfc39e9844621e41a2b38f65'
MEM_PATH=lab.READOUT.with_name('memory.json')
MEM=json.loads(MEM_PATH.read_bytes())['metrics']
ONE=[(k,1) for k in ('freq','sort','sme_f32','syscall','pingpong','intmix','sgemm','fma')]
MANY=[(k,n) for n in (6,12,18)for k in ('intmix','sgemm','fma')]
STREAM=[('stream',n) for n in (1,6,18)]
JOBS={'one':ONE,'many':MANY,'all':ONE+MANY,'memory':STREAM,'parallel18':MANY[-3:],
      'fma':[('fma',1),('fma',18)],
      'smoke':[('intmix',1),('sgemm',18),('stream',18)],'bandwidth':[('stream',18)]}
ALIASES={'syscall':'syscall_getppid','pingpong':'pipe_pingpong_roundtrip'}
def config():
    a=sha(lab.BENCH)
    b=sha(MB)
    need(a==BENCH_PIN and b==MEM_PIN,'executable changed')
    return dict(peak=a,stream=b,peak_source=sha(lab.READOUT),memory_source=sha(MEM_PATH))

def work(op,n):
    if op=='stream':return [str(MB),'stream','-t',str(n),'-m','1024','-r','10']
    return lab.cpubench(n,op)

def result(job,op,n):
    need(job['argv']==work(op,n),'wrong command')
    values=[json.loads(s) for s in job['value'].splitlines()]
    if op=='stream':
        rates={}
        need(len(values)==4,'wrong STREAM count')
        for k,v in zip(('copy','scale','add','triad'),values,strict=True):
            need(v['bench']=='mem' and v['test']=='stream_'+k and v['array_MiB']==1024 and
                 v['threads']==n and v['reps']==9 and v['unit']=='GB/s' and
                 math.isfinite(v['best']) and 0<v['worst']<=v['median']<=v['best'],'STREAM validation')
            rates[f'{n}T {k}']=v['median']
        return rates
    v,=values
    key=f'{op} {n}T'
    need(key in MODEL and v['bench']=='cpu' and v['kernel']==ALIASES.get(op,op) and
         v['unit']==MODEL[key]['unit'] and v.get('threads',1)==n and
         v['reps']==1 and v.get('qos','none')=='none','peak validation')
    if op not in ALIASES:lab.validate(job['argv'],v)
    if op=='pingpong':need(v['pins']=='-1,-1' and v['rounds']==200000,'pipe options')
    rate=v['median'] if op in ALIASES else v['aggregate_median']
    need(math.isfinite(rate) and rate>0,'invalid result')
    return {key:rate}

def schedule(kind,pair,rounds):
    need(kind in JOBS and pair in ('SH','HS','SHF','S','H','SHJ') and
         1<=rounds<=(15 if kind=='fma' else 8),'unexpected trial')
    for i in range(rounds):
        jobs=JOBS[kind][::(-1 if i%2 else 1)]
        for j,(op,n) in enumerate(jobs):
            rev=(i+JOBS[kind].index((op,n)))%2
            for mode in pair[::(-1 if rev else 1)]:
                yield i,j,mode,op,n

def score(rows,event):
    job=event['job']
    a,b=job['begin'],job['end']
    op,n,code=event['op'],event['workers'],event['code']
    rates=result(job,op,n)
    live=[q for q in rows if a<=q['t']<=b]
    need(live and all(q['mode']==code for q in live),'profile changed')
    if code=='S':
        need(all(q['high']==[1992,1992,1980] and q['request']==2100 for q in live),'stock limit changed')
    ready=[q for q in rows if a-.3<=q['t']<a]
    need(ready and ready[-1]['request']==2100 and ready[-1]['high']==[1992,1992,1980] and
         ready[-1]['C']<62,'started with an elevated limit or warm')
    recovery=recover(rows,a,b)
    need(recovery['restored_s'] is not None,'not back at stock')
    return dict(rates=rates,duration_s=b-a,initial_C=ready[-1]['C'],peak_C=max(q['C'] for q in live),
                max_cur=max(max(q['cur'])for q in live),highest_allowance=max(q['request'] for q in live),
                **recovery)

def measure(kind,pair,rounds):
    jobs=list(schedule(kind,pair,rounds))
    before=config()
    with capture('match-'+kind) as r:
        r.limit=78
        level=c.single() if c.SINGLE.exists() else 0
        r.burst=level
        line(r.log,event='plan',kind=kind,pair=pair,rounds=rounds,hashes=before,level=level)
        # A preceding report can legitimately trigger an automatic increase.
        # Observe the original profile until stock is confirmed before changing
        # the selector. Never excuse a high ceiling on the stock profile.
        if r.start=='adaptive':
            r.wait(.85,lambda q:q['request']==q['applied']==2100 and q['state']=='ready'
                    and q['high']==[1992,1992,1980] and q['busy']<1.6,timeout=24)
            need(c.selection()==r.start,'mode changed before test')
        for i,j,code,op,n in jobs:
            stream=op=='stream'
            r.settle(code,8 if stream else 5,58 if level else 60)
            if stream:
                avail=next(s for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:'))
                need(int(avail.split()[1])>16<<20,'insufficient memory')
            need((c.single() if c.SINGLE.exists() else 0)==level,'allowance changed')
            a=max(0,len(r.obs)-12)
            job=r.run(work(op,n),45 if stream else 15)
            r.wait(6 if stream else 2,lambda q:q['applied']==q['request']==2100 and q['high']==[1992,1992,1980],12)
            event=dict(event='matched',i=i,j=j,code=code,op=op,workers=n,job=job)
            data=score(r.obs[a:],event)
            line(r.log,**event,metrics=data)
            print(i,code,op,n,*data['rates'].values(),data['highest_allowance'],'MHz',round(data['peak_C'],1),'C',flush=True)
        need(before==config(),'reference changed')
        folder=r.folder
    report(folder)

def report(folder):
    raw=[json.loads(x)for x in (folder/'events.jsonl').read_bytes().splitlines()]
    begin,plan,*cases,end=raw
    after=json.loads((folder/'complete').read_bytes())
    rows=[json.loads(x)for x in (folder/'data.jsonl').read_bytes().splitlines()]
    need(begin['event']=='begin' and begin['original']==end['mode'] and end['event']=='restored' and
         all(begin['service'][k]==after[k] for k in ('MainPID','NRestarts')) and
         plan['event']=='plan' and plan['hashes']==config(),'invalid session')
    expected=list(schedule(plan['kind'],plan['pair'],plan['rounds']))
    data=[r for r in cases if r['event']=='matched']
    need(len(data)==len(expected) and all(r['event'] in ('selected','matched') for r in cases),'job list')
    need(all(q['ac'] and q['panel']==rows[0]['panel']>0 and -.5<q['age']<2.8 and
             max(q['C'],q['temp'])<78 and max(q['high'])<=max(2964,plan['level']) and
             not any(q['events'].get(k,0) for k in ('hard','down','sensor-lost')) for q in rows),
             'environment')
    groups=defaultdict(lambda:defaultdict(list))
    responses=defaultdict(list)
    for event,params in zip(data,expected,strict=True):
        need(tuple(event[k] for k in ('i','j','code','op','workers'))==params,'work order')
        a,b=event['job']['begin'],event['job']['end']
        # Restrict recovery to this command. A later boost must never complete a missing reset.
        facts=score([r for r in rows if a-.6<=r['t']<=b+2.02],event)
        need(event['metrics']==facts,'measurement did not replay')
        for name,rate in facts['rates'].items():groups[name][event['code']].append(rate)
        responses[event['code']].append(facts)
    summaries={}
    for name,codes in groups.items():
        model=(MODEL|MEM)[name]
        mac=model['median']
        inverse=model['prefer']=='lower'
        medians={k:st.median(nums) for k,nums in codes.items()}
        pc={k:100*(mac/value if inverse else value/mac)for k,value in medians.items()}
        summaries[name]=dict(mac=mac,unit=model['unit'],lower_is_better=inverse,observations=codes,
                             medians=medians,speed_pct_mac=pc)
        print(name,'Mac',mac,*(f'{k}={x:.3f} ({pc[k]:.1f}%)' for k,x in medians.items()))
    result=dict(plan=plan,metrics=summaries,observations=responses,peak_C=max(r['C']for r in rows),
                level=plan['level'],hashes={p:sha(folder/p) for p in ('complete','events.jsonl','data.jsonl')})
    (folder/'report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('kind',choices=list(JOBS),nargs='?')
    p.add_argument('--pair',default='SH')
    p.add_argument('--rounds',type=int,default=5)
    p.add_argument('--report',type=Path)
    a=p.parse_args()
    if a.report:report(a.report)
    elif a.kind:measure(a.kind,a.pair,a.rounds)
    else:p.error('select a trial or replay folder')
