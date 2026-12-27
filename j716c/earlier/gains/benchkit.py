"""User-only measurements on the installed AC profile. No raw input or window titles."""
import json, os, signal, sys, time, tempfile, hashlib, subprocess as sp, statistics as st
from contextlib import contextmanager
from pathlib import Path

D = Path(__file__).resolve().parent
AD = D.parent/'adaptive'
RUNS = D/'runs'
sys.path.insert(0,str(AD))
import trial as t
from trial import c, lab, need, m, line
import decline
sys.path.insert(0,str(AD))
import verify

def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(Path(p).read_bytes())
def rows(p):return [json.loads(x)for x in Path(p).read_bytes().splitlines()]
def compact(x):return json.dumps(x,separators=(',',':'),allow_nan=False)
def write(p,data):
    p=Path(p)
    with tempfile.NamedTemporaryFile(dir=p.parent, mode='w',delete=False) as f:
        print(json.dumps(data,indent=2,allow_nan=False),file=f)
    os.replace(f.name,p)
def settings():
    v=verify.verify()
    need(v['selection']=='adaptive' and v['timing']=='short' and v['wake'] and v['single_mhz']==3696
        and v['power']=='AC' and v['balanced'] and v['display'][3]==120 and v['animations']=='false',
        'profile or display changed')
    return dict(services={k:[q['MainPID'],q['NRestarts']]for k,q in v['services'].items()},
                state={k:v[k]for k in ('selection','timing','wake','single_mhz','power','balanced','display','animations','portal')},
                controls=controls())
def controls():
    return [[p.read_text(),p.stat().st_mtime_ns]for p in (c.WAKE,c.SINGLE,c.TIMING)]
def settled(x):
    return x['request']==x['applied']==2100 and x['high']==[1992,1992,1980]
def quiet(r,seconds=3.5,temp=56,mode='H'):
    def ready(q):
        return (q['mode']==mode and settled(q) and q['state'] in ('ready','stock selected')
                and max(q['C'],q['temp'])<temp and q['busy']<1.8)
    r.wait(seconds,lambda q:len(r.obs)>=4 and all(ready(v) for v in r.obs[-4:]),150)
def select(r,mode):
    need(mode in 'HFJS' and len(mode)==1,'only authorized automatic profiles')
    if c.selection()==c.NAMES[mode]:return
    r.wait(.55,lambda q:len(r.obs)>=4 and all(settled(v)for v in r.obs[-4:]),60)
    r.select(mode)
def mode_ready(r,mode='H',seconds=3.6,temp=56):
    need(controls()==r.controls,'settings changed')
    if c.selection()!=c.NAMES[mode]:
        select(r,mode)
    quiet(r,seconds,temp,mode)
def run_job(r, argv, *, timeout=24, env=None, cwd=None, max_output=2000000, allow_err=False):
    cmd=[str(v)for v in argv]
    with tempfile.TemporaryFile()as out,tempfile.TemporaryFile()as err:
        start=time.monotonic()
        p=sp.Popen(cmd,stdout=out,stderr=err,stdin=sp.DEVNULL,env=env,cwd=cwd,start_new_session=True)
        try:
            while p.poll() is None:
                r.sample()
                need(time.monotonic()-start<timeout,'time limit')
                try:p.wait(timeout=.086)
                except sp.TimeoutExpired:pass
            stop=time.monotonic()
            r.sample()
            out.seek(0);err.seek(0)
            ans=out.read(max_output+1)
            diag=err.read(65536)
            need(len(diag)<65536,'diagnostics exceeded 64 KiB')
            need(p.returncode==0 and len(ans)<=max_output and (allow_err or not diag),
                 'job result '+str(p.returncode)+' '+diag.decode('utf8','replace'))
            return dict(argv=cmd,begin=start,end=stop,value=ans.decode('utf8').strip(),
                        err=diag.decode('utf8','replace') if allow_err else '')
        finally:
            if p.poll() is None:
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                p.wait(timeout=3)
def finish(r,job,horizon=0,tail=7):
    stop=max(job['end']+tail,job['begin']+horizon)
    r.wait(max(0,stop-time.monotonic())+.21,settled,timeout=horizon+40)
