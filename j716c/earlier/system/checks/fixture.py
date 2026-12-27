"""Run a named, fixed CPU fixture in the existing lab. Imported only from a scenario driver."""
import hashlib,json,re,secrets,sys,time
from pathlib import Path
CHECKS=Path(__file__).resolve().parent
SYSTEM=CHECKS.parent
SUMMIT=SYSTEM.parent
ROOT=SUMMIT.parent
LAB=SYSTEM/'lab'
sys.path.insert(0,str(LAB))
from runner import Job,need,init,lease,execute,Monitor
def digest(p):
    need(p.resolve()==p and p.is_file() and p.stat().st_size<=2<<20,'fixture input '+p.name)
    with p.open('rb') as f:data=f.read((2<<20)+1)
    need(len(data)<=2<<20,'read limit')
    return hashlib.sha256(data).hexdigest()
def invocation(label,files,*,driver,guest,mem=512,tasks=32,info=None):
    need(re.fullmatch('[a-z0-9][a-z0-9-]{0,47}',label),'fixture label')
    need(0<len(files)<=140 and mem in (128,256,512,1024,2048) and tasks in (16,32,64),'fixture size')
    files=dict(files,program=guest)
    for k,p in files.items():
        need(re.fullmatch('[A-Za-z0-9_./+-]{1,160}',k) and not k.startswith('/') and '..' not in k and
             p.is_relative_to(ROOT) and p==p.resolve() and ROOT!=p,'fixture file')
    need(guest.parent.is_relative_to(SYSTEM) and guest.name.endswith('.py') and
         sum(p.stat().st_size for p in files.values())<=16<<20,'fixture size or location')
    pins={k:digest(v) for k,v in sorted(files.items())}
    control=[CHECKS/'fixture.py',CHECKS/'fixture_guest.py',*sorted(LAB.glob('*.py')),driver]
    inputs={p.relative_to(ROOT).as_posix():digest(p) for p in control}
    params=dict(label=label,inputs=pins,info=info or {})
    need(len(json.dumps(params,allow_nan=False))<45000,'spec size')
    task=Job(CHECKS/'fixture_guest.py',params,mem,30,tasks,tuple((v,'/opt/'+k) for k,v in files.items()),'/output')
    stamp=time.strftime('%Y%m%d-%H%M%S-')+label+'-'+secrets.token_hex(3)
    d=dict(stamp=stamp,valid=False,params=params,controls=inputs,
           paths={k:f.relative_to(ROOT).as_posix() for k,f in files.items()})
    dest=driver.parent/'evidence'
    dest.mkdir(exist_ok=True)
    need(dest.resolve()==dest and dest.is_relative_to(SYSTEM),'evidence')
    print(stamp,flush=True)
    try:
        init()
        with lease():
            m=Monitor()
            d.update(rows=m.rows,origin=m.origin)
            d['run']=execute(m,[task],work=18,tail=1)
            g=d['run']['jobs'][0]['result']
            need(g['label']==label and g['ok'] is True,g.get('error','guest refused'))
            need(all(digest(ROOT/k)==v for k,v in inputs.items()),'controller changed')
            need(all(digest(f)==pins[k] for k,f in files.items()),'fixture changed')
            d['valid']=True
            print('wall',round(g['duration'],3),'peak MiB',round(d['run']['jobs'][0]['finished']['usage']['memory.peak']/2**20,2))
            return g['data']
    except BaseException as exc:
        d['error']=str(exc)[-2200:]
        raise
    finally:
        with (dest/(stamp+'.json')).open('x') as f:json.dump(d,f,allow_nan=False)
if __name__=='__main__':raise SystemExit('Use the scenario-specific test driver.')
