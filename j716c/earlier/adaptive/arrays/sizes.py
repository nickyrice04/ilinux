"""Check where task dispatch costs more than it saves. Private NumPy process only."""
from pathlib import Path
import argparse,collections,contextlib,json,os,statistics as st,sys,time
D=Path(__file__).resolve().parent
SIZES=[1,4,8,16,24,32,48,64,96,128]
ORDERS=['BPT','PTB','TBP','TPB','PBT','BTP']
def schedule():
    return [(tag,i%2) for i,order in enumerate(ORDERS)for tag in order]
def iterations(size):
    return min(192,max(12,1024//size))
def points(direction):
    return SIZES[::-1] if direction else SIZES
def sample(tag,direction):
    import numpy as np
    sys.path.insert(0,str(D))
    import eyelinux_arrays as api
    # Intentionally bypass only the small-array fallback, in this child alone.
    api.CUTOFF=0
    data=[]
    ctx=contextlib.nullcontext()if tag=='B' else api.ArrayPool(6 if tag=='P' else 3)
    with ctx as pool:
        placement=pool.placement if pool else ()
        for size in points(direction):
            n=size*1024**2//8
            a=np.arange(n,dtype=np.float64)
            y=np.empty_like(a)
            z=np.empty_like(a)
            def step(i):
                a[0]=i
                if pool:
                    pool.copyto(y,a)
                    pool.scale(z,y,.75)
                    pool.add(y,a,z)
                else:
                    np.copyto(y,a,casting='no')
                    np.multiply(y,.75,out=z)
                    np.add(a,z,out=y)
            for i in range(4):step(i)
            loops=iterations(size)
            cpu=time.process_time()
            t=time.monotonic()
            for i in range(loops):step(i)
            dt=time.monotonic()-t
            total=time.process_time()-cpu
            if (a[0]!=loops-1 or not np.array_equal(z,a*.75) or not np.array_equal(y,a*1.75)):
                raise RuntimeError('final arrays changed')
            data.append(dict(mib=size,n=n,loops=loops,elapsed=dt,cpu=total))
            del a,y,z
    print(json.dumps(dict(placement=placement,version=np.__version__,tag=tag,data=data),allow_nan=False))
def configuration():
    return dict(source=sha(D/'sizes.py'),arrays=sha(D/'eyelinux_arrays.py'),
                runtime=sha(m.PYTHON),library=sha(m.LIB),orders=ORDERS,sizes=SIZES)
def cmd(tag,direction):
    return [str(m.PYTHON),'-I','-B',str(D/'sizes.py'),'--sample',tag,str(direction)]
def validate(trace,j,tag,direction):
    need(j['argv']==cmd(tag,direction),'different sweep')
    out=json.loads(j['value'])
    need(out['placement']==m.masks(tag) and out['tag']==tag and out['version']=='2.5.5','wrong NumPy option')
    result={}
    for size,v in zip(points(direction),out['data'],strict=True):
        count=iterations(size)
        need((v['mib'],v['n'],v['loops'])==(size,size*1024**2//8,count) and
             0<v['elapsed']<5 and 0<v['cpu']<8*v['elapsed'],'inconsistent sweep')
        result[str(size)]=v['elapsed']*1000/count
    a,b=j['begin'],j['end']
    d=[x for x in trace if a<=x['t']<=b]
    need(d and all(x['mode']=='H'for x in d) and sum(q['elapsed']for q in out['data'])<b-a<10,
         'work or mode changed')
    return result
def run():
    env=dict(PATH='/usr/bin:/bin',HOME=str(Path.home()),LC_ALL='C',OPENBLAS_NUM_THREADS='1')
    plan=configuration()
    m.config('BTP',128)
    with capture('array-size') as r:
        folder=r.folder
        r.limit=74
        line(r.log,event='plan',**plan)
        for tag,direction in schedule():
            r.settle('H',3,56)
            start=len(r.obs)-12
            j=r.run(cmd(tag,direction),10,env=env)
            r.wait(2.1,lambda v:v['request']==v['applied']==2100)
            x=validate(r.obs[start:],j,tag,direction)
            line(r.log,event='array_sweep',tag=tag,direction=direction,job=j,metrics=x)
            print(tag,direction,*(round(x[str(k)],4)for k in (4,16,32,128)),flush=True)
        need(configuration()==plan,'program changed')
    report(folder)
def report(folder):
    first,plan,*items,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    end=json.loads((folder/'complete').read_bytes())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    need(first['event']=='begin' and plan==dict(event='plan',**configuration()) and last['event']=='restored'
         and first['original']==last['mode'] and first['level']==last['level'] and
         all(first['service'][k]==end[k]for k in ('MainPID','NRestarts')),'service or control change')
    need(all(t['ac'] and t['panel']==trace[0]['panel']>0 and max(t['C'],t['temp'])<74 and
             not any(t['events'].get(k)for k in ('down','hard','sensor-lost'))for t in trace),'environment')
    by=collections.defaultdict(list)
    for (tag,d),e in zip(schedule(),(q for q in items if q['event']=='array_sweep'),strict=True):
        x=validate(trace,e['job'],tag,d)
        need(e['tag']==tag and e['direction']==d and e['metrics']==x,'sweep result changed')
        by[tag].append(x)
    med={k:{i:st.median(x[i]for x in g)for i in g[0]}for k,g in by.items()}
    out=dict(metrics=med,cases=by,plan=plan,unit='ms per copy, multiply and add sequence',
             peak_C=max(t['C']for t in trace),sources={n:sha(folder/n)for n in ('complete','events.jsonl','data.jsonl')})
    (folder/'report.json').write_text(json.dumps(out,allow_nan=False,indent=2)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    sel=p.add_mutually_exclusive_group(required=True)
    sel.add_argument('--sample',nargs=2,help=argparse.SUPPRESS)
    sel.add_argument('--run',action='store_true')
    sel.add_argument('--report',type=Path)
    o=p.parse_args()
    if o.sample:
        tag,d=o.sample
        if (tag,int(d)) not in schedule():raise SystemExit('bad sample')
        sample(tag,int(d))
    else:
        sys.path.insert(0,str(D.parent))
        from trial import capture,need,line,sha
        from arrays import measure as m
        if o.report:report(o.report)
        else:run()
