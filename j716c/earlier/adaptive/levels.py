"""Compare cooldowns, ceiling and work per joule on longer single-worker jobs.

No hardware access beyond the read-only observers and the same expiring
choice used by light/measure. All cases use the installed adaptive mode.
"""
import argparse, collections, json, os, statistics as st, sys, time
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import capture, c, need, sha, lab, metrics, line, validate_fixed, fixed_cmd
import mixed, decline

def schedule(order):
    need(0<len(order)<=24 and set(order)<=set('123'),'expected 3240, 3696 or 4044 MHz choices')
    return [c.BURSTS[int(d)]for d in order]

def command(kind):
    if kind=='mixed':return mixed.argv('H1',45)[1],1,60
    need(kind=='series','unknown application')
    return fixed_cmd('work',1)[0],4,34

def one(r,kind,lvl,idx,stamp):
    args,count,horizon=command(kind)
    start=len(r.obs)
    with decline.Observe(r):
        r.select('H')
        r.wait(5.3,lambda v:v['C']<57 and v['busy']<1.65 and v['high']==decline.STOCK and
               v['applied']==v['request']==2100 and v['state']=='ready',timeout=32)
        jobs=[]
        for i in range(count):
            job=r.run(args,52 if kind=='mixed' else 9)
            if kind=='series':validate_fixed(job,'work',1)
            jobs.append(job)
        end=max(jobs[0]['begin']+horizon+.14,jobs[-1]['end']+7.15)
        r.wait(max(0,end-time.monotonic()),lambda v:v['applied']==v['request']==2100 and
               v['high']==decline.STOCK and v['state']=='ready',timeout=42)
        need(stamp==c.SINGLE.stat().st_mtime_ns and c.single()==lvl,'temporary ceiling lost')
    event=dict(event='ceiling',level=lvl,i=idx,jobs=jobs,span=[start,len(r.obs)])
    fact=measure(kind,event,r.obs)
    line(r.log,**event,metrics=fact)
    print(idx+1,kind,lvl,*(f'{k}={fact[k]:.3f}'for k in ('s','speed','energy','efficiency','peak','hold_s')),flush=True)
def measure(kind,e,obs):
    i,j=e['span']
    samples=obs[i:j]
    jobs=e['jobs']
    lvl=e['level']
    args,count,horizon=command(kind)
    need(len(jobs)==count and all(q['argv']==args for q in jobs),'different work')
    a,b=jobs[0]['begin'],jobs[-1]['end']
    need(samples[0]['t']+4.9<=a<b and samples[-1]['t']>=max(a+horizon,b+7)
         and all(t['mode']=='H' and t['ac']==1 and t['panel']==samples[0]['panel']>0 and
                 1<min(t['C'],t['temp']) and max(t['C'],t['temp'])<76 and
                 -.5<t['age']<2.8 and t['request']in (2100,2304,2652,2964,lvl) and max(t['high'])<=lvl
                 and not any(t['events'].get(k)for k in ('hard','sensor-lost','down')) for t in samples),
         'unconfirmed trial conditions')
    need(samples[0]['high']==samples[-1]['high']==decline.STOCK and
         samples[-1]['request']==samples[-1]['applied']==2100,'limits not restored')
    live=[q for q in samples if a<q['t']<b]
    drops=decline.review(samples,lvl)
    m=dict(s=b-a,peak=max(q['C']for q in samples),hold_s=drops['seconds'],count=drops['count'],
           hot=sum(q['C']>=66 for q in drops['holds']),extra_pct=100*st.mean(x['request']>2964 for x in live))
    if kind=='mixed':
        x=mixed.measure(dict(tag='H1',code='H',job=jobs[0]),samples,45)
        m.update(speed=x['worker'],energy=x['cycle_system_J'],efficiency=x['blocks']/x['cycle_system_J'],
                 on_time=x['on_time'],timely_per_kJ=x['on_time']*1e3/x['cycle_system_J'],
                 p99_us=x['response_us_p99'],blocks=x['blocks'],base=x['base_W'])
    else:
        for q in jobs:validate_fixed(q,'work',1)
        x=metrics(samples,dict(begin=a,end=b),horizon)
        need(x['restored_s'] is not None and
             all(0<=n['begin']-prev['end']<.08 for prev,n in zip(jobs,jobs[1:])),'bad series timing')
        results=[json.loads(q['value']) for q in jobs]
        need(len({q['checksum']for q in results})==1,'fixed result changed')
        flop=sum(q['GFLOPs']for q in results)
        m.update(speed=flop/(b-a),energy=x['equal_J'],through=x['J'],base=x['base_W'],
                 checksum=results[0]['checksum'],efficiency=flop/x['equal_J'])
    return m
