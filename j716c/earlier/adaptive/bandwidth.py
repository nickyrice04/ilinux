"""Hold the STREAM arrays fixed. Compare placement without changing the parent or scheduler."""
from pathlib import Path
import argparse,collections,json,math,os,statistics as st,sys,time
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import match
from trial import capture,need,line,sha,metrics,recover
from compiler.toolchain import root

AFF='/usr/bin/taskset'
AFF_PIN='9f270b650e33fc39d1806efbfa46bec47c0866dbf5c1d2ade0bc43b0fcd4d64c'
PINS={'G':match.MEM_PIN,'C':'dd15a1625f6e1db1c90b7ac5e87503f0ea11a953ae2dbb5f00382b435e79a8ea',
      'A':'e9ca677c784520c9445053c3479da9913d1137d4444e390a0d492b75ca69cf0d'}
VECTORS={'pair':'8da2769123d83f2d2e6bba281ca020d312b09aaee0e43f4a9933f86dc3e66c51',
         'nt_load':'946f89dee426f64103d55ca8f16212c23aa106158144e3436d2258b1ecc60148',
         'nt_store':'d3a72e36fd8a9aa5bfa3e79e5ec0e81a9af1e6bf8f033ec629970c72f395f36f',
         'nt_both':'e1f5a2868a6ff0fadbe96704ea389b67db6743a24b9eca4509fb0d39b535a0d9'}
PINS.update(VECTORS)
CORES=(2,8,15,4,9,16,3,11,14,0,10,17,5,6,13,1,7,12)
# policy, build, worker count and optional restriction
PLAN={
    'H':('H','G',6,()),'S':('S','G',6,()),'P':('H','G',6,CORES[:6]),'Q':('S','G',6,CORES[:6]),
    'D':('H','G',6,(2,4,3,8,9,11)), 'E':('H','G',6,(2,4,3,15,16,14)),
    'F':('H','G',6,tuple(range(12,18))), 'L':('H','G',6,tuple(range(6))),
    'C':('H','C',6,CORES[:6]),'A':('H','A',6,CORES[:6]),'K':('H','C',6,()),
    'T':('H','G',18,()),'U':('H','C',18,()),'V':('H','A',18,()),
    'J':('H','G',9,CORES[:9]),'M':('H','G',12,CORES[:12]),'W':('H','G',15,CORES[:15]),
    '1':('H','G',1,()),'2':('H','C',1,()),'3':('H','A',1,()),
    'n':('S','G',1,()),'o':('S','nt_both',1,()),
}
# Keep the original control labels and all external builds separate.
for keyset,n,mask in [('rlwb',6,CORES[:6]),('gtvi',18,()),('acde',6,()),('fjkm',1,())]:
    for key,build in zip(keyset,VECTORS,strict=True):
        PLAN[key]=('H',build,n,mask)
def binary(build):
    if build in VECTORS:return D/'simd/bin'/build
    return match.MB if build=='G' else root()/(build+'-membench')
def setup(order,reps):
    need(1<=len(order)<=48 and set(order)<=set(PLAN) and reps in (10,36,60),'unexpected study')
    need(all((PLAN[k][2]==1)==(reps==36) for k in order) or reps==10,
         'use 36 passes for the long single-thread measurement and 60 otherwise')
    used=sorted({PLAN[k][1]for k in order})
    need(sha(AFF)==AFF_PIN and all(sha(binary(g))==PINS[g] for g in used),'executable drift')
    if set(used).intersection(VECTORS):
        from simd import build
        receipt=json.loads((build.BIN/'receipt.json').read_bytes())
        need(receipt['control']==PINS['G'] and receipt['images']==VECTORS and
             receipt['original']==build.SOURCE and receipt['test_source']==sha(build.BIN/'membench.c') and
             (build.BIN/'membench.c').read_text()==build.rewritten() and
             all(sha(build.DIR/p)==sig for p,sig in receipt['files'].items()) and
             receipt['checks']=={k:'10688 checks passed'for k in VECTORS},'build proof changed')
    return dict(reps=reps,order=order,taskset=AFF_PIN,builds={k:PINS[k]for k in used},original=match.config())
def cmd(tag,reps):
    code,build,n,mask=PLAN[tag]
    need(not mask or len(set(mask))==len(mask)==n and set(mask)<=set(range(18)),'CPU mask')
    args=[str(binary(build)),'stream','-t',str(n),'-m','1024','-r',str(reps)]
    if mask:return [AFF,'-c',','.join(map(str,mask)),*args]
    return args
