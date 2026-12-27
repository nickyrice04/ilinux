"""Alternate bounded requester timings on AC, with output checks and automatic restore."""
import argparse, collections, json, os, statistics as st, sys, time
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from trial import capture,need,line,c,sha,fixed_cmd,metrics,validate_fixed
import decline, levels, mixed, match
from cadence import build, bursts

ORDER='ABCBCACBACABBACACB'
TIMES=dict(zip('ABC',c.TIMINGS,strict=True))
def plan(kind,order):
    need(1<=len(order)<=36 and set(order)<=set(TIMES) and kind in ('fma','work','mixed','series','bursts'),
         'bad timing test')
    return [TIMES[key]for key in order]
def score(kind,e,trace,inputs=None):
    jobs=e['jobs']
    i,j=e['span']
    rows=trace[i:j]
    need(e['level']==3696 and rows and all(x['panel']==rows[0]['panel']>0 and x['ac']==1 and
         x['mode']=='H' and x['request']in (2100,2304,2652,2964,3696) and max(x['high'])<=3696
         and 1<min(x['C'],x['temp'])<=max(x['C'],x['temp'])<73 and -.5<x['age']<2.8 and
         not any(x['events'].get(k)for k in ('sensor-lost','down','hard'))for x in rows),
         'unconfirmed conditions')
    need(rows[-1]['high']==decline.STOCK and rows[-1]['request']==rows[-1]['applied']==2100 and
         rows[-1]['state']=='ready','no return to stock')
    if kind=='bursts':return bursts.score(e,rows,inputs)
    if kind in ('series','mixed'):
        return levels.measure(kind,e,trace)
    job,=jobs
    a,b=job['begin'],job['end']
    drops=decline.review(rows,3696)
    if kind=='work':
        validate_fixed(job,kind,1)
        r=metrics(rows,job,17)
        need(r['restored_s'] is not None,'no recovery')
        return dict(s=b-a,speed=json.loads(job['value'])['rate'],energy=r['equal_J'],through=r['J'],
                    peak=r['C'],return_s=r['restored_s'],hold_s=drops['seconds'])
    r=match.score(rows,dict(job=job,op='fma',workers=1,code='H'))
    return dict(s=b-a,speed=r['rates']['fma 1T'],request_s=r['request_s'],
                raised_s=r['raised_s'],peak=r['peak_C'],limit=r['peak_MHz'],return_s=r['restored_s'],
                hold_s=drops['seconds'])
def run(kind,order):
    choices=plan(kind,order)
    need(not any(k in os.environ for k in ('VK_DRIVER_FILES','VK_ICD_FILENAMES','LD_LIBRARY_PATH','LD_PRELOAD')),
         'check environment')
    need(c.TIMING.is_file(),'optional timing component not installed')
    with capture('cadence-'+kind)as r:
        r.limit=73
        folder=r.folder
        original=c.timing()
        need(c.TIMING.read_bytes()==str(c.TIMINGS.index(original)).encode() and c.selection()=='adaptive'
             and c.WAKE.read_bytes()==b'1' and c.single()==3696,'need selected daily mode')
        stime=c.SINGLE.stat().st_mtime_ns
        inputs=bursts.source() if kind=='bursts' else None
        line(r.log,event='plan',kind=kind,order=order,original=original,sources=mixed.sources(),
             requester=sha('/usr/local/lib/eyelinux-cpu-cadence.py'),args=match.config(),inputs=inputs)
        stamp=None
        try:
            for idx,choice in enumerate(choices):
                if stamp:need(stamp==c.TIMING.stat().st_mtime_ns,'manual override')
                r.select('S')
                r.wait(.55,lambda v:v['high']==decline.STOCK and v['C']<57 and v['applied']==v['request']==2100)
                stamp=c.set_timing(choice,temporary=True)
                x=len(r.obs)
                with decline.Observe(r):
                    r.select('H')
                    r.wait(5.25 if kind!='fma' else 3.5,lambda v:v['high']==decline.STOCK and
                           v['request']==v['applied']==2100 and v['state']=='ready' and v['C']<57
                           and v['busy']<1.7,timeout=24)
                    if kind=='bursts':
                        jobs=bursts.run(r,idx,inputs)
                        period=bursts.HORIZON
                    else:
                        if kind=='fma':args,n,period=match.work('fma',1),1,0
                        elif kind=='work':args,n,period=fixed_cmd('work',1)[0],1,17
                        else:args,n,period=levels.command(kind)
                        jobs=[r.run(args,52 if kind=='mixed' else 11)for _ in range(n)]
                    a,b=jobs[0]['begin'],jobs[-1]['end']
                    end=max(a+period,b+(3 if kind=='fma' else 7))+.15
                    r.wait(max(.1,end-time.monotonic()),lambda v:v['applied']==v['request']==2100 and
                           v['high']==decline.STOCK and v['state']=='ready',timeout=40)
                    need(c.TIMING.stat().st_mtime_ns==stamp and choice==c.timing() and
                         c.SINGLE.stat().st_mtime_ns==stime,'control expired or changed')
                e=dict(event='timing',i=idx,option=choice,level=r.burst,jobs=jobs,span=[x,len(r.obs)])
                fact=score(kind,e,r.obs,inputs)
                line(r.log,**e,metrics=fact)
                print(idx+1,kind,choice,*(f'{k}={v:.3f}'for k,v in fact.items()if v is not None and k in
                      ('s','speed','energy','peak','hold_s','request_s','return_s')),flush=True)
        finally:
            if stamp and c.TIMING.stat().st_mtime_ns==stamp:
                c.set_timing(original)
            need(c.timing()==original,'timing changed')
            line(r.log,event='timing-restored',choice=original)
    report(folder)

