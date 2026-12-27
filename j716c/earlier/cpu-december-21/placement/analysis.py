#!/usr/bin/python3 -IB
"""Reconstruct paired time and two whole-laptop energy measures from raw samples."""
from pathlib import Path
import argparse,json,math,statistics as st,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'ai'))
import energy
from report import check

def intersect(rows,start,stop):
    # Interpolate the running time counters instead of rounding to a sample.
    def lookup(t):
        for x,y in zip(rows,rows[1:]):
            if x['t']<=t<=y['t']:
                return x['cpu_s']+(y['cpu_s']-x['cpu_s'])*(t-x['t'])/(y['t']-x['t'])
        raise ValueError('CPU counter coverage')
    return lookup(stop)-lookup(start)

def foreground_ms(row):
    x=row['output']['foreground']
    check(x['mask']==list(range(18)) and x['nice']==0,'wrong foreground environment')
    checks=x['checks']
    check([q['file'] for q in checks]==[12,14]*3,'foreground workload')
    end=.15
    for q in checks:
        check(q['at']>=end and 0<q['seconds']<=8,'syntax check order')
        check(0<q['cpu']<=q['seconds']+.05,'foreground CPU accounting')
        end=q['at']+q['seconds']
    check(end<=row['s'],'foreground interval')
    return [q['seconds']*1000. for q in checks]


def compile_cpu(row):
    # A process outside bubblewrap may account only for the bwrap parent.
    # The worker recorded RUSAGE_CHILDREN after waiting for every compiler
    # since the first run. Never add the two readings to one another.
    x=row['output']
    check(0<x['child_cpu']<=(x['seconds']+.05)*x['threads'],'compiler CPU accounting')
    actual=x['child_cpu']+sum(c['cpu'] for c in x.get('foreground',{}).get('checks',[]))
    if 'wrapper_cpu' in row:
        check(math.isclose(actual,row['cpu']),'CPU total disagrees')
    return actual

def inspect(order,rows,samples,companion=False):
    check(order in ('AB','ABBABAAB') and order==''.join(r['mode'] for r in rows),'job order')
    energy.verify(samples)
    checks=rows[0]['output']
    for row in rows:
        x=row['output']
        check(('foreground' in x)==companion,'foreground status')
        if companion:foreground_ms(row)
        check(len(x['outputs'])==16 and len(set(x['outputs']))==16 and
              all(x[k]==checks[k] for k in ('outputs','operations','passes','threads','nice')) and
              x['nice']==10 and 16*x['passes']==x['operations'] and
              x['mask']==list(range(18 if row['mode']=='A' else 12)) and
              0<x['seconds']<=row['s'] and math.isclose(row['end']-row['start'],row['s']),'job mismatch')
    check(all(x['end']+30<y['start'] for x,y in zip(rows,rows[1:])),'short rest')
    pairs=[]
    for i in range(0,len(rows),2):
        left,right=rows[i:i+2]
        a,b=sorted((left,right),key=lambda r:r['mode'])
        horizon=max(a['s'],b['s'])+6.
        def stats(r):
            start,end=r['start'],r['end']
            charge=energy.integrate(samples,start,start+horizon)
            during=energy.integrate(samples,start,end)
            peak=max(max(v['temp'],v['C'])for v in samples if start<=v['t']<start+horizon)
            spent=compile_cpu(r)
            other=intersect(samples,start,start+horizon)-spent
            extra={}
            if companion:
                times=foreground_ms(r)
                extra=dict(syntax_total_ms=sum(times),syntax_max_ms=max(times))
            return dict(s=r['s'],C=r['initial'],peak=peak,cpu=spent,outside=other,**extra,
                        mean_W=during['system']/r['s'],start_W=energy.integral(samples,'W',start-4,start)/4,
                        work_plus_6=energy.integrate(samples,start,end+6)['system'],**charge)
        A=stats(a)
        B=stats(b)
        issues=[]
        if abs(A['C']-B['C'])>3:issues.append('initial temperature')
        if max(A['disagreement'],B['disagreement'])>4:issues.append('meter disagreement')
        if abs(A['start_W']-B['start_W'])>1.8:issues.append('initial draw')
        if max(A['outside'],B['outside'])>horizon*.55:issues.append('outside work')
        if min(A['outside'],B['outside'])<-1.2:issues.append('CPU accounting')
        pairs.append(dict(order=left['mode']+right['mode'],window=horizon,A=A,B=B,issues=issues))
    keys=('s','work_plus_6','system','net','mean_W')
    if companion:keys+=('syntax_total_ms','syntax_max_ms')
    totals={mode:{k:sum(x[mode][k] for x in pairs) for k in keys} for mode in 'AB'}
    change={k:100*(totals['B'][k]/totals['A'][k]-1.)for k in keys}
    medians={mode:{k:st.median(x[mode][k] for x in pairs) for k in keys} for mode in 'AB'}
    return dict(pairs=pairs,percent=change,median=medians,complete=len(pairs)==4 and
                not any(x['issues'] for x in pairs))

def read(folder):
    import hashlib
    check(folder.is_dir(),'missing folder')
    receipt=json.loads((folder/'receipt.json').read_bytes())
    check(set(receipt)=={'input.json','meter.jsonl','rows.jsonl'},'incomplete evidence')
    for f,h in receipt.items():
        check(hashlib.sha256((folder/f).read_bytes()).hexdigest()==h,'data changed')
    plan=json.loads((folder/'input.json').read_bytes())
    def lines(name):return [json.loads(s) for s in (folder/name).read_bytes().splitlines()]
    return inspect(plan['order'],lines('rows.jsonl'),lines('meter.jsonl'),plan['task'].get('companion',False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--json',action='store_true')
    args=p.parse_args()
    doc=read(args.folder)
    if args.json:print(json.dumps(doc,indent=2))
    else:
        for pair in doc['pairs']:
            print(pair['order'],*(f"{key} {pair['A'][key]:.2f} → {pair['B'][key]:.2f}" for key in
                           ('s','system','net','peak','outside')),' '.join(pair['issues']))
        print('Percent', {k:round(v,2) for k,v in doc['percent'].items()})
        print('Complete and within tolerances' if doc['complete'] else 'Pilot or unmatched observations')
