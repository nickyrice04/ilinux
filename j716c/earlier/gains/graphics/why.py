"""Relate the matching single-worker intervals to the Mac's cluster residency.

The Mac archive does not have worker PMU data. Rates per GHz are a diagnostic
comparison using two different estimators, never a claim of identical IPC.
"""
from pathlib import Path
import sys,os,statistics as st,json,math,collections
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import workclock
M=Path.home()/'eyelinux/benchmarks/results/macos-2026-12-12-match'
DIGEST={'cpu.json':'7aa57106ca94dff86c71d5c2fb21e778a2ebc9b5fd043431ebe06727e1382b88',
        'mixed.json':'a64a8da9fcbedf08ffe82230511e65f0053f61a814969f55a7bad7fe89a3e27d',
        'periods.jsonl':'96a06d999a6eada181298a3916dcf5ec2801bc63c4ff57ef107555e545b43032',
        'peak.json':'90191f48e10e4bb0ad379b6264be782d6e953cd572a5de496fa5333c68143119'}
def mac(what):
    need(all(b.sha(M/f)==v for f,v in DIGEST.items()),'Mac data')
    summary=b.read(M/(what+'.json'))
    need(summary['system']=='macos'and summary['plan']==what and summary['protocol']==1,'Mac protocol')
    data=summary['metrics']
    p={k:v['median'] for k,v in data.items()}
    segments=[q for q in b.rows(M/'periods.jsonl')if q['plan']==what]
    need(len(segments)==30 and all(q['period']==i+1 and q['scheduled']==5400 and
         q['on_time']+q['skipped']+q['late']==5400 for i,q in enumerate(segments)) and
         sum(q['on_time']for q in segments)==p['on_time'],'Mac windows')
    for key in ('work_system_W','cycle_system_J','worker','response_us_p99'):
        source='blocks_s'if key=='worker'else key
        need(math.isclose(st.median(q[source]for q in segments),p[key],rel_tol=1e-5),'Mac aggregate '+key)
    return dict(active_GHz=p['p_active_mhz']/1000,work_W=p['work_system_W'],cycle_J=p['cycle_system_J'],
                rate=p['worker'],cycle_eff=p['worker_efficiency'],ms99=p['response_us_p99']/1000,
                on_time=p['on_time'],all_ticks=162000,
                blocks_per_GHz=p['worker']*1e3/p['p_active_mhz'])
def per_case(job,label,facts,trace,reference):
    head=json.loads(job['value'].splitlines()[0])
    a=head['begin_ns']*1e-9
    t=45
    need(head['seconds']==t and head['workers']==1 and
         facts['on_time']+facts['late']+facts['skipped']==t*120,'matched duration')
    active=b.lab.window(trace,a,a+t)
    cycle=b.lab.window(trace,a,a+60)
    need(cycle['updates']>20 and active['updates']>=15,'power telemetry')
    core=[v for v in trace if a<=v['t']<a+t]
    state=collections.Counter(v['request']for v in core)
    ceiling=collections.Counter(v['high'][2]for v in core)
    d=dict(active_W=active['W'],cycle_J=cycle['J'],rate=facts['rate'],ms99=facts['p99_ms'],
           on_time=facts['on_time'],all_ticks=t*120,cycle_eff=facts['blocks']/cycle['J'],
           rate_relative=facts['rate']/reference['rate'],
           high_pct=100*sum(x['high'][2]>3000 for x in core)/len(core),
           stock_pct=100*sum(x['high'][2]<=1980 for x in core)/len(core),
           peak_C=max(x['C']for x in core),counts={str(k):v for k,v in state.items()},
           limits={str(k):v for k,v in ceiling.items()})
    if label=='observe':
        ghz=facts['GHz']
        d.update(GHz=ghz,busy=facts['on_cpu'],cycles_block=facts['cycles_block'],
            instructions_block=facts['instructions_block'],rate_per_GHz=facts['rate']/ghz,
            frequency_relative=ghz/reference['active_GHz'],
            throughput_relative_per_GHz=(facts['rate']/ghz)/reference['blocks_per_GHz'])
    return d
def summarize(what):
    reference=mac(what)
    folder=Path((b.RUNS/('clock-'+what+'.txt')).read_text().splitlines()[0])
    q=study.report(workclock,folder)
    plan,items,trace,_=b.load(folder)
    need(plan['name']==what and len(items)==8,'cases')
    rows=[dict(label=r['label'],stats=per_case(r['job'],r['label'],r['stats'],trace,reference))for r in items]
    med=study.summary(rows)
    for k,s in med.items():
        for key in ('on_time','all_ticks'):s[key]=sum(r['stats'][key]for r in rows if r['label']==k)
        s['cycle_eff_relative']=s['cycle_eff']/reference['cycle_eff']
    return dict(mac=reference,linux=med,cases=rows,data=folder.name,digest=b.sha(folder/'report.json'))
def analyze():
    result={k:summarize(k)for k in ('cpu','mixed')}
    filename=b.RUNS/'frequencies.json'
    if filename.exists():need(b.read(filename)==result,'changed comparison')
    else:b.write(filename,result)
    for k,v in result.items():
        print(k)
        for label,table in v['linux'].items():
            print(label,*(s+'='+str(round(table[s],4))for s in
                   ['rate','active_W','cycle_J','cycle_eff','cycle_eff_relative','ms99','on_time',
                    'GHz','rate_relative','frequency_relative','throughput_relative_per_GHz','busy']if s in table))
if __name__=='__main__':analyze()