def rates(job,tag,reps):
    need(job['argv']==cmd(tag,reps),'STREAM arguments changed')
    rows=list(map(json.loads,job['value'].splitlines()))
    result={}
    for row,op in zip(rows,['copy','scale','add','triad'],strict=True):
        need(row['bench']=='mem' and row['test']=='stream_'+op and row['array_MiB']==1024 and
             row['threads']==PLAN[tag][2] and row['reps']==reps-1 and row['unit']=='GB/s' and
             math.isfinite(row['best']) and 0<row['worst']<=row['median']<=row['best'],'invalid memory result')
        result[op]=row['median']
    return result
def score(trace,e,reps):
    job=e['job']
    tag=e['tag']
    code=PLAN[tag][0]
    result=rates(job,tag,reps)
    a,b=job['begin'],job['end']
    active=[q for q in trace if a<=q['t']<=b]
    need(e['code']==code and active and all(q['mode']==code for q in active),'inconsistent policy')
    need(code!='S' or all(t['request']==2100 and t['high']==[1992,1992,1980]for t in active),'stock ceiling')
    result.update({'cluster'+str(6*i):st.mean(x['groups'][i] for x in active)for i in range(3)})
    result.update(s=b-a,C=max(q['C']for q in active),**recover(trace,a,b))
    if reps in (36,60):
        result.update(metrics(trace,job,17))
        need(b-a<10,'job longer than power window')
    need(result['restored_s'] is not None,'missing recovery')
    return result
def run(order,reps):
    plan=setup(order,reps)
    with capture('bandwidth') as r:
        r.limit=74
        folder=r.folder
        line(r.log,event='plan',**plan)
        for tag in order:
            code=PLAN[tag][0]
            r.settle(code,4.5 if reps>10 else 3,56)
            free=next(x for x in Path('/proc/meminfo').read_text().splitlines()if x.startswith('MemAvailable:'))
            need(int(free.split()[1])>16<<20,'memory pressure')
            need(os.sched_getaffinity(0)==set(range(18)),'restricted parent')
            idx=max(len(r.obs)-44,0)
            job=r.run(cmd(tag,reps),12)
            r.wait(17.25+job['begin']-time.monotonic() if reps>10 else 2.1,
                   lambda t:t['request']==t['applied']==2100 and t['C']<60)
            event=dict(event='bandwidth',tag=tag,code=code,job=job)
            obs=score(r.obs[idx:],event,reps)
            line(r.log,**event,metrics=obs)
            print(tag,*(f'{k}={obs[k]:.2f}'for k in ['copy','scale','add','triad','s','J','equal_J','C']if k in obs),flush=True)
        need(plan==setup(order,reps),'benchmark changed during measurement')
    report(folder)
def report(folder):
    start,plan,*items,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    after=json.loads((folder/'complete').read_bytes())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    need(start['event']=='begin' and plan==dict(event='plan',**setup(plan['order'],plan['reps'])) and
         start['original']==last['mode'] and start['level']==last['level'] and last['event']=='restored' and
         all(start['service'][k]==after[k]for k in ('MainPID','NRestarts')),'setup drift')
    need(all(t['ac']==1 and t['panel']==trace[0]['panel']>0 and -.5<t['age']<2.8 and
             max(t['C'],t['temp'])<74 and not any(t['events'].get(k)for k in ('sensor-lost','down','hard'))
             for t in trace),'environment')
    groups=collections.defaultdict(list)
    cases=[]
    for e,tag in zip((x for x in items if x['event']=='bandwidth'),plan['order'],strict=True):
        x=score(trace,e,plan['reps'])
        need(e['tag']==tag and x==e['metrics'],'replay mismatch')
        groups[tag].append(x)
        cases.append(dict(tag=tag,**x))
    med={tag:{k:st.median(y[k]for y in g if y[k]is not None) for k in g[0] if
              any(y[k] is not None for y in g)}for tag,g in groups.items()}
    report=dict(plan=plan,assignment={k:PLAN[k]for k in groups},cases=cases,metrics=med,
                peak_C=max(t['C']for t in trace),sources={n:sha(folder/n)for n in ('events.jsonl','complete','data.jsonl')})
    (folder/'report.json').write_text(json.dumps(report,allow_nan=False,indent=2)+'\n')
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('order',nargs='?',default='HFPDLECAKJMWTUV123321VUTWMJKACELDPFH')
    p.add_argument('--reps',type=int,choices=[10,36,60],default=10)
    p.add_argument('--report',type=Path)
    a=p.parse_args()
    if a.report:report(a.report)
    else:run(a.order,a.reps)
