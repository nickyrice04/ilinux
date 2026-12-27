"""Measure ordinary NumPy operations with deployment checks, power and recovery."""
import argparse, collections, json, os, statistics as st, sys, time
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from trial import capture, need, sha, metrics, line
from matrix.build import PYTHON
LIB=PYTHON.parents[1]/'lib/python3.14/site-packages/numpy/_core/_multiarray_umath.cpython-314-aarch64-linux-gnu.so'
MASK=(2,8,15,4,9,16)
SIZES={512:80,128:320,256:8}
def config(order,mib):
    need(0<len(order)<=32 and set(order)<={'B','P','T','U'} and mib in SIZES,'unrecognized array trial')
    need(sha(LIB)=='46d900baf7e19ed465bb58a8d8cc51b1b54f13acff8299d7609c32a45d619358','NumPy change')
    return dict(order=order,mib=mib,cycles=SIZES[mib],files={p.name:sha(p)for p in
                [LIB,PYTHON,D/'case.py',D/'eyelinux_arrays.py']})
def command(tag,mib):
    return [str(PYTHON),'-I','-B',str(D/'case.py'),tag,str(mib),str(SIZES[mib])]
def masks(tag):
    if tag=='B':return []
    if tag=='U':return [list(range(18))]*6
    return [[i]for i in sorted(MASK[:3 if tag=='T' else 6])]
def validate(j,tag,mib):
    n=mib*1024**2//8
    loops=SIZES[mib]
    need(j['argv']==command(tag,mib),'wrong executable')
    v=json.loads(j['value'])
    need(v['numpy']=='2.5.5' and v['cycles']==loops and v['mib']==mib and v['tag']==tag and
         v['first_and_last']==6*n and v['final']==loops*2 and v['placement']==masks(tag),'bad array result')
    need(0<v['kernel']<j['end']-j['begin']-v['setup'] and 0<v['cpu']<18*v['kernel'],'bad timing')
    return dict(kernel=v['kernel'],cpu=v['cpu'],setup=v['setup'],GBps=7*mib*1024**2*loops*1e-9/v['kernel'])
def measure(trace,e,mib):
    j=e['job']
    d=[q for q in trace if j['begin']<=q['t']<=j['end']]
    need(d and e['code']=='H' and all(q['mode']=='H'for q in d),'wrong mode')
    v=metrics(trace,j,18)
    need(v['s']<11 and v['restored_s'] is not None,'cycle recovery')
    return dict(**validate(j,e['tag'],mib),**v)
def run(order,mib):
    plan=config(order,mib)
    env=dict(PATH='/usr/bin:/bin',HOME=str(Path.home()),LC_ALL='C',OPENBLAS_NUM_THREADS='1')
    with capture('arrays') as r:
        r.limit=75
        folder=r.folder
        line(r.log,event='plan',**plan)
        for tag in order:
            r.settle('H',4.5,55)
            mem=next(x for x in Path('/proc/meminfo').read_text().splitlines()if x.startswith('MemAvailable:'))
            need(int(mem.split()[1])>16<<20,'low headroom')
            pos=max(0,len(r.obs)-45)
            j=r.run(command(tag,mib),11,env=env)
            r.wait(j['begin']+18.25-time.monotonic(),lambda q:q['request']==q['applied']==2100)
            e=dict(event='arrays',tag=tag,code='H',job=j)
            m=measure(r.obs[pos:],e,mib)
            line(r.log,**e,metrics=m)
            print(tag,*(f'{k}={m[k]:.3f}'for k in ('s','kernel','GBps','cpu','J','equal_J','C')),flush=True)
        need(plan==config(order,mib),'program changed')
    report(folder)
def report(folder):
    first,p,*items,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    end=json.loads((folder/'complete').read_bytes())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    need(first['event']=='begin' and p==dict(event='plan',**config(p['order'],p['mib'])) and
         last['event']=='restored' and first['original']==last['mode'] and first['level']==last['level']
         and all(first['service'][k]==end[k]for k in ('MainPID','NRestarts')),'different service or inputs')
    need(all(t['ac'] and t['panel']==trace[0]['panel']>0 and max(t['C'],t['temp'])<75 and
             not any(t['events'].get(k)for k in ('down','hard','sensor-lost'))for t in trace),'environment')
    cases=[]
    groups=collections.defaultdict(list)
    for tag,e in zip(p['order'],(q for q in items if q['event']=='arrays'),strict=True):
        m=measure(trace,e,p['mib'])
        need(e['tag']==tag and e['metrics']==m,'replay mismatch')
        groups[tag].append(m)
        cases.append(dict(tag=tag,**m))
    totals={k:{n:st.median(x[n]for x in g if x[n]is not None)for n in g[0] if
               any(x[n]is not None for x in g)}for k,g in groups.items()}
    out=dict(metrics=totals,cases=cases,plan=p,peak_C=max(t['C']for t in trace),
             sources={n:sha(folder/n)for n in ('complete','events.jsonl','data.jsonl')})
    (folder/'report.json').write_text(json.dumps(out,allow_nan=False,indent=2)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('order',nargs='?',default='BUPTTPUB')
    p.add_argument('--mib',type=int,choices=list(SIZES),default=512)
    p.add_argument('--report',type=Path)
    o=p.parse_args()
    if o.report:report(o.report)
    else:run(o.order,o.mib)
