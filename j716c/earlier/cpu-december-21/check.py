#!/usr/bin/python3 -IB
"""Recompute paired CPU work and energy from the raw finite trial."""
from pathlib import Path
import argparse,collections,hashlib,json,math,statistics,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import experiment as ex
def need(ok,why):
    if not ok:raise ValueError(why)
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def data(d):
    p=HERE.parent/'logs'/d
    need(p.resolve()==p and p.parent==HERE.parent/'logs' and p.name.startswith('cpu-'),'trial path')
    done=json.loads((p/'ok.json').read_bytes())
    plan=json.loads((p/'plan.json').read_bytes())
    need(done['proof']=={name:digest(p/name) for name in ('plan.json','meter.jsonl','jobs.jsonl','attempts.jsonl')},
         'changed trace')
    need(plan['code']==digest(HERE/'experiment.py') and plan['guard']==ex.GUARD
         and plan['pin']==ex.g.PIN,'review protocol version')
    need(plan['settings']['state']==done['settings']['state'] and
         plan['settings']['controls']==done['settings']['controls'],'profile drift')
    rows=[json.loads(t) for t in (p/'meter.jsonl').read_text().splitlines()]
    jobs=[json.loads(t) for t in (p/'jobs.jsonl').read_text().splitlines()]
    expected=ex.ORDERS[plan['name']]
    need([(name,k=='1') for name,order in expected for k in order]==
         [(j['case'],j['enabled']) for j in jobs],'job order')
    need(all(r['ac']==1 and abs(r['charge_A'])<.15 and r['soc']>=99 and r['panel']==rows[0]['panel'] and
             0<min(r['temp'],r['C'])<=max(r['temp'],r['C'])<76 and r['request']<=3696 and
             not r['thermal_fans'] and not any(r['events'].get(k) for k in ('down','hard','sensor-lost'))
             and 0<r['W']<155 for r in rows),'qualification')
    need(all(0<b['t']-a['t']<.65 for a,b in zip(rows,rows[1:])),'gap')
    attempts=[json.loads(t) for t in (p/'attempts.jsonl').read_text().splitlines()]
    i=again=0
    prev=None
    for t in attempts:
        j=t['job']
        need(i==t['index'] and again==t['attempt'] and again<=ex.RETRIES and i<len(jobs),'trial order')
        need(all(j[k]==jobs[i][k] for k in ('case','cmd','horizon','enabled')),'repeated wrong case')
        cmd,n=ex.SAMPLES[j['case']]
        ex.lab.validate_fixed(dict(argv=j['cmd'],value=j['value']),cmd,n)
        need(prev is None or j['start']-prev>=ex.REST,'recovery time')
        prev=j['end']
        issue=ex.disturbed(rows,j)
        need(t['rejected']==issue,'incorrect exclusion')
        if issue:again+=1
        else:
            need(j==jobs[i],'accepted result differs')
            i+=1;again=0
    need(i==len(jobs) and again==0 and len(attempts)-i==done['skipped']<=6,'attempt accounting')
    values=[]
    evidence=[]
    end=rows[0]['t']
    for i,j in enumerate(jobs):
        cmd,n=ex.SAMPLES[j['case']]
        need(ex.lab.fixed_cmd(cmd,n)==(j['cmd'],j['horizon']),'command changed')
        ex.lab.validate_fixed(dict(argv=j['cmd'],value=j['value']),cmd,n)
        a,e=j['start'],j['end']
        need(end<a<e and abs(e-a-j['s'])<1e-6,'span')
        end=max(e+7,a+j['horizon'])
        m=ex.measure(rows,j)
        values.append(m)
        live=[s for s in rows if a<s['t']<e]
        # Quantify actual applied clocks rather than inferring them from
        # the switch. A mixed workload may never qualify for an extension.
        duration=collections.Counter()
        for left,right in zip(live,live[1:]):duration[left['applied']]+=right['t']-left['t']
        for key in m:need(math.isclose(m[key],done['metrics'][i][key],abs_tol=1e-6),key)
        evidence.append(dict(case=j['case'],switch=j['enabled'],applied=dict(duration),
                             demand=statistics.mean(r['busy'] for r in live),**m))
    summary=ex.summarize(values,jobs)
    need(summary==done['summary'],'invalid summary')
    return dict(measurements=evidence,summary=summary)
def show(report):
    for kind,row in sorted(report['summary'].items()):
        x,y=row['normal'],row['trial']
        print(f"{kind:>7} · {x['s']:.3f} to {y['s']:.3f} s, {x['fixed_J']:.2f} to {y['fixed_J']:.2f} J fixed",
              '· changes',*(f'{v:+.2f}%' for v in row['change_pct'].values()))
    for kind in sorted(report['summary']):
        picked=3696 if kind=='light' else 2964
        bycase=[x for x in report['measurements'] if x['case']==kind]
        print(f'{kind:>7} · seconds applied at {picked} MHz',*(('trial' if x['switch'] else 'base')+
            f" {x['applied'].get(picked,0):.2f}" for x in bycase))
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('trial')
    a.add_argument('--json',action='store_true')
    args=a.parse_args()
    report=data(args.trial)
    if args.json:print(json.dumps(report,indent=2))
    else:show(report)
