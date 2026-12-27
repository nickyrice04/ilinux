"""Fixed 5,979.47 GFLOP cases with per-unit exact output checks."""
from pathlib import Path
import json,sys,statistics as st
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
TAG='compute'
# mode, arithmetic variant, distribution, optional per-process scheduling hint
OPS={'equal':('H',0,0,None),'equal-local':('H',0,0,754),'equal-pin':('H',0,2,None),
     'queue':('H',0,1,None),'queue-local':('H',0,1,754),'queue-pin':('H',0,3,None),
     'unrolled':('H',3,3,None),'unroll-free':('H',3,1,None),'unroll-local':('H',3,1,754),
     'fixed-unroll':('H',3,0,None),'stock':('S',0,0,None),'work':('F',0,0,None),
     'low':('J',0,0,None),'work-opt':('F',3,3,None),'low-opt':('J',3,3,None),
     'stock-opt':('S',3,3,None)}
PLANS={'queue':['equal','queue','queue-local','queue-pin'],
       'ceilings':['equal','low','work','stock'],
       'software':['equal','unrolled','unroll-free','unroll-local'],
       'best':['unrolled','work-opt','low-opt','stock-opt'],
       # All six orders. Compare the combination to both daily controls in
       # the same blocks, rather than multiplying effects from separate runs.
       'combined':['equal','unrolled','work-opt'],
       'screen':['equal','equal-local','queue','queue-local','queue-pin','unrolled','unroll-local','work-opt']}
def plan(name):
    names=PLANS[name]
    need(b.sha(b.lab.WORK)=='f0798d72139ee0fe2e4538edf6a8be477a4f4348e1e6f78d8fb24954b656b8bf','worker')
    return dict(name=name,order=study.design(names,limit=2 if name=='screen' else None),base=names[0],
                window=17,temperature=56,worker=b.sha(b.lab.WORK),hint=b.sha('/usr/bin/uclampset'))
def spec(label,p):
    mode,k,policy,hint=OPS[label]
    return dict(label=label,mode=mode,command=b.lab.work(k,policy,18,1650),
                prefix=['/usr/bin/uclampset','-M',str(hint),'--']if hint else [])
def evaluate(job,s,p):
    x=json.loads(job['value'])
    b.lab.validate(s['command'],x)
    need(x['checksum']==2989735056000 and job['begin']<=x['t0']<x['t1']<=job['end']
         and x['chunks']==29700 and x['threads']==18,'arithmetic output')
    w=x['workers']
    if x['policy']&2:need(all(i==row[0]==row[1]for i,row in enumerate(w)),'pinning')
    return dict(check=x['checksum'],rate=x['rate'],kernel_s=x['t1']-x['t0'],
                max_units=max(r[2]for r in w),min_units=min(r[2]for r in w),
                mean_active=st.mean(r[3]for r in w)/max(r[3]for r in w))
if __name__=='__main__':study.cli()
