"""Offline validation of the four generated encodes, including transitions."""
from pathlib import Path
import json,statistics,sys
def check(condition,message):
    if not condition:raise ValueError(message)
def validate(path):
    rows=[json.loads(x) for x in path.read_text().splitlines()]
    check(rows[-1].get('complete') and rows[-2].get('restored') and
          rows[-2]['limits']==[1992000,1992000,1980000] and rows[-2]['request']==2100000,'incomplete or unconfirmed restoration')
    jobs=[r for r in rows if 'mode' in r]
    check([r['mode'] for r in jobs]==['stock','auto','auto','stock'],'job order')
    check(len(set(j['digest'] for j in jobs))==1 and len(jobs[0]['digest'])==71,'digests')
    check([r['event'] for r in rows if 'event' in r]==['request','fast','stock idle']*2,'events')
    for r in rows:
        if 'event' in r:
            check(r['limits']==([2964000,2964000,2880000] if r['event']=='fast' else [1992000,1992000,1980000]),'wrong ceilings')
    for r in jobs:
        check(0<r['peak_c']<85 and 0<r['start_c']<58 and 0<r['job_s']<29 and r['system_j']>0,'invalid trial')
        s=r['steps_s']
        if r['mode']=='auto':
            check(.9<=s['request']<s['fast']<r['job_s']<s['stock idle']<r['job_s']+7.1,'unexpected transition timing')
        else:check(not s,'unexpected activation')
    print(path.parent.name,'matched outputs, correct transition and restoration records, peak',max(r['peak_c'] for r in jobs))
    for key in ('job_s','system_j'):
        stock,auto=[statistics.mean(r[key] for r in jobs if r['mode']==m) for m in ['stock','auto']]
        change=[round((jobs[b][key]/jobs[a][key]-1)*100,2) for a,b in [(0,1),(3,2)]]
        print(key,'stock',round(stock,3),'auto',round(auto,3),'paired % change',change,'aggregate % change',round((auto/stock-1)*100,2))
if __name__=='__main__':
    reports=[Path(s) for s in sys.argv[1:]] or list(Path(__file__).parent.glob('trial.*/summary.jsonl'))
    check(reports,'no reports')
    for path in reports:validate(path)
