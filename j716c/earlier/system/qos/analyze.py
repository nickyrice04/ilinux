"""Audit paired build results with equal time and delayed power reporting."""
from pathlib import Path
import argparse
import hashlib
import json
import math
import statistics as st
import sys

HERE=Path(__file__).resolve().parent
SHIFT=(0,.5,1,1.5,2)
mean=st.mean

def need(x,message):
    if not x:raise ValueError(message)

def quantile(x,q):
    need(len(x)>0 and 0<q<=1,'quantile')
    return sorted(x)[math.ceil(len(x)*q)-1]

def energy(series,a,b):
    need(series[0][0]<=a<b<=series[-1][0],'coverage')
    total=0
    for (t,x),(u,y) in zip(series,series[1:]):
        need(u>t and math.isfinite(u+x+y),'time or value')
        lo,hi=max(t,a),min(u,b)
        if lo<hi:
            total+=(hi-lo)*(x+(y-x)*((lo+hi)*.5-t)/(u-t))
    return total

def hold(v):
    changed=[v[0][0]]+[q[0] for p,q in zip(v,v[1:]) if q[1]!=p[1]]+[v[-1][0]]
    return max(b-a for a,b in zip(changed,changed[1:]))

def links(rows):
    changes=[]
    for r in rows:
        if not changes or r['in_uw']!=changes[-1]['in_uw']:changes.append(r)
    mismatches=[q['uw']-(p['in_uw']-p['batt_uw']) for p,q in zip(changes[1:],changes[2:])]
    return {'links':len(mismatches),'misses':sum(abs(q)>1000 for q in mismatches),
            'worst_w':max(map(abs,mismatches),default=0)/1e6}

def load(file):
    need(file.stat().st_size<=2<<20,'size')
    return json.loads(file.read_bytes())

def features(data,span):
    rows=data['rows']
    need(data['valid'] and data['run']['start'] and len(data['run']['jobs'])==3,'incomplete')
    jobs=data['run']['jobs']
    b,e,p=[q['result'] for q in jobs]
    need(b['role']=='build' and b['correct']==48 and len(e['checks'])==6 and
         [k[0] for k in e['checks']]==[12,14]*3 and len(b['calls'])==48 and
         len(p['late_us'])==360 and e['end']<b['end'] and p['end']<b['end'] and
         b['start']==p['start']==e['start'] and b['writes']==0,'work')
    need(all(not any(j['finished']['usage']['memory.events'].values()) and
             not any(j['finished']['usage']['pids.events'].values()) for j in jobs),'scope')
    cpus,clamp,weight,n=data['arm']
    need(b['mask']==cpus and b['sampling']['effective_max']==clamp and
         jobs[0]['inside']['limits']['cpu.weight']==weight and b['jobs']==n,'placement')
    start=b['start']-data['origin']
    sys_power=[(r['t']-start,r['uw']/1e6) for r in rows]
    supply=[(r['t']-start,(r['in_uw']-r['batt_uw'])/1e6) for r in rows]
    shifts=[energy(sys_power,s,s+span) for s in SHIFT]
    alt=energy(supply,0,span)
    gap=max(r['t']-l['t'] for l,r in zip(rows,rows[1:]))
    end=sys_power[-1][0]
    out={'arm':data['letter'],'seconds':b['seconds'],'cl_cpu':b['cpu'],
        'big_samples':sum(b['sampling']['cores'][12:])/sum(b['sampling']['cores']),
        'syntax_s':sum(q[2] for q in e['checks']),'syntax_ms':[q[2]*1000 for q in e['checks']],
        'syntax_cpu':sum(q[3] for q in e['checks']),
        'wake':p['late_us'],'missed':sum(v>8333 for v in p['late_us']),
        'span':span,'est_j':shifts[0],'shift_j':shifts,'supply_j':alt,
        'related':links(rows),'error_pct':100*abs(alt/shifts[0]-1),
        'rest_before':energy(sys_power,-3.5,-.5)/3,
        'rest_after':energy(sys_power,end-2,end)/2,
        'peak_c':max(max(r['die'],r['soc']) for r in rows)/1000,
        'start_c':min(rows,key=lambda r:abs(r['t']-start))['die']/1000,
        'peak_mib':data['summary']['peak_mib'],
        'max_gap':gap,'max_hold':max(hold(sys_power),hold(supply)),
        'max_temp_sample_gap':max(r['elapsed'] for r in rows),
        'profile':sorted(set((r['profile'],r['mode'],r['brightness']) for r in rows)),
        'min_available_mib':min(v['mi'] for v in rows)}
    used=sum(j['finished']['usage']['cpu.stat']['usage_usec'] for j in jobs)/1e6
    ta=jobs[0]['inside']['at']-data['origin']
    tb=data['run']['observed_end']-data['origin']
    l=max([r for r in rows if r['t']<=ta],key=lambda r:r['t'])
    r=min([r for r in rows if r['t']>=tb],key=lambda r:r['t'])
    out['other_cpu_s']=(sum(r['ticks'])-sum(l['ticks']))/data['hz']-used
    out['other_busy']=out['other_cpu_s']/(r['t']-l['t'])
    out['flags']=[tag for flag,tag in ((gap>.5,'gap'),(out['max_hold']>2,'hold'),
             (out['error_pct']>2.5,'related'),(len(out['profile'])!=1,'state'),
             (abs(out['rest_before']-out['rest_after'])>2,'edges'),
             (out['related']['misses']>0,'links')) if flag]
    return out

