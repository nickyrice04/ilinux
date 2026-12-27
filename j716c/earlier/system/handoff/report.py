"""Check that each timing uses the selected patch and paired artificial events."""
import json
import math
from pathlib import Path
import statistics as stat
import hashlib
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import build

RUNS=('021325-cold','021332-raised','021337-stock','021341-racing')
def need(v):
    if not v:raise ValueError('incompatible handoff trial')
def measure(digest,rec,scenario):
    need(rec['source']==digest and rec['role']=='measure_guest.py' and rec['profile']=='balanced')
    job=rec['job']
    need(job['result']['scenario']==scenario)
    u=job['finished']['usage']
    need(not any(u['pids.events'].values()) and not any(u['memory.events'].values()))
    rows=job['result']['rows']
    arms=['original','watch']+(['fallback'] if scenario=='cold' else [])
    n={'cold':4,'racing':10,'raised':24,'stock':24}[scenario]
    m=len(arms)
    need(len(rows)==m*n)
    paired={a:[] for a in arms}
    for i in range(n):
        group=rows[i*m:(i+1)*m]
        need([r['mode'] for r in group]==(arms[::-1] if i%2 else arms))
        need(len(set((r['delay_ms'],r['manager_ms']) for r in group))==1)
        for r in group:
            need(r['name']==scenario and 0<=r['delay_ms']<=1000 and 0<=r['manager_ms']<=1000 and
                 type(r['rose_after']) is bool and (not r['rose_after'] or r['mode']=='original') and
                 0<r['elapsed_ms']<6000 and 0<r['cpu_us']<50000)
            paired[r['mode']].append(r)
    def avg(seq):
        return round(stat.mean(seq),3)
    scores={}
    for a,v in paired.items():
        t=[r['elapsed_ms'] for r in v]
        scores[a]=dict(n=n,mean_ms=avg(t),p95_ms=round(sorted(t)[math.ceil(.95*n)-1],3),
            mean_thread_us=avg(r['cpu_us'] for r in v),
            early_returns=sum(r['rose_after'] for r in v),
            faster_than_original=sum(x['elapsed_ms']<y['elapsed_ms'] for x,y in zip(v,paired['original'])))
    return scores
def report():
    tag=hashlib.sha256(build.patch().encode()).hexdigest()
    records={}
    for name in RUNS:
        sc=name.split('-')[1]
        path=ROOT/'evidence'/('20261222-'+name+'.json')
        records[sc]=measure(tag,json.loads(path.read_bytes()),sc)
    return dict(source=tag,scenarios=records)
if __name__=='__main__':print(json.dumps(report(),indent=1))
