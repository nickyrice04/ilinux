"""Sensitivity of the paired trial to observation length and idle power."""
from pathlib import Path
import sys
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from analyze import *

def audit(folder):
    metrics=analyze(folder)
    need(folder.name.startswith('sweep-'),'expected sweep')
    rows,x=records(folder)
    native={};groups={};all_rows=[]
    for v,j in zip(rows,metrics['jobs']):
        k=v['mode'];control=v['control'];job=v['job']
        caps=ceiling.PLAN.get(k,BASE)
        for item in [control,job]:
            active=[q for q in x if item['begin']<=q['t']<item['end']]
            need(len(active)>=3 and all(tuple(q['maximum'])==caps and q['request']==int(k)*1000
                 for q in active),'policy at work')
        need(v['restored'] and v['job']['output']['checksum']==1304611660800 and
             job['argv'][1:]==[str(v['kernel']),str(v['kernel']),'18','12960'],'fixed work')
        native.setdefault(k,[]).append(dict(original=j['original'],mac_percent=j['original_vs_mac_percent']))
        t0=job['begin']
        base=window(x,v['request_at']-2.5,v['request_at'])
        busy=window(x,t0,job['end']+6)
        # Same wall-clock length starting with the timed arithmetic. Allows at least
        # four seconds of recovery in each. Excludes rail ramp and the calibration job.
        flat=window(x,t0,t0+7.5)
        precharge=window(x,v['request_at'],control['begin'])
        need(flat['s']>=j['seconds']+3.5 and precharge['s']>.4 and
             busy['updates']>=6 and busy['J']==j['J'],'energy validation')
        g=f"{k}-k{v['kernel']}"
        sample=dict(native=j['original'],rate=j['rate'],mac_pct_illustrative=j['custom_vs_mac_percent'],
          duration=j['seconds'],J=busy['J'],same_time_J=flat['J'],peak_C=busy['peak'],pre_W=base['W'],
          above_pre_J=busy['J']-base['W']*busy['s'],baseline_until_test_J=precharge['J'],
          ramp_s=v['ramp'],J_5s=window(x,t0,job['end']+5)['J'])
        all_rows.append(dict(group=g,**sample))
        groups.setdefault(g,[]).append(sample)
    out=dict(mac=MAC,samples=len(x),max_C=max(q['C']for q in x),min_at_max=sum(q['minimum']==q['maximum']for q in x),
        current_at_max=sum(q['current']==q['maximum']for q in x),
        native={k:dict(medians=medians(v),count=len(v),rates=[w['original']for w in v])for k,v in native.items()},
        fixed={k:medians(v)for k,v in groups.items()},jobs=all_rows)
    print('Telemetry',*(f'{k}={v}' for k,v in out.items()if type(v) in (int,float)))
    for k,v in out['native'].items():print(k,v['count'],'native %.2f (%.2f%%)'%tuple(v['medians'].values()),v['rates'])
    for k,v in out['fixed'].items():print(k,*(f'{x}={v[x]:.2f}' for x in ['rate','duration','J','same_time_J','pre_W','above_pre_J','ramp_s','peak_C']))
    tmp=folder/'sensitivity.new'
    with tmp.open('x')as f:json.dump(out,f,indent=2,allow_nan=False)
    tmp.replace(folder/'sensitivity.json')
    return out
if __name__=='__main__':
    os.umask(0o077)
    for arg in sys.argv[1:]:
        folder=Path(arg).resolve(strict=True)
        need(folder.parent==D/'runs','local results only')
        audit(folder)
