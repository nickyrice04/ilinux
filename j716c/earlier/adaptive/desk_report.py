"""Replay per-window desktop comparisons from raw samples."""
from pathlib import Path
import statistics as st, json, sys, hashlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
from trial import need
import control as c

def compute(folder):
    data=(folder/'data.jsonl').read_bytes()
    rows=list(map(json.loads,data.splitlines()))
    hint='code' in rows[0]
    if hint:
        report=json.loads((folder/'report.json').read_bytes())
        need(report['restored'] and report['original']=='unset','preferences not restored')
        seq=report['sequence']
        count=108
    else:
        seq,secs=(folder/'complete').read_text().split()
        count=int(secs)*4
    need(all(x['ac'] and x['panel']==rows[0]['panel']>0 and 0<x['C']<75 and
             -.5<x['age']<3 and 0<x['W']<100 for x in rows),'invalid telemetry')
    need(len(rows)==len(seq)*count,'wrong sample count')
    cases=[]
    accounting=folder/'accounting.json'
    cpu=None
    identity={}
    if accounting.exists():
        receipt=json.loads(accounting.read_bytes())
        cpu=receipt['cases']
        if 'setup' in receipt:
            need(receipt['setup']==receipt['final'],'CPU choice changed')
            identity=dict(settings=receipt['setup'],counter_sha256=hashlib.sha256(accounting.read_bytes()).hexdigest())
        need(receipt['start']==receipt['restored'] and len(cpu)==len(seq),'idle restore')
    for i,k in enumerate(seq):
        window=rows[i*count:i*count+count]
        need(all(x['case']==i and (x['code']==k if hint else x['mode']==c.NAMES[k])for x in window),'unexpected condition')
        d=window[28 if hint else 32:]
        need(all(0<b['t']-a['t']<.5 for a,b in zip(d,d[1:])),'sampling gap')
        x={name:st.mean(q[name]for q in d)for name in ('W','heat_W','charge_A','busy','C','top')}
        x.update(case=i,code=k,pinned_pct=100*st.mean(q['low']==q['high']for q in d),
                 floor300_pct=100*st.mean(q['low']==[300,300,300] for q in d),
                 elevated_pct=100*st.mean(q['high'][0]>1992 for q in d))
        if cpu:
            a,b=cpu[i]['before'],cpu[i]['after']
            need(cpu[i]['code']==k and b['t']>a['t'],'wrong case')
            if identity:
                need(all(q['state']not in ('telemetry unavailable','guard hold','inhibited','external control')
                         for q in d),'controller state')
                if k=='S':need(all(q['high']==[1992,1992,1980] and q['request']==q['applied']==2100
                                   for q in d),'stock limits changed')
            for unit,label in [('eyelinux-cpu','controller'),('ilinux-thermald','thermal')]:
                src,dst=a['services'][unit],b['services'][unit]
                need(all(src[f]==dst[f] for f in ('MainPID','NRestarts')),'service restart')
                if identity:
                    first=cpu[0]['before']['services'][unit]
                    need(all(src[f]==first[f]for f in ('MainPID','NRestarts')),'service changed between windows')
                x[label+'_pct_one_core']=(dst['CPUUsageNSec']-src['CPUUsageNSec'])*1e-7/(b['t']-a['t'])
            if 'activity' in cpu[i]:
                app=cpu[i]['activity']
                need(app['elapsed']>0 and app['ticks_per_s']>0 and all(v>=0 for v in app['cpu_ticks'].values()),
                     'invalid process accounting')
                for name,ticks in app['cpu_ticks'].items():
                    x[name+'_pct_one_core']=100*ticks/(app['ticks_per_s']*app['elapsed'])
                x['counter_advanced']=int(len({y['gpu_ns'] for y in d if y['gpu_ns'] is not None})>1)
                x['max_clock']=max(max(r['cur']) for r in d)
            if 'residency' in cpu[i]:
                import residency
                stats=residency.compare(*cpu[i]['residency'])
                need(abs(stats['elapsed_s']-(int(secs)-8))<.25,'counter window changed')
                x['kernel_idle_pct']=stats['idle_cpu_pct']
                for n in residency.START:
                    for key in ['minimum_pct','above_stock_pct']:
                        x[f'policy{n}_{key}']=stats[f'group{n}'][key]
        if hint:
            base=report['rows'][i]
            need(base['W']==x['W'] and base['code']==k,'summary mismatch')
            x.update(chat=base['chat'],display=base['display'])
        cases.append(x)
    means={k:{key:st.mean(x[key] for x in cases if x['code']==k)for key in cases[0] if key not in ('code','case')}
           for k in sorted(set(seq))}
    return dict(order=seq,screen_level=rows[0]['panel'],window_sec=len(d)/4,
                digest=hashlib.sha256(data).hexdigest(),means=means,per_case=cases,**identity)
if __name__=='__main__':
    for name in sys.argv[1:]:
        folder=Path(name)
        result=compute(folder)
        (folder/'summary.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
        print(folder.name,result['order'])
        for k,e in result['means'].items():print(k,*(f'{n}={v:.3f}' for n,v in e.items()))
