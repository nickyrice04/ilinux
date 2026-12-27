"""Recompute the observations from completed sessions only. Run with -I -B."""
from pathlib import Path
from statistics import median
import json,os,sys,contextlib,io,math
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import guard as g
from guard import RAW,ROOT,need
import readout,windows,series_report
REF=ROOT/'benchmarks/results/macos-2026-12-12-match'

def validated(folder):
    saved=json.loads((folder/'comparison.json').read_bytes())
    plan=saved['plan']
    events=windows.read(folder/'events.jsonl')
    need(events[-1]['event']=='close' and events[-1]['reason'] is None,'session incomplete')
    actual=readout.extract(plan,folder)
    need(saved==actual and actual['system']=='linux' and saved['protocol']==1,'replay mismatch')
    baseline=readout.load_reference(plan,REF)
    with contextlib.redirect_stdout(io.StringIO()):readout.show(actual,baseline)
    diag=actual['diagnostics']
    lit=0.0 if folder.name.startswith('l1-') else .4
    need(diag['actual_brightness']==[lit]*3 and diag['brightness']==[.4]*3 and
         diag['page_bytes']==16384 and diag['peak_C']<=85,'thermals or panel')
    need(all(x['ac']==1 for x in windows.read(folder/'samples.jsonl')),'power source')
    for e in events:
        if e['event']=='env':
            need(e['os']=='linux' and e['limits_mhz']==[1992,1992,1980] and
                 e['governor']==['schedutil']*3,'power policy drift')
    return actual,baseline

def periods(plan,linux):
    mac=[r for r in windows.read(REF/'periods.jsonl') if r['plan']==plan]
    data={}
    for tag,rows in {'linux':linux,'macos':mac}.items():
        need([r['period'] for r in rows]==list(range(1,31)),'missing cycle')
        for r in rows:
            need(r['scheduled']==5400==sum(r[k] for k in ('on_time','late','skipped'))
                 and 0<r['cycle_system_J']<15000 and 0<r['high_C']<=85,'invalid cycle')
        count=sum(r['on_time'] for r in rows)
        watts=sum(r['cycle_system_J'] for r in rows)/1800
        data[tag]=dict(scheduled=162000,late=sum(r['late'] for r in rows),
            skipped=sum(r['skipped'] for r in rows),on_time=count,mean_W=watts,
            pct=100*count/162000,on_time_per_kJ=count/(watts*1.8),
            p99_response_ms=median(r['response_us_p99'] for r in rows)/1000,
            peak_C=max(r['high_C'] for r in rows),recovery_s=15)
    return data

def collect():
    data={}
    for path in sorted(RAW.glob('*/comparison.json')):
        d=path.parent
        if d.name.endswith('-fingerprint'):continue
        actual,mac=validated(d)
        m=actual['metrics']
        plan=actual['plan']
        pairs={key:{'unit':v['unit'],'prefer':v['prefer'],'n':v['n'],'linux':v['median'],
                    'mac':mac['metrics'][key]['median']} for key,v in m.items() if key in mac['metrics']}
        for key,v in pairs.items():
            ref=mac['metrics'][key]
            need(v['unit']==ref['unit'] and v['prefer']==ref['prefer'],'protocol changed')
        summary=dict(plan=plan,metadata=actual['diagnostics'],pairs=pairs)
        if plan in ('cpu','gpu','mixed'):
            rec=series_report.aggregate(d)
            summary['sustained']=periods(plan,rec['periods'])
            summary['periods']=list(series_report.period_rows(rec))
            need(summary['sustained']['linux']['on_time']==rec['totals']['on_time'],'series count')
        data[d.name]=summary
    return data

def check_extra():
    summaries={}
    for p in sorted(RAW.glob('*/analysis.json')):
        r=json.loads(p.read_bytes())
        if 'jobs' not in r or not isinstance(r['jobs'],dict):continue
        jobs=windows.report(p.parent)
        need(sorted(r['jobs'])==sorted(jobs),'jobs changed '+p.parent.name)
        for name,rec in jobs.items():
            # The native integrator deliberately omits joules for short windows.
            # Require the same omission on replay. Never turn these into zeroes.
            need(rec==r['jobs'][name],'job replay '+p.parent.name+' '+name)
        summaries[p.parent.name]=sum('system_J' in row for row in jobs.values())
    return summaries

def main():
    os.umask(0o077)
    data=collect()
    other=check_extra()
    output=HERE/'results/rechecked.json'
    tmp=output.with_suffix('.tmp')
    result=json.dumps(dict(matched=data,extra_jobs=other),allow_nan=False,indent=1)
    with tmp.open('x') as f:f.write(result+'\n')
    os.replace(tmp,output)
    print('Recomputed',len(data),'Linux sessions,',sum(x['metadata']['jobs'] for x in data.values()),
          'jobs,',sum(len(x['pairs']) for x in data.values()),'metric pairs and',sum(other.values()),
          'additional energy windows.')
    for key,row in data.items():
        if 'sustained' in row:
            for os_name,d in row['sustained'].items():
                print(key,os_name,d['on_time'],d['late'],d['skipped'],round(d['mean_W'],2),round(d['peak_C'],1))
if __name__=='__main__':main()
