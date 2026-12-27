"""Recompute only closed work, using monotonically timed whole-machine power samples."""
from pathlib import Path
import os,sys,json,statistics as st,math
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from lab import window,validate,need,READOUT,WORK
from compare import cases,BASE,ceiling
MAC=json.loads(READOUT.read_text())['metrics']['fma 18T']['median']
def records(folder):
    expected=int((folder/'complete').read_text())
    rows=[json.loads(v)for v in (folder/'results.jsonl').read_text().splitlines()]
    need([r['index']for r in rows]==list(range(1,expected+1)),'incomplete job count')
    meter=[json.loads(v)for v in (folder/'meter.jsonl').read_text().splitlines()]
    need(len(set(x['panel']for x in meter))==1 and meter[0]['panel']>0 and
         all(0<x['W']<250 and 0<x['C']<84 for x in meter) and
         all(b['t']>a['t'] for a,b in zip(meter,meter[1:])),'conditions')
    return rows,meter
def medians(rows):
    return {k:st.median(r[k] for r in rows)for k,v in rows[0].items()if type(v) in (int,float)}
def analyze(folder):
    rows,m=records(folder)
    tag=folder.name.split('-')[0]
    need(tag in ('fixed','sweep','pilot','placement'),'unknown data')
    if tag=='sweep':
        need([(r['mode'],r['kernel'])for r in rows]==cases(),'unexpected order')
    elif tag=='fixed':need(''.join(r['mode']for r in rows)=='ABBABAAB','order changed')
    elif tag=='placement':need(len(rows)==20,'screen incomplete')
    groups={};stamps=set();jobs=[]
    for r in rows:
        j=r['job'];v=j['output']
        validate(j['argv'],v)
        stamps.add((v['chunks'],v['iters'],v['checksum']))
        t0=j['begin'];t1=j['end']
        need(t0<=v['t0']<v['t1']<=t1,'timing changed')
        out=dict(seconds=t1-t0,rate=v['rate'],custom_vs_mac_percent=100*v['rate']/MAC)
        mode=r.get('mode','2100')
        caps=ceiling.PLAN.get(mode,BASE)
        selected=[x for x in m if t0<=x['t']<=t1]
        need(selected and all(tuple(x['maximum'])==caps for x in selected),'frequency drift')
        name=f"k{v['kernel']}p{v['policy']}"
        if 'control' in r:
            c=r['control'];validate(c['argv'],c['output'])
            need(r['restored'] and c['output']['kernel']=='fma' and c['output']['threads']==18,'control changed')
            v0=c['output']['aggregate_median']
            out.update(original=v0,original_vs_mac_percent=100*v0/MAC,ramp_s=r['ramp'])
            name+=f'-{mode}'
        if 'system'in r:
            w=window(m,t0,t1+6)
            need(r['system']==w and w['updates']>=6 and w['s']>6,'energy drift')
            pre=window(m,t0-2.4,t0)
            busy=window(m,t0,t1)
            out.update(J=w['J'],GF_per_J=v['GFLOPs']/w['J'],peak_C=w['peak'],pre_W=pre['W'],
                       work_W=busy['W'],tail_J=w['J']-busy['J'],active_J=busy['J'])
        jobs.append(dict(group=name,**out))
        groups.setdefault(name,[]).append(out)
    need(len(stamps)==1,'arithmetic mismatch')
    result=dict(tag=folder.name,mac_original=MAC,work=stamps.pop(),groups={k:medians(v) for k,v in groups.items()},
                jobs=jobs,peak_C=max(x['C']for x in m),peak_rpm=max(max(x['fan'])for x in m))
    if tag=='fixed':
        pairs=[]
        for i in range(0,len(jobs),2):
            a,b=sorted(jobs[i:i+2],key=lambda x:x['group'])
            pairs.append(dict(rate_gain=100*(b['rate']/a['rate']-1),cost_saved=100*(1-b['J']/a['J'])))
        result['pairs']=pairs
    return result
def save(folder):
    d=analyze(folder)
    print(d['tag'],'peak',d['peak_C'])
    for mode,cols in d['groups'].items():
        print(mode,' '.join(k+'='+str(round(v,2))for k,v in cols.items() if k in ('original','rate','J','peak_C','pre_W','ramp_s')))
    tmp=folder/'report.new'
    with tmp.open('x') as f:json.dump(d,f,allow_nan=False,indent=2)
    tmp.replace(folder/'report.json')
if __name__=='__main__':
    os.umask(0o077)
    for arg in sys.argv[1:]:
        folder=Path(arg).resolve(strict=True)
        need(folder.parent==D/'runs','use a local results folder')
        save(folder)