def energy(trace,job,horizon,tail=7):
    a,b=job['begin'],job['end']
    window=[x for x in trace if a-3.45<=x['t']<=max(b+tail,a+horizon)+.21]
    need(a<b and b+min(1,tail)<a+horizon and len(window)>50,'energy window')
    pre=lab.window(window,a-3,a)
    same=lab.window(window,a,a+horizon)
    all_energy=lab.window(window,a,b+tail)
    heat=lab.window([dict(x,W=x['heat_W'])for x in window],a,a+horizon)
    need(same['updates']>=6 and all_energy['updates']>=5,'missing power changes')
    ret=t.recover(window,a,b)
    need(ret['restored_s']is not None,'stock recovery absent')
    return dict(s=b-a,equal_J=same['J'],J=all_energy['J'],heat_J=heat['J'],base_W=pre['W'],
                peak_C=max(x['C']for x in window),charge_A=max(abs(x['charge_A'])for x in window),
                fan=max(max(x['fans'])for x in window),**ret)
def check(trace):
    need(trace and all(q['ac']==1 and q['panel']==trace[0]['panel']>0 and .0<q['W']<190 and
             max(q['C'],q['temp'])<73 and -.5<q['age']<2.8 and max(q['high'])<=3696 and
             not any(q['events'].get(k,0)for k in ('hard','down','sensor-lost')) for q in trace),
         'AC, temperature or limits changed')
    need(settled(trace[-1]),'last observation elevated')
    return decline.review(trace,3696)
@contextmanager
def session(name,plan,*,switch=False):
    os.umask(0o077)
    def interrupt(*_):raise KeyboardInterrupt
    signals={s:signal.signal(s,interrupt)for s in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP)}
    try:
        with t.lease():
            t.preflight()
            start=settings()
            p=Path(tempfile.mkdtemp(dir=RUNS,prefix=name+'-'))
            print(p,flush=True)
            r=t.Run(p,limit=73)
            r.controls=start['controls']
            r.stamp=c.MODE.stat().st_mtime_ns
            initial=r.stamp
            try:
                line(r.log,event='begin',settings=start,plan=plan,t=time.monotonic(),switch=switch)
                with decline.Observe(r):
                    quiet(r,1.1)
                    yield r
                    need(switch or r.stamp==initial,'profile switch')
                    if r.stamp!=initial:select(r,'H')
                    quiet(r,1.1)
                    need(settings()==start,'session changed')
                    quiet(r,.65)
                    check(r.obs)
                    line(r.log,event='end',t=time.monotonic(),selected=c.selection(),settings=start)
            finally:
                try:
                    if switch and r.stamp!=initial and c.MODE.stat().st_mtime_ns==r.stamp and c.selection()!=r.start:
                        c.select(r.start)
                        line(r.log,event='rollback',mode=r.start)
                finally:
                    r.samples.close()
                    r.log.close()
            need(c.selection()==r.start and c.MODE.stat().st_mtime_ns==r.stamp,'manual control changed')
            write(p/'complete',dict(files={f:sha(p/f) for f in ('data.jsonl','events.jsonl')},
                                     peak_C=max(x['C'] for x in r.obs),fan=max(max(x['fans'])for x in r.obs)))
    finally:
        for sig,old in signals.items():signal.signal(sig,old)

def load(folder):
    p=Path(folder)
    complete=read(p/'complete')
    need(complete['files']=={k:sha(p/k)for k in ('data.jsonl','events.jsonl')},'raw input changed')
    first,*items,last=rows(p/'events.jsonl')
    need(first['event']=='begin' and last['event']=='end' and first['settings']==last['settings']
         and last['selected']=='adaptive','incomplete')
    trace=rows(p/'data.jsonl')
    check(trace)
    need(max(x['C'] for x in trace)==complete['peak_C'],'temperature log')
    return first['plan'],[e for e in items if e['event']!='selected'],trace,complete
def result(folder, value, save=True):
    f=Path(folder)/'report.json'
    if save:
        if f.exists():need(read(f)==value,'report differs')
        else:write(f,value)
    return value
