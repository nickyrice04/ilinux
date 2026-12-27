#!/usr/bin/python3 -IB
"""Cross-check elapsed time, live editor work and total AC energy at two build widths."""
from pathlib import Path
import argparse
import json
import math
import statistics as st
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import analysis as a
from analysis import energy,check


def load(path):
    audit=a.read(path)
    settings=json.loads((path/'input.json').read_bytes())
    def rows(name):return list(map(json.loads,(path/name).read_bytes().splitlines()))
    return dict(path=path.name,plan=settings,rows=rows('rows.jsonl'),trace=rows('meter.jsonl'),audit=audit)


def p95(items):
    return sorted(items)[math.ceil(.95*len(items))-1]


def inspect(left,right):
    base=left['plan']
    x,y=(r['plan']['task']['jobs'] for r in [left,right])
    check(1<=x<y<=18,'order the two widths from smallest to largest')
    check(base['order']=='ABBABAAB' and base['task']['companion'] is True,'companion runs only')
    check(dict(base,task=dict(base['task'],jobs=y))==right['plan'],'different settings or code')
    issues=[]
    for r in (left,right):
        check(len(r['rows'])==8,'incomplete trace')
        n=r['plan']['task']['jobs']
        if not r['audit']['complete']:issues.append('paired quality gate at '+str(n))
        check(all(v['output']['outputs']==left['rows'][0]['output']['outputs'] and
              v['output']['threads']==n and v['output']['passes']==base['task']['passes'] and
              v['mode']==base['order'][i] for i,v in enumerate(r['rows'])),'changed build')
        check(all(m['panel']==left['trace'][0]['panel'] for m in r['trace']),'screen brightness')
    result={f'{n}{k}':[] for n in (x,y) for k in 'AB'}
    for i in range(0,8,2):
        jobs=[(r,r['rows'][j]) for r in (left,right) for j in (i,i+1)]
        common=max(row['s'] for r,row in jobs)+6
        idle=[]
        temps=[]
        for run,row in jobs:
            begin=row['start']
            end=begin+common
            n=run['plan']['task']['jobs']
            label=f"{n}{row['mode']}"
            samples=run['trace']
            check(end<=samples[-1]['t'] and
                  all(q['start']<=begin or q['start']>end for q in run['rows']),'window crosses next job')
            values=energy.integrate(samples,begin,end)
            times=a.foreground_ms(row)
            idle.append(energy.integral(samples,'W',begin-4,begin)/4)
            temps.append(row['initial'])
            if values['disagreement']>4:issues.append(f'meter mismatch pair {i//2+1}, {label}')
            peak=max(max(s['C'],s['temp']) for s in samples if begin<=s['t']<end)
            result[label].append(dict(window=common,seconds=row['s'],system_J=values['system'],
                 net_J=values['net'],syntax_ms=times,syntax_total=sum(times),peak_C=peak,
                 child_cpu=a.compile_cpu(row)))
        if max(idle)-min(idle)>1.8:issues.append(f'initial power pair {i//2+1}')
        if max(temps)-min(temps)>3:issues.append(f'initial temperature pair {i//2+1}')
    stats={}
    for label,rows in result.items():
        editor=[t for q in rows for t in q['syntax_ms']]
        check(len(rows)==4 and len(editor)==24,'editor workload')
        stats[label]={k:st.mean(q[k] for q in rows) for k in
                      ['seconds','system_J','net_J','syntax_total','peak_C','child_cpu']}
        stats[label].update(p95_ms=p95(editor),max_ms=max(editor))
    return dict(labels=[left['path'],right['path']],stats=stats,detail=result,issues=issues,
                design='Separate runs for job counts. Only the A/B affinity order was balanced within each run.')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('low',type=Path)
    ap.add_argument('high',type=Path)
    ap.add_argument('--json',action='store_true')
    opts=ap.parse_args()
    report=inspect(load(opts.low),load(opts.high))
    if opts.json:print(json.dumps(report,indent=2,allow_nan=False))
    else:
        for k,v in report['stats'].items():
            print(f'{k:>4}',*(key+' %.2f'%val for key,val in v.items()))
        print(report['design'])
        print('Flags',report['issues'])