def run(kind,order):
    choices=schedule(order)
    need(not any(k in os.environ for k in ('VK_DRIVER_FILES','VK_ICD_FILENAMES','LD_LIBRARY_PATH','LD_PRELOAD')),
         'check graphics environment')
    with capture('levels-'+kind) as r:
        folder=r.folder
        r.limit=76
        original=c.single()
        need(c.WAKE.read_bytes()==b'1' and r.start=='adaptive' and original in c.BURSTS[1:4] and
             c.SINGLE.read_bytes()==str(c.BURSTS.index(original)).encode(),'expected stable automatic mode')
        line(r.log,event='plan',kind=kind,order=order,original=original,sources=mixed.sources())
        stamp=None
        try:
            for i,level in enumerate(choices):
                if stamp:need(c.SINGLE.stat().st_mtime_ns==stamp,'manual level change')
                r.select('S')
                r.wait(.62,lambda v:v['applied']==v['request']==2100 and v['C']<57 and v['high']==decline.STOCK)
                stamp=c.set_single(level,temporary=True)
                r.burst=level
                one(r,kind,level,i,stamp)
        finally:
            if stamp and c.SINGLE.stat().st_mtime_ns==stamp:
                c.set_single(original)
                line(r.log,event='unchanged-level',level=original)
            need(c.single()==original,'profile changed')
    report(folder)
def report(folder):
    begin,plan,*events,level,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    end=json.loads((folder/'complete').read_bytes())
    need(begin['event']=='begin' and last['event']=='restored' and last['mode']==begin['original']=='adaptive'
         and begin['level']==plan['original']==level['level']==last['level'] and level['event']=='unchanged-level'
         and plan['sources']==mixed.sources() and plan['event']=='plan'
         and all(end[k]==begin['service'][k]for k in ('MainPID','NRestarts')),'setup changed')
    items=[e for e in events if e['event']=='ceiling']
    choices=schedule(plan['order'])
    need([e['code']for e in events if e['event']=='selected']==list('SH')*len(items) and
         len(events)==3*len(items) and len(items)==len(choices) and all(q['ac']==1 and
         q['panel']==trace[0]['panel']>0 for q in trace),'incorrect test schedule')
    groups=collections.defaultdict(list)
    prev=0
    for idx,(e,lvl) in enumerate(zip(items,choices,strict=True)):
        i,j=e['span']
        need(prev<i<j<=len(trace) and all(q['mode']=='S' for q in trace[prev:i]) and
             idx==e['i'] and lvl==e['level'],'unexpected level')
        fact=measure(plan['kind'],e,trace)
        need(fact==e['metrics'],'replay mismatch')
        groups[str(lvl)].append(fact)
        prev=j
    need(prev==len(trace),'unexpected ending')
    def summary(values):
        med={k:st.median(x[k]for x in values) for k in values[0]}
        eff=sum(x['energy']*x['efficiency'] for x in values)/sum(x['energy'] for x in values)
        totals={k:sum(x[k]for x in values)for k in ('count','hot','hold_s','on_time') if k in values[0]}
        return dict(medians=med,total=totals,pooled_efficiency=eff)
    out=dict(plan=plan,cases=groups,metrics={lvl:summary(v)for lvl,v in groups.items()},
             max_C=max(x['C'] for x in trace),sources={p:sha(folder/p)for p in ('events.jsonl','data.jsonl','complete')})
    (folder/'report.json').write_text(json.dumps(out,allow_nan=False,indent=2)+'\n')
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('kind',choices=['mixed','series'],nargs='?')
    p.add_argument('order',nargs='?')
    p.add_argument('--report',type=Path)
    a=p.parse_args()
    if a.report:report(a.report)
    elif a.kind and a.order:run(a.kind,a.order)
    else:p.error('choose a workload and an order')
