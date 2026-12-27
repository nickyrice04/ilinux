"""Measure OpenMP placement in CPU-only evaluation. All settings stay in one child."""
from pathlib import Path
import sys,os,re,json,collections
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.apps import decode
from gains.kai import measure
TAG='binding'
CORES=tuple(c+i for i in (3,2,4,1,5,0)for c in (12,0,6))
SUPERS=tuple(range(12,18))+tuple(v for i in range(6)for v in (i,i+6))
CLUSTERS=((12,13,14,15,16,17),(0,1,2,3,4,5),(6,7,8,9,10,11))
def placement(name):
    if name=='free':return {},None
    if name=='portable':return dict(OMP_PLACES='cores',OMP_PROC_BIND='close'),tuple((i,)for i in range(18))
    if name=='cluster':return dict(OMP_PLACES='{12:6},{0:6},{6:6}',OMP_PROC_BIND='spread'),CLUSTERS
    grid={'core':tuple(range(18)),'mix':CORES,'front':SUPERS}[name]
    order=tuple((v,)for v in grid)
    return dict(OMP_PLACES=','.join('{'+str(x)+'}'for x in grid),OMP_PROC_BIND='close'),order
def parts(label):
    where,selector=label.split('/',1)
    engine,regular=selector.split('-',1)
    need(engine in ('orig','sme','neon','clean'),'backend')
    return where,engine,regular
def spec(label,p):
    where,engine,regular=parts(label)
    if p['fixed']:s=measure.spec(engine+'-'+regular,p)
    else:
        need(engine=='orig','CPU-only baseline')
        s=decode.spec(regular,p)
    values,_=placement(where)
    s['env'].update(OMP_DISPLAY_AFFINITY='TRUE',OMP_AFFINITY_FORMAT='W%n/%N=%A',**values)
    s.update(label=label,allow_err=True)
    return s
def expand(s):
    result=[]
    for v in s.split(','):
        if '-'not in v:result.append(int(v))
        else:
            a,z=map(int,v.split('-'))
            result.extend(range(a,z+1))
    return tuple(result)
def verify(err,expected,where):
    need(err and len(err)<2048,'worker diagnostics '+err[:120])
    _,p=placement(where)
    lines=err.splitlines()
    seen=collections.defaultdict(list)
    for line in lines:
        re_match=re.fullmatch(r'W(\d+)/(\d+)=([0-9,-]+)',line.strip())
        need(re_match,'message '+line[:96])
        index,total=map(int,re_match.groups()[:2])
        mask=expand(re_match[3])
        need(0<=index<total<=18,'worker IDs')
        if where=='free':need(mask==tuple(range(18)),'inherited set')
        elif where=='cluster':need(mask in p,'cluster set')
        else:need(mask==p[index],'wrong CPU')
        seen[total].append((index,mask))
    for size in set(expected):
        need(size in seen and set(i for i,m in seen[size])==set(range(size)),'team size '+str(list(seen)))
        if where=='cluster':
            group=dict(seen[size])
            nums=[sum(v==q for v in group.values())for q in p]
            need(max(nums)-min(nums)<=1,'unbalanced groups')
    return sorted(seen)
def evaluate(job,s,p):
    where,engine,regular=parts(s['label'])
    teams=verify(job['err'],s['command'][2:4],where)
    if p['fixed']:data=measure.evaluate(job,dict(s,label=engine+'-'+regular),p)
    else:data=decode.evaluate(job,s,p)
    return {**data,'teams':teams}
def validate(items,p):
    if p['fixed']:measure.validate(items,p)
    else:decode.validate(items,p)
def plan(name):
    cfg=b.read(D/'binding.json')[name]
    labels=cfg['labels']
    isfixed=cfg.get('fixed',False)
    base=decode.plan('preflight')['inputs']
    modules=measure.info([k.split('/',1)[1]for k in labels])if isfixed else {}
    return dict(name=name,base=labels[0],inputs=base,order=study.design(labels,cfg.get('repeat',1),
        limit=cfg.get('limit')),module=modules,window=cfg['window'],temperature=55,args=cfg['args'],fixed=isfixed)
if __name__=='__main__':study.cli()