def report(folder):
    begin,manifest,*events,rest,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    end=json.loads((folder/'complete').read_bytes())
    import hashlib
    need(begin['event']=='begin' and last['event']=='restored' and last['mode']==begin['original']=='adaptive'
         and begin['level']==last['level']==3696 and manifest['sources']==mixed.sources() and
         manifest['requester']==hashlib.sha256(build.assemble()[0]).hexdigest() and
         manifest['args']==match.config() and manifest['event']=='plan' and rest['event']=='timing-restored' and
         rest['choice']==begin['timing']==manifest['original'] and
         all(end[k]==begin['service'][k]for k in ('MainPID','NRestarts')),'inconsistent settings')
    choices=plan(manifest['kind'],manifest['order'])
    inputs=bursts.source() if manifest['kind']=='bursts' else None
    need(inputs==manifest.get('inputs'),'changed intermittent job inputs')
    items=[e for e in events if e['event']=='timing']
    need(len(items)==len(choices) and len(events)==len(items)*3 and
         [q['code'] for q in events if q['event']=='selected']==list('SH')*len(items) and
         all(row['panel']==trace[0]['panel']>0 and row['ac']==1 for row in trace),'unexpected schedule')
    prev=0
    groups=collections.defaultdict(list)
    for idx,(e,k) in enumerate(zip(items,choices,strict=True)):
        i,j=e['span']
        need(prev<i<j<=len(trace) and all(q['mode']=='S' for q in trace[prev:i]) and
             idx==e['i'] and k==e['option'],'change of setting')
        fact=score(manifest['kind'],e,trace,inputs)
        need(fact==e['metrics'],'result did not replay')
        groups[k].append(fact)
        prev=j
    need(prev==len(trace),'incomplete test')
    if inputs:bursts.confirm(groups)
    def summary(v):
        med={k:st.median(x[k]for x in v if x[k]!=None)for k in v[0]if any(x[k]!=None for x in v)}
        return dict(medians=med,n=len(v),max_C=max(x['peak']for x in v),hold_s=sum(x['hold_s'] for x in v),
                    no_rise=sum(x.get('limit',0)==1992 for x in v),
                    on_time=sum(x['on_time'] for x in v)if 'on_time'in med else None,
                    blocks_per_J=sum(x['blocks']for x in v)/sum(x['energy']for x in v)if 'blocks'in med else None)
    result=dict(plan=manifest,cases=groups,metrics={k:summary(v)for k,v in groups.items()},
                sources={p:sha(folder/p)for p in ('events.jsonl','complete','data.jsonl')})
    (folder/'report.json').write_text(json.dumps(result,allow_nan=False,indent=2)+'\n')
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('kind',choices=['fma','work','series','mixed','bursts'],nargs='?')
    p.add_argument('order',default=ORDER,nargs='?')
    p.add_argument('--report',type=Path)
    a=p.parse_args()
    if a.report:report(a.report)
    elif a.kind:run(a.kind,a.order)
    else:p.error('choose a job or report')
