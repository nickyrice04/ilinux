"""Reconcile ordinary 15- and 18-worker pairs across all repeated CPU decoding comparisons."""
from pathlib import Path
import collections,sys,json
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent.parent))
from gains import compare
from gains.apps import stalls
from gains.compare import b,need

LABELS={'decode':'t{}-default','latency':'free/normal/{}','binding':'free/orig-t{}-default'}
METRICS=('rate','s','p99_ms','J','equal_J')
def collect():
    entries={}
    changes=collections.defaultdict(list)
    totals={k:collections.Counter() for k in (15,18)}
    joint=0
    for p in sorted(b.RUNS.glob('*/report.json')):
        folder=p.parent
        tag=folder.name.split('-')[0]
        if tag not in LABELS:continue
        d=b.read(p)
        if len(d['order'])<2:continue
        names={n:LABELS[tag].format(n)for n in totals}
        if not all(k in d['medians'] for k in names.values()):continue
        detail=stalls.parse(folder.name)
        summary=compare.compare(folder.name,names[18])
        delta=summary['differences'][names[15]]
        with (folder/'events.jsonl').open()as stream:
            plan=json.loads(next(stream))['plan']
        positions,steps,reps=plan['args']
        count=len(d['order'])
        for n,name in names.items():
            item=detail['by_worker'][name]
            need(item['count']==steps*reps*count,'step total')
            totals[n].update({k:item[k]for k in ('count','over20','total_ns','slow_ns')})
        byblock=[{}for _ in d['order']]
        for v in d['cases']:
            byblock[v['i']][v['label']]=v['stats']
        for group in byblock:
            a,z=group[names[18]],group[names[15]]
            need(a['check']==z['check'],'token output')
            for metric in METRICS:changes[metric].append(100*(z[metric]/a[metric]-1))
        joint+=delta['joint']
        entries[folder.name]=dict(pairs=count,window=d['window'],prompt=positions,steps=steps,repetitions=reps,
                                  joint=delta['joint'],pct={k:delta[k]['pct'] for k in METRICS},
                                  hashes=detail['receipt']['files'])
    need(entries and len(changes['rate'])==sum(v['pairs']for v in entries.values()),'pair totals')
    return dict(series=len(entries),pairs=len(changes['rate']),joint=joint,
                paired_pct={k:compare.describe(vals)for k,vals in changes.items()},
                steps={str(n):dict(data)for n,data in totals.items()},entries=entries)
if __name__=='__main__':
    if sys.argv[1:] not in ([],['--save']):raise SystemExit('Use --save to record the comparison.')
    result=collect()
    dest=b.RUNS/'workers.json'
    if sys.argv[1:]:b.write(dest,result)
    elif dest.exists():need(result==b.read(dest),'new data or changed comparisons')
    for name,entry in result['entries'].items():
        print(name,entry['joint'],'of',entry['pairs'],'faster and lower energy on both measures')
    print(b.compact({k:v for k,v in result.items()if k!='entries'}))
