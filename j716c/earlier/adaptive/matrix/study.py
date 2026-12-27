"""Timed private matrix comparisons. A new process for each run and no spin-wait servers."""
import argparse,collections,json,math,statistics as st,sys,time
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D.parent),str(D)]
from matrix.build import PIN,sha,PYTHON
from trial import capture,need,metrics,line

METHOD={'N':('numpy',12),'S':('plain',12),'T':('plain',18),'A':('pool',1),'B':('pool',3),'C':('pool',6),
        'D':('pool',9),'E':('pool',12),'F':('pool',15),'G':('pool',18)}
SPREAD={'P':3,'Q':6,'R':9,'U':12}
METHOD.update({key:('pool',n)for key,n in SPREAD.items()})
LANES={'I':3,'J':6,'K':9,'L':12,'M':18}
METHOD.update({key:('pool',n)for key,n in LANES.items()})
# Restrict this new process to one, two, three or four CPUs per cluster.
# Match the order in cpu/matrix/check.c. The desktop and parent stay unrestricted.
MASK=(2,8,15,4,9,16,3,11,14,0,10,17)
TASK='/usr/bin/taskset'
DIGEST='9f270b650e33fc39d1806efbfa46bec47c0866dbf5c1d2ade0bc43b0fcd4d64c'
OPERATIONS={'batched':2**30,'shared':2**30,'large':2**31,'middle':2**28,'small':2**25,'wide':2**31}
def programs(order):
    def build(d):
        r=json.loads((d/'receipt.json').read_bytes())
        need(r['original']==PIN and all(sha(d/k)==v for k,v in r['out'].items()),'matrix build mismatch')
        return dict(build=r,runner=sha(d/'case.py'),runtime=sha(PYTHON))
    v=build(D)
    if set(order)&LANES.keys():v['lanes']=build(D/'lanes')
    return v
def args(tag,shape,loops):
    method,workers=METHOD[tag]
    prefix=[TASK,'-c',','.join(map(str,MASK[:workers]))]if tag in SPREAD else []
    script=(D/'lanes' if tag in LANES else D)/'case.py'
    return prefix+[str(PYTHON),'-I','-B',str(script),method,shape,str(loops),str(workers)]
def validate(job,tag,shape,loops):
    need(job['argv']==args(tag,shape,loops),'unknown call')
    v=json.loads(job['value'])
    need(METHOD[tag]==(v['method'],v['workers']) and v['shape']==shape and
         v['loops']==loops and v['ops']==loops*OPERATIONS[shape] and v['numpy']=='2.5.5' and
         0<v['s'] and 0<v['cpu'] and job['begin']<=v['begin']<v['begin']+v['s']<=job['end'] and
         math.isclose(v['ops']*1.e-9,v['gflops']*v['s']),'invalid measurement')
    need(math.isfinite(v['check']) and len(bytes.fromhex(v['init']))==len(bytes.fromhex(v['digest']))==32,
         'worker output')
    return (v['init'],v['digest'],v['check'])
def numbers(trace,e,plan):
    j=e['job']
    m=json.loads(j['value'])
    a,b=j['begin'],j['end']
    d=[s for s in trace if a<=s['t']<=b]
    need(d and all(v['mode']==plan['policy'] for v in d),'mode changed')
    if plan['policy']=='S':
        need(all(s['high']==[1992,1992,1980] and s['request']==2100 for s in d),'unexpected rise')
    result=dict(s=b-a,kernel=m['s'],gflops=m['gflops'],cpu_time=m['cpu'],C=max(s['C']for s in d))
    if plan['energy']:
        result.update(metrics(trace,j,17))
        need(result['restored_s'] is not None,'recovery not observed')
    return result
def run(order,shape,loops,policy,energy):
    need(0<len(order)<=24 and set(order)<=METHOD.keys() and 'S' in order and
         policy in ('H','S') and 1<=loops<=8192 and (loops*OPERATIONS[shape]<=2**43) and
         ('N' not in order or loops*OPERATIONS[shape]<=2**40),'work limit')
    plan=dict(event='plan',programs=programs(order),order=order,shape=shape,loops=loops,policy=policy,energy=energy)
    if set(order)&SPREAD.keys():
        need(sha(Path(TASK))==DIGEST,'different taskset')
        plan['affinity']=DIGEST
    with capture('matrix-'+shape) as r:
        folder=r.folder
        r.limit=75
        line(r.log,**plan)
        ref=None
        for tag in order:
            r.settle(policy,4 if energy else 2.5,57)
            index=max(len(r.obs)-44,0)
            job=r.run(args(tag,shape,loops),15)
            identity=validate(job,tag,shape,loops)
            if ref is None:ref=identity
            need(ref==identity,'matrix mismatch')
            a,b=job['begin'],job['end']
            seconds=max(a+17,b+7)-time.monotonic()+.25 if energy else 1.8
            r.wait(seconds,lambda q:q['request']==q['applied']==2100 and q['C']<63)
            e=dict(event='product',tag=tag,code=policy,job=job)
            x=numbers(r.obs[index:],e,plan)
            line(r.log,**e,metrics=x)
            print(tag,*(f'{k}={x[k]:.3f}'for k in ('s','kernel','gflops','J','equal_J','C') if k in x),flush=True)
        need(programs(order)==plan['programs'],'programs changed')
    report(folder)
def report(folder):
    start,plan,*items,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    receipt=json.loads((folder/'complete').read_bytes())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    need(start['event']=='begin' and start['original']==last['mode'] and last['event']=='restored'
         and start['level']==last['level'] and all(start['service'][k]==receipt[k] for k in ('MainPID','NRestarts'))
         and plan['programs']==programs(plan['order']),'sources or restore')
    need(all(v['ac']==1 and v['panel']==trace[0]['panel']>0 and max(v['C'],v['temp'])<75
             and -.5<v['age']<2.8 and not any(v['events'].get(k)for k in ('down','hard','sensor-lost'))
             for v in trace),'environment')
    if set(plan['order'])&SPREAD.keys():need(plan['affinity']==DIGEST,'different taskset')
    sums=set()
    groups=collections.defaultdict(list)
    for e,tag in zip((q for q in items if q['event']=='product'),plan['order'],strict=True):
        need(e['tag']==tag and e['code']==plan['policy'],'wrong order')
        sums.add(validate(e['job'],tag,plan['shape'],plan['loops']))
        v=numbers(trace,e,plan)
        need(v==e['metrics'],'different measurement')
        groups[tag].append(v)
    need(len(sums)==1,'output mismatch')
    med={k:{p:st.median(m[p] for m in g if m[p] is not None) for p in g[0]
             if any(m[p] is not None for m in g)}for k,g in groups.items()}
    result=dict(metrics=med,cases=groups,identity=list(sums)[0],plan=plan,peak_C=max(v['C']for v in trace),
                sources={p:sha(folder/p) for p in ('complete','data.jsonl','events.jsonl')})
    (folder/'report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    for tag,v in med.items():
        print(tag,METHOD[tag],round(v['gflops'],1),'GFLOP/s',round(v['kernel']/med['S']['kernel'],3),'relative time')
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('order',nargs='?',default='SBCDEGGEDCBS')
    p.add_argument('--report',type=Path)
    p.add_argument('--shape',choices=list(OPERATIONS),default='batched')
    p.add_argument('--loops',type=int,default=512)
    p.add_argument('--policy',choices=['H','S'],default='H')
    p.add_argument('--energy',action='store_true')
    a=p.parse_args()
    if a.report:report(a.report)
    else:run(a.order,a.shape,a.loops,a.policy,a.energy)
