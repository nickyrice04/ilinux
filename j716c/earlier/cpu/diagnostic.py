"""Combine the same-machine references with the original executable and paired measurements."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from analyze import *
import audit,encode,desktop
def crosscheck():
    previous=json.loads((HERE.parent/'overnight/results/rechecked.json').read_text())['matched']['e1-peak']['pairs']
    mac=json.loads(READOUT.read_text())['metrics']
    select=('freq 1T','fma 1T','fma 6T','fma 12T','fma 18T','intmix 18T','sgemm 18T','sme_f32 1T')
    out={}
    for k in select:
        x=previous[k]
        need(x['n']==5==mac[k]['n'] and x['mac']==mac[k]['median'],'reference drift')
        out[k]=dict(linux=x['linux'],mac=x['mac'],mac_pct=100*x['linux']/x['mac'],unit=x['unit'])
    out['per_estimated_GHz']={k:out['fma 1T'][k]/out['freq 1T'][k]for k in ('linux','mac')}
    return out
def energy(raw):
    med=raw['medians']
    values=raw['values']
    base=med['2100']
    result={}
    for mode,v in med.items():
        comparison=dict(rate_gain=100*(base['total_s']/v['total_s']-1),
          time_saved=100*(1-v['total_s']/base['total_s']),
          job_J_saved=100*(1-v['through_J']/base['through_J']),
          same_time_J_saved=100*(1-v['fixed_J']/base['fixed_J']),
          overhead_J=v['above_pre_J']-base['above_pre_J'])
        comparison['pair_differences']=[{k:c[k]-a[k]for k in ('total_s','through_J','fixed_J','above_pre_J')}
                 for a,c in zip(values['2100'],values[mode],strict=True)]
        result[mode]=comparison
    return result
def main():
    evidence=crosscheck()
    sweep=audit.audit(HERE/'runs/sweep-bhgn5de7')
    video=encode.replay(HERE/'runs/encode-ymc9n8fa')
    effects=energy(video)
    for k,v in effects.items():print(k,*(f'{name}={n:.3f}'for name,n in v.items() if type(n) is float))
    d=dict(previous=evidence,unchanged=sweep['native'],fixed=sweep['fixed'],encode=video['medians'],
           effect=effects,desktop={k:desktop.replay(k)for k in ('a2-desktop','m1-desktop')})
    tmp=HERE/'diagnostic.new'
    with tmp.open('x')as f:json.dump(d,f,allow_nan=False,indent=2)
    tmp.replace(HERE/'diagnostic.json')
if __name__=='__main__':
    os.umask(0o077)
    main()
