"""On AC, compare bounded one-thread allowances without changing the all-core policy."""
import argparse,json,sys,time,statistics as st
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from trial import capture,need,c,lab,metrics,line,validate_fixed,fixed_cmd,MODEL,recover
from light import builds

def summarize(rows,tests,level,kind,code='H'):
    a,b=tests[0]['begin'],tests[-1]['end']
    d=[q for q in rows if a<=q['t']<=b]
    need(d and level in c.BURSTS and all(q['mode']==code and q['ac']==1 and q['C']<73 and
         q['request'] in (2100,2304,2652,2964,level) and max(q['high'])<=max(2964,level) for q in d),'clock bounds')
    if code=='S':need(not level and all(q['request']==2100 and q['high']==[1992,1992,1980]for q in d),'stock drift')
    if kind in builds.OPTIONS:
        data=metrics(rows,dict(begin=a,end=b),17)
        data.update(builds.checked(tests,kind))
    elif kind in ('work','heavy'):
        job,=tests
        validate_fixed(job,'work',18 if kind=='heavy' else 1)
        if kind=='heavy':
            need(all(q['request']<=2964 and max(q['high'])<=2964 for q in d),'unexpected parallel allowance')
        data=metrics(rows,job,17)
        data.update(rate=json.loads(job['value'])['rate'])
    else:
        values=[]
        for job in tests:
            n=1
            need(job['argv']==lab.cpubench(n,'fma'),'benchmark arguments')
            x=json.loads(job['value'])
            lab.validate(job['argv'],x)
            values.append(x['aggregate_median'])
        target=MODEL[f'fma {n}T']['median']
        data=dict(s=b-a,cold=values[0],last=st.median(values[-3:]),
              cold_pct=100*values[0]/target,last_pct=100*st.median(values[-3:])/target,
              C=max(q['C'] for q in d),**recover(rows,a,b))
    extra=[q for q in d if q['request']>2964]
    data.update(max_MHz=max(max(q['cur'])for q in d),extra_pct=100*len(extra)/len(d),
                peak_power=max(q['W']for q in d),floor300_pct=100*st.mean(max(q['low'])==300 for q in d))
    need(data['restored_s'] is not None,'no stock recovery')
    return data

def trial(kind,order):
    need(0<len(order)<=40 and set(order)<=set('S012345'),'bad allowance')
    if kind in builds.OPTIONS:builds.verify()
    need(c.WAKE.read_bytes()==b'1' and c.SINGLE.exists(),'response and single-thread option required')
    with capture('light-'+kind) as r:
        r.limit=73
        original=c.single()
        line(r.log,event='level-initial',level=original,t=time.monotonic())
        stamp=None
        try:
            for case in order:
                code='S' if case=='S' else 'H'
                value=0 if case=='S' else c.BURSTS[int(case)]
                if stamp:need(stamp==c.SINGLE.stat().st_mtime_ns,'level changed')
                r.select('S')
                r.wait(.6,lambda v:v['applied']==2100 and v['request']==2100 and v['C']<59)
                stamp=c.set_single(value,temporary=True)
                r.burst=value
                if code!='S':r.select(code)
                r.wait(4.8,lambda v:v['C']<59 and v['busy']<1 and v['high']==[1992,1992,1980] and
                       v['low']==[300,300,300] and v['request']==2100,timeout=65)
                jobs=[]
                if kind in builds.OPTIONS:
                    cmd=builds.command(kind)
                    for _ in range(4):jobs.append(r.run(cmd,6))
                elif kind in ('work','heavy'):
                    cmd,h=fixed_cmd('work',18 if kind=='heavy' else 1)
                    jobs.append(r.run(cmd,12))
                else:
                    cmd=lab.cpubench(1,'fma')
                    for _ in range(5):jobs.append(r.run(cmd,5))
                a,b=jobs[0]['begin'],jobs[-1]['end']
                end=max(a+17,b+7) if kind!='fma' else b+4
                r.wait(end-time.monotonic()+.2,lambda v:v['request']==v['applied']==2100)
                need(c.SINGLE.stat().st_mtime_ns==stamp and c.single()==value,'profile changed')
                data=summarize(r.obs,jobs,value,kind,code)
                line(r.log,event='light',case=case,code=code,level=value,jobs=jobs,kind=kind,metrics=data)
                print(case,value,*(f'{k}={v:.2f}' for k,v in data.items() if k in
                      ('s','rate','J','equal_J','cold_pct','last_pct','C','extra_pct','max_MHz','restored_s')and v is not None),flush=True)
        finally:
            if stamp and c.SINGLE.stat().st_mtime_ns==stamp:
                c.set_single(original)
                line(r.log,event='level-restored',level=original,t=time.monotonic())

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('kind',choices=['work','fma','heavy',*builds.OPTIONS])
    p.add_argument('order')
    opt=p.parse_args()
    trial(opt.kind,opt.order)
