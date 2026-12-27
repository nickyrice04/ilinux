"""Replay observed CPU samples locally. No requests and no copied sensor inputs.
A retrospective estimate of qualification timing only, not measured performance.
"""
import json, os, sys, statistics as st, math
from pathlib import Path
D=Path(__file__).resolve().parent
ROOT=D.parent/'runs'
sys.path.insert(0,str(D.parent))
from trial import need,sha
import match

def rows(path):return list(map(json.loads,path.read_bytes().splitlines()))
def signal(q,rule=None):
    busy,top=q['busy'],q['top']
    demand=busy>=2.5 or (busy>=1.8 and top>=.45) or top>=.80
    hw=(1<min(q['C'],q['temp']) and max(q['C'],q['temp'])<60 and q['ac'] and q['panel']>0
        and 0<q['W']<24 and q['low']==[300]*3)
    early=bool(rule and hw and rule[0]<=busy<1.85 and top>=rule[1])
    return demand,busy>=5.5 or early
def points(v,rule):
    old=False
    result=[]
    for q in v:
        active,initial=signal(q,rule)
        result.append(initial or (active and old))
        old=active
    return result
def duration(v,rule):
    # Neither model changes clocks here. Mark two samples of light load
    # after each demand, to estimate a conservative dwell for added requests.
    actions=points(v,rule)
    times=[b['t']-a['t']for a,b in zip(v,v[1:])]+[.095]
    return sum(dt for i,dt in enumerate(times) if any(actions[max(i-1,0):i+1]))
def replay(path):
    directory=ROOT/path
    need((directory/'complete').exists(),'source incomplete')
    summary=json.loads((directory/'report.json').read_bytes())
    need(all(sha(directory/k)==v for k,v in summary['hashes'].items()),'digest mismatch')
    data=rows(directory/'data.jsonl')
    items=[r for r in rows(directory/'events.jsonl') if r['event']=='matched']
    # Only observed stock runs qualify here. The response of the other policy
    # could otherwise change our workload duration and observed power.
    samples=[]
    for e in items:
        if e['code']!='S':continue
        a,b=e['job']['begin'],e['job']['end']
        need(e['metrics']['rates']==match.result(e['job'],e['op'],e['workers']),'different case')
        live=[r for p,r in zip(data,data[1:]) if a<p['t']<r['t']<b and .08<r['t']-p['t']<.13]
        pre=[r for r in data if a-4.05<=r['t']<a]
        need(len(live)>=2 and len(pre)>32 and all(r['high']==[1992,1992,1980] for r in live+pre),
             'expected cool stock traces')
        samples.append((e['op'],live,pre,a,b))
    summary={}
    for rule in [None,(.84,.45),(.86,.56),(.89,.65),(.89,.76),(.95,.76)]:
        def estimate(s):
            times=[]
            for _,live,pre,a,b in s:
                flags=points(live,rule)
                times.append(next((q['t']-a for q,f in zip(live,flags) if f),b-a))
            return dict(n=len(times),median_s=st.median(times),at_150ms=sum(t<=.150 for t in times),
                        at_300ms=sum(t<=.3 for t in times),p90_s=sorted(times)[math.ceil(.9*len(times))-1])
        pre=sum(b[-1]['t']-b[0]['t'] for _,_,b,_,_ in samples)
        idle=sum(duration(b,rule)for _,_,b,_,_ in samples)
        summary[str(rule)]=dict(all=estimate(samples),
                compute=estimate([q for q in samples if q[0] not in ('syscall','pingpong')]),
                before_s=pre,before_requested_s=idle,before_pct=100*idle/pre)
    return dict(source=directory.name,sha256=sha(directory/'report.json'),results=summary)

if __name__=='__main__':
    os.umask(0o077)
    results=[replay(args)for args in sys.argv[1:]]
    for r in results:
        print(r['source'])
        for k,v in r['results'].items():
            t=v['compute']
            print(k,t['n'],*(round(t[key],3)for key in ('median_s','p90_s','at_150ms','at_300ms')),
                  round(v['before_pct'],3))
    if results:
        dest=ROOT/('replay-'+results[0]['source']+'.json')
        dest.write_text(json.dumps(results,indent=2,allow_nan=False)+'\n')
