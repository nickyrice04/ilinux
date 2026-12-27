"""Recheck each frame receipt against the saved observations. No desktop access."""
from pathlib import Path
from statistics import median
import sys,json,os
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from cadence.study import check
from guard import RAW,need
import windows

def table(paths):
    rows={}
    for p in paths:
        events=windows.read(p/'events.jsonl')
        need(events[-1]['event']=='close' and events[-1]['reason'] is None,'incomplete')
        r=json.loads((p/'analysis.json').read_bytes())
        samples=windows.read(p/'samples.jsonl')
        need(all(s['ac']==1 and s['actual_brightness']==.4 and s['TCMb']<85 for s in samples),'panel, AC, or thermal change')
        results=windows.report(p)
        need(results==r['jobs'] and set(results)==set(r['cadence']),'measurement drift')
        for tag,measurement in results.items():
            category,num=tag.rsplit('-',1)
            driver,load=category.split('-')
            record=check(windows.read(p/(tag+'.out')),driver,load)
            need(record==r['cadence'][tag],'invalid saved frame metrics')
            if driver!='still':
                need(record['valid_time'] and record['unique_timestamps']==record['presented'] and
                     record['refresh_ns']==8333333 and record['flags']==[7],'incompatible timestamps')
            rows.setdefault(category,[]).append(dict(**record,
                      system_W=measurement['system_W'],seconds=measurement['seconds']))
    data={}
    for key,pair in rows.items():
        need(len(pair)==2,'one pair per case')
        counts={k:sum(r.get(k,0) for r in pair) for k in
            ['commits','presented','discarded','skipped_full','over_one_and_half_intervals','work_over_8ms']}
        need(counts['presented']+counts['discarded']==counts['commits'],'unaccounted commit')
        stats={k:round(median(r[k] for r in pair),4) for k in
             ['system_W','feedback_hz','delta_p99_ms','commit_to_present_p50_ms',
              'commit_to_present_p99_ms','work_p99_ms','process_ms'] if k in pair[0]}
        data[key]=dict(totals=counts,medians=stats)
    return data

if __name__=='__main__':
    os.umask(0o077)
    data=table([RAW/name for name in sys.argv[1:]])
    need(data,'supply the accepted sessions')
    dest=HERE/'results/cadence.json'
    tmp=dest.with_suffix('.tmp')
    with tmp.open('x') as f:json.dump(data,f,indent=2,allow_nan=False)
    tmp.replace(dest)
    for key,row in data.items():
        n,v=row['totals'],row['medians']
        print(key,n['presented'],'of',n['commits'],'long',n['over_one_and_half_intervals'],
              'sys W',v['system_W'],'CPU ms',v['process_ms'],'p99 frame ms',v.get('delta_p99_ms'),
              'p99 work ms',v.get('work_p99_ms'))