def block(path):
    plan=load(path/'plan.json')
    need(plan['repeats']==3 and plan['order'] and len(plan['order'])<=4,'not a full trial')
    data=[load(path/f'{i}-{k}.json') for i,k in enumerate(plan['order'])]
    for i,d in enumerate(data):
        need(d['idx']==i and d['letter']==plan['order'][i] and d['arm']==plan['arms'][d['letter']],'order')
    span=5+max(d['run']['jobs'][0]['result']['seconds'] for d in data)
    feats=[features(d,span) for d in data]
    why=[]
    if any(r['profile']!=feats[0]['profile'] for r in feats):why.append('state')
    for col in ('rest_before','rest_after'):
        vals=[r[col] for r in feats]
        if max(vals)-min(vals)>2:why.append(col)
    return {'name':path.name,'order':plan['order'],'arms':feats,'flags':why,'sources':plan['sources']}

def aggregate(rows):
    p=[y for r in rows for y in r['wake']]
    s=[v for r in rows for v in r['syntax_ms']]
    out={k:mean(r[k] for r in rows) for k in ('seconds','cl_cpu','big_samples','syntax_s',
         'syntax_cpu','est_j','supply_j','start_c','rest_before','rest_after','other_busy')}
    out.update(n=len(rows),seconds_range=[min(r['seconds'] for r in rows),max(r['seconds'] for r in rows)],
        p95_open=quantile(s[::2],.95),p95_mutex=quantile(s[1::2],.95),p95_all=quantile(s,.95),
        worst_ms=max(s),wake_p99_us=quantile(p,.99),wake_worst_us=max(p),
        missed=sum(r['missed'] for r in rows),max_c=max(r['peak_c'] for r in rows),
        max_mib=max(r['peak_mib'] for r in rows),flags=[r['flags'] for r in rows])
    return out

def analyze(paths):
    blocks=[block(Path(d)) for d in paths]
    need(len(set(b['name'] for b in blocks))==len(paths),'duplicate block')
    ref=blocks[0]
    need(all(b['sources']==ref['sources'] and sorted(b['order'])==sorted(ref['order']) for b in blocks),
         'mixed blocks')
    rows=[r for b in blocks for r in b['arms']]
    return {'blocks':blocks,'aggregate':{k:aggregate([r for r in rows if r['arm']==k]) for k in sorted(set(ref['order']))}}

def summary(result):
    for b in result['blocks']:
        print(b['name'],b['flags'],[(r['arm'],r['flags'],round(r['other_busy'],2)) for r in b['arms']])
    cols=['seconds','syntax_s','p95_all','big_samples','est_j','supply_j','wake_p99_us','max_c','max_mib']
    print('  '+' '.join(cols))
    for arm,q in result['aggregate'].items():print(arm,*[round(q[k],3) for k in cols])
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('runs',nargs='+',type=Path)
    parser.add_argument('--json',action='store_true')
    o=parser.parse_args()
    result=analyze(o.runs)
    if o.json:print(json.dumps(result,ensure_ascii=True,indent=1,allow_nan=False))
    else:summary(result)
