"""Paired differences from the completed, interleaved studies, with all block medians shown."""
from pathlib import Path
import argparse,sys,statistics as st,math,json
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import benchkit as b
from benchkit import need

def describe(xs):
    return dict(n=len(xs),med=st.median(xs),lo=min(xs),hi=max(xs),
                positive=sum(x>0 for x in xs),negative=sum(x<0 for x in xs))
def paired(q,base=None):
    order=q['order']
    base=base or q['base']
    by={}
    for e in q['cases']:
        v=by.setdefault(e['i'],{})
        need(e['label']not in v,'repeated label')
        v[e['label']]=e['stats']
    need(list(by)==list(range(len(order)))and base in order[0]and
         all(list(r)==order[i]and set(r)==set(order[0])for i,r in by.items()),'case mismatch')
    labels=[k for k in order[0]if k!=base]
    diff={}
    for label in labels:
        blocks=[(r[base],r[label]) for r in by.values()]
        entries={}
        for key in q['medians'][base]:
            if not all(key in x and type(x[key])in (float,int) for pair in blocks for x in pair):continue
            d=[z[key]-a[key]for a,z in blocks]
            metrics=dict(delta=describe(d))
            if all(a[key]>0 for a,z in blocks):
                metrics['pct']=describe([100*(z[key]/a[key]-1)for a,z in blocks])
            entries[key]=metrics
        if all(k in entries for k in ('J','s','equal_J')):
            entries['joint']=sum(z['s']<a['s']and z['J']<a['J']and z['equal_J']<a['equal_J']for a,z in blocks)
            entries['sum_pct']={k:100*(sum(z[k] for a,z in blocks)/sum(a[k]for a,z in blocks)-1)
                         for k in ('J','s','equal_J')}
        diff[label]=entries
    return dict(name=q['name'],n=len(order),base=base,window=q['window'],medians=q['medians'],differences=diff)

def path(key):
    root=b.RUNS
    if (root/key/'report.json').is_file():return root/key
    f=root/(key+'.txt')
    if f.exists():
        d=Path(f.read_text().splitlines()[0])
        need(d.parent==root and (d/'report.json').exists(),'no completed report')
        return d
    dirs=[p.parent for p in root.glob(key+'-*/report.json')]
    need(len(dirs)==1,'use full name')
    return dirs[0]
def compare(name,base=None):
    p=path(name)
    r=b.read(p/'report.json')
    need(r['receipt']==b.read(p/'complete'),'receipt')
    return paired(r,base)
def table(name,base,columns,percent):
    v=compare(name,base)
    print(v['name'],v['n'],'blocks,',v['window'],'s window, medians'if not percent else 's window, paired % [min,max]')
    print('condition',*columns)
    for k,a in v['medians'].items():
        row=[]
        for key in columns:
            row.append('-')
            if k==v['base']or not percent:
                if key in a:row[-1]=f'{a[key]:.4g}'
            else:
                stat=v['differences'][k].get(key,{}).get('pct')
                if stat is not None:row[-1]=f"{stat['med']:+.1f}[{stat['lo']:+.1f},{stat['hi']:+.1f}]"
        print(k,*row)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('keys',nargs='+')
    p.add_argument('--base')
    p.add_argument('--metrics',default='s,J,equal_J,rate,p99_ms,cpu_s,peak_C')
    p.add_argument('--paired',action='store_true')
    p.add_argument('--json',action='store_true')
    args=p.parse_args()
    for key in args.keys:
        if args.json:print(b.compact(compare(key,args.base)))
        else:table(key,args.base,args.metrics.split(','),args.paired)
