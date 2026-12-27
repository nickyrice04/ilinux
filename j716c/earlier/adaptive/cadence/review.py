"""Paired effects against the same standard timing using the audited cases."""
import json, math, os, statistics as st, sys
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from trial import need,sha
from cadence.compare import TIMES,ORDER
from cadence.bursts import ORDER as BURSTS
RUNS=D.parent/'runs'
TASKS={'fma':('fma',ORDER),'short':('work',ORDER),'series':('series',ORDER),'mixed':('mixed',ORDER),
       'bursts':('bursts',BURSTS),'fma2':('fma',ORDER*2)}
def summarize(series):
    a=list(series)
    need(a and all(math.isfinite(x) for x in a),'not a numeric series')
    x,y,z=st.quantiles(a,n=4,method='inclusive')
    return dict(n=len(a),q1=x,median=y,q3=z,low=min(a),high=max(a),mean=st.mean(a))
def pairs(a,b,k):
    need(len(a)==len(b)>0,'incomplete sequence')
    changes=[y[k]/x[k]-1 for x,y in zip(a,b,strict=True)]
    result=summarize(changes)
    result.update(higher=sum(q>0 for q in changes),lower=sum(q<0 for q in changes))
    return result
def contrast(key,report):
    p=report['plan']
    kind,order=TASKS[key]
    need((p['kind'],p['order'])==(kind,order) and p['original']=='standard','different design')
    labels={TIMES[k]for k in order}
    need(all({TIMES[l]for l in order[i:i+len(labels)]}==labels for i in range(0,len(order),len(labels))),
         'groups differ')
    cases=report['cases']
    ordinary=cases['standard']
    need(set(cases)==labels and all(len(s)*len(labels)==len(order)for s in cases.values()),'missing cases')
    compare=('speed',)if kind=='fma' else ('speed','energy','p99_us','efficiency') if kind=='mixed'else \
        ('s','energy','tiny_s','medium_s','longer_s','serial_s','parallel_s')if kind=='bursts'else('s','energy','through')
    outcomes={}
    for mode,g in cases.items():
        out=dict(n=len(g),max_C=max(row['peak']for row in g),hold_s=sum(row['hold_s'] for row in g),
                 medians=report['metrics'][mode]['medians'])
        if mode!='standard':
            out['paired_fraction']={k:pairs(ordinary,g,k)for k in compare}
        if kind in ('fma','bursts'):
            if kind=='fma':
                out['first_increase_s']=summarize(row['raised_s']for row in g if row['raised_s'] is not None)
                out['missed']=sum(row['raised_s'] is None for row in g)
            else:
                out['raised']=sum(row['raised']for row in g)
                out['extra']=sum(row['extra']for row in g)
        if kind=='mixed':
            out['on_time']=sum(row['on_time']for row in g)
            out['blocks_per_J']=sum(row['blocks']for row in g)/sum(row['energy']for row in g)
        outcomes[mode]=out
    return outcomes
def read(names,receipts):
    need(set(names)==set(TASKS),'missing inputs')
    records={}
    requesters=set()
    for key,f in names.items():
        path=RUNS/f
        need(path.name==f and path.is_dir() and not path.is_symlink(),'different folder')
        digest=sha(path/'report.json')
        need(receipts[f]['summary_sha256']==digest and receipts[f]['reader']=='cadence/compare.py',
             'replay does not match')
        report=json.loads((path/'report.json').read_bytes())
        need(set(report['sources'])=={'complete','data.jsonl','events.jsonl'} and
             all(sha(path/x)==h for x,h in report['sources'].items()),'changed measurement')
        requesters.add(report['plan']['requester'])
        records[key]=dict(folder=f,digest=digest,results=contrast(key,report))
    need(len(requesters)==1,'changed requester')
    return dict(requester=requesters.pop(),measurements=records)
if __name__=='__main__':
    os.umask(0o077)
    if len(sys.argv)!=2:raise SystemExit('Use a local timing input list under adaptive/runs.')
    f=Path(sys.argv[1])
    need(f.resolve().parent==RUNS and f.name.startswith('timings-') and f.suffix=='.json','local source')
    out=read(json.loads(f.read_bytes()),json.loads((RUNS/'audit.json').read_bytes())['verified'])
    dest=f.with_suffix('.report.json')
    dest.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    print(dest)
