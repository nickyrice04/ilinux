"""AC trials of the deployed CPU service. Unprivileged, no interactive auth."""
import os, sys, time, json, tempfile, fcntl, stat, hashlib, signal, statistics as stats
from pathlib import Path
import subprocess as sp
from contextlib import contextmanager
import argparse
D = Path(__file__).resolve().parent
sys.path[:0] = [str(D),str(D.parent/'cpu')]
import meter as m, control as c
import lab, encode
from codec import ffmpeg

MODEL = json.loads(lab.READOUT.read_bytes())['metrics']
def need(test,msg):
    if not test:raise RuntimeError(msg)
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def line(fp,**data):
    print(json.dumps(data,separators=(',',':'),allow_nan=False),file=fp,flush=True)

def service():
    info = sp.check_output(['systemctl','show','eyelinux-cpu','-p','MainPID,ActiveState,NRestarts,CPUUsageNSec,MemoryCurrent'],text=True)
    d = dict(l.split('=',1) for l in info.splitlines())
    need(d['ActiveState']=='active' and int(d['MainPID'])>1,'service inactive')
    return d
def preflight():
    need(os.getuid()==1000 and os.geteuid()==1000 and os.sched_getaffinity(0)==set(range(18)),
         'normal desktop access and all 18 CPUs required')
    for path, digest in ((lab.BENCH,'4f91fc3b790eac0c4605a21aed11548989e5fcdcdfc39e9844621e41a2b38f65'),
                         (lab.WORK,'f0798d72139ee0fe2e4538edf6a8be477a4f4348e1e6f78d8fb24954b656b8bf'),
                         ('/usr/local/lib/eyelinux-cpu.py',sha(D/'governor.py')),
                         ('/etc/systemd/system/eyelinux-cpu.service',sha(D/'eyelinux-cpu.service'))):
        need(sha(path)==digest,'unverified path '+str(path))
    need(int(m.POWER.read_bytes()) and int(m.PANEL.read_bytes())>0,'connect AC and leave display on')
    lab.thermal.sample()
    ffmpeg.verified_argv()
    if c.WAKE.exists():
        from response import build
        for path,data in [('/usr/local/lib/eyelinux-cpu-responsive.py',build.smart()),
                          ('/usr/local/lib/eyelinux-thermal-wake.py',build.render())]:
            need(Path(path).read_text()==data,'changed response code')
    if c.SINGLE.exists():
        from light import install
        ns,_=install.setup()
        if c.TIMING.exists():
            from cadence import install as timing
            timing.checked()
            c.timing()
        else:ns.layout(True)
        c.single()
    return service()

@contextmanager
def lease():
    # Block other tools, but intentionally let the deployed automatic controller respond.
    path=Path('/run/user/1000/eyelinux-v10.lock')
    fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,0o600)
    try:
        st=os.fstat(fd)
        need(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_nlink==1,'lab lease unsafe')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)

class Run:
    def __init__(self,folder,limit=80):
        self.folder=folder
        self.panel=int(m.PANEL.read_bytes())
        self.start=c.selection()
        self.stamp=None
        self.old=m.counters()
        self.obs=[]
        self.limit=limit
        self.burst=c.single() if c.SINGLE.exists() else 0
        self.busy_high=0
        self.observer=None
        self.log=(folder/'events.jsonl').open('x',buffering=1)
        self.samples=(folder/'data.jsonl').open('x',buffering=1)
    def select(self,code):
        if self.stamp:need(c.MODE.stat().st_mtime_ns==self.stamp,'manual override')
        self.stamp=c.select(c.NAMES[code])
        line(self.log,event='selected',code=code,t=time.monotonic(),mtime=self.stamp)
    def sample(self):
        # The controller publishes a new state only *after* changing the
        # request. Observe that state first, then check request and policy
        # files. The converse can pair a new hold with an old request.
        info=c.status()
        if self.observer is not None:self.observer.publication(info)
        q,self.old=m.read(self.old,True)
        q.update(state=info['state'],mode=info['profile'])
        try:
            if self.observer is not None:self.observer.sample(q,info)
        finally:
            line(self.samples,**q)
            self.obs.append(q)
        need(q['panel']==self.panel>0 and q['ac']==1,'display or AC changed')
        need(1<q['C']<self.limit and 1<q['temp']<self.limit and 0<q['W']<190 and -.5<q['age']<2.8,'hotspot or sensor guard')
        need(not any(q['events'].get(k,0) for k in ('hard','down','sensor-lost')),'thermal event')
        need(q['state'] not in ('external control','inhibited','power saver or profile unavailable')
             and (q['state'] not in ('telemetry unavailable','guard hold') or
                  (self.observer is not None and 'observed_stock' in q)),'guard '+q['state'])
        extra=(self.burst,) if self.burst else ()
        need(q['request'] in (1344,1644,2100,2304,2652,2964)+extra and
             max(q['high'])<=max(2964,self.burst),'unexpected CPU request')
        if max(q['high'])>2964 or q['request']>2964:
            need(q['mode']=='H' and self.burst in c.BURSTS[1:] and q['C']<73,'extra burst guard')
            self.busy_high=self.busy_high+1 if q['busy']>2.3 or max(q['low'])>300 else 0
            need(self.busy_high<=3,'extra clock under broad load or pinned minimum')
        else:self.busy_high=0
        if self.stamp:need(c.MODE.stat().st_mtime_ns==self.stamp,'manual override')
        return q
    def wait(self,seconds,predicate=lambda x:True,timeout=110):
        t=time.monotonic()
        while True:
            v=self.sample()
            if v['t']>=t+seconds and predicate(v):return v
            need(v['t']<t+timeout,'time out on settling')
            time.sleep(.091)
    def settle(self,code,baseline=4.5,temp=61):
        self.select('S')
        self.wait(.5,lambda v: v['high']==[1992,1992,1980] and v['applied']==2100 and v['C']<temp)
        if code!='S':self.select(code)
        self.wait(baseline,lambda v:v['C']<temp+1 and v['busy']<2.4 and
            (code in 'DIQLR' or v['high']==[1992,1992,1980] and v['applied']==2100))
    def run(self,cmd,timeout=20,*,env=None,reject=None):
        start=time.monotonic()
        p=sp.Popen(cmd,stdout=sp.PIPE,stderr=sp.PIPE,stdin=sp.DEVNULL,start_new_session=True,env=env)
        try:
            while p.poll() is None:
                self.sample()
                need(time.monotonic()-start<timeout,'job ran too long')
                try:p.wait(timeout=.083)
                except sp.TimeoutExpired:pass
            stop=time.monotonic()
            out,err=p.communicate(timeout=1)
            need(p.returncode==0,'worker failed '+str(p.returncode)+' '+err.decode(errors='replace')[:128])
            if reject is not None:need(reject not in err,'worker reported an error')
            self.sample()
            return dict(argv=cmd,begin=start,end=stop,value=out.decode('ascii').strip())
        finally:
            if p.poll() is None:
                os.killpg(p.pid,signal.SIGKILL)
                p.wait(timeout=3)

@contextmanager
def capture(tag):
    os.umask(0o077)
    def finish(*_):raise KeyboardInterrupt
    for sig in (signal.SIGHUP,signal.SIGTERM):signal.signal(sig,finish)
    with lease():
        info=preflight()
        folder=Path(tempfile.mkdtemp(dir=D/'runs',prefix=tag+'-'))
        print(folder,flush=True)
        r=Run(folder)
        ok=False
        line(r.log,event='begin',original=r.start,service=info,t=time.monotonic(),
             wake=c.WAKE.read_text() if c.WAKE.exists() else None,level=r.burst,timing=c.timing())
        try:
            yield r
            ok=True
        finally:
            try:
                if r.stamp and c.MODE.stat().st_mtime_ns==r.stamp:
                    c.select('stock')
                    end=time.monotonic()+5
                    while time.monotonic()<end and not lab.thermal.original():time.sleep(.1)
                    need(lab.thermal.original(),'stock not confirmed')
                    if r.start!='stock':c.select(r.start)
                    line(r.log,event='restored',mode=r.start,t=time.monotonic(),
                         level=c.single() if c.SINGLE.exists() else 0)
            finally:
                r.samples.close()
                r.log.close()
        after=service()
        need(ok and info['MainPID']==after['MainPID'] and info['NRestarts']==after['NRestarts'],'service restart')
        (folder/'complete').write_text(json.dumps(after)+'\n')

def peak(r,code,threads,kind,reps=7):
    r.settle(code,3.1,61)
    cmd=lab.cpubench(threads,kind)
    values=[]
    for i in range(reps):
        job=r.run(cmd,5)
        result=json.loads(job.pop('value'))
        lab.validate(cmd,result)
        job.update(result=result)
        values.append(job)
    first,last=values[0]['begin'],values[-1]['end']
    r.wait(3,lambda v:v['applied']==2100 and v['request']==2100,9)
    line(r.log,event='peak',code=code,threads=threads,kind=kind,jobs=values)
    rates=[v['result']['aggregate_median'] for v in values]
    target=MODEL[f'{kind} {threads}T']['median']
    changed=[x for x in r.obs if first<x['t']<last+3 and x['high'][0]>1992]
    print(code,kind,threads,'first then last three',round(rates[0],1),round(stats.median(rates[-3:]),1),
          'of Mac %',round(100*rates[0]/target,1),round(100*stats.median(rates[-3:])/target,1),
          'peak MHz',max((x['high'][0] for x in changed),default=1992),
          'C',max(x['C'] for x in r.obs if first<x['t']<last+3),flush=True)

def recover(rows,start,end):
    active=[r for r in rows if start<=r['t']<=end and r['request']>2100]
    reaches=[r for r in rows if start<=r['t']<=end and r['high'][0]>1992]
    resets=[r for r in rows if r['t']>end and r['request']==2100 and r['applied']==2100
            and r['high']==[1992,1992,1980]]
    return dict(request_s=active[0]['t']-start if active else None,
                raised_s=reaches[0]['t']-start if reaches else None,
                peak_MHz=max((r['high'][0]for r in reaches),default=1992),
                restored_s=(resets[0]['t']-end if resets else None) if reaches else 0)

def metrics(rows,job,horizon):
    a,b=job['begin'],job['end']
    base=lab.window(rows,a-3,a)
    tail=lab.window(rows,a,b+7)
    fixed=lab.window(rows,a,a+horizon)
    start=lab.window(rows,a,a+.75)
    same=[x for x in rows if a-3<=x['t']<=a+horizon]
    heat=lab.window([dict(x,W=x['heat_W']) for x in rows],a,a+horizon)
    need(start['n']>=3 and min(fixed['updates'],tail['updates'])>=6,'inactive meter')
    return dict(s=b-a,J=tail['J'],equal_J=fixed['J'],active_J=fixed['J']-base['W']*horizon,
                heat_J=heat['J'],base_W=base['W'],C=max(tail['peak'],fixed['peak']),
                charge_A=stats.mean(x['charge_A'] for x in same),
                **recover(rows,a,b))

def fixed_cmd(kind,threads):
    if kind in ('encode','fast'):
        return (encode.FF if kind=='encode' else [str(Path.home()/'.local/bin/eyelinux-ffmpeg'),*encode.FF[1:]]),24
    if kind in ('work','vector'):
        tag=0 if kind=='work' else 3
        return lab.work(tag,tag,threads,1650),17
    raise RuntimeError('unrecognized test workload')

def validate_fixed(job,kind,threads):
    cmd,horizon=fixed_cmd(kind,threads)
    need(job['argv']==cmd,'wrong executable')
    if kind in ('encode','fast'):
        need(job['value']==encode.KNOWN,'encoder hash changed')
    else:
        lab.validate(cmd,json.loads(job['value']))

def fixed(r,code,kind,threads,event='fixed'):
    r.settle(code,4.5 if code in 'SAEFHJ' else 9.5,60)
    cmd,horizon=fixed_cmd(kind,threads)
    first=len(r.obs)-45
    job=r.run(cmd,horizon-1)
    validate_fixed(job,kind,threads)
    end=max(job['begin']+horizon,job['end']+7)
    r.wait(max(0,end-time.monotonic())+.2)
    obs=r.obs[max(0,first):]
    data=metrics(obs,job,horizon)
    line(r.log,event=event,code=code,kind=kind,threads=threads,horizon=horizon,job=job,metrics=data)
    print(code,kind,*(f'{k} {v:.2f}' for k,v in data.items() if k in ('s','J','equal_J','base_W','C','peak_MHz','restored_s')and v is not None),flush=True)

def cli():
    p=argparse.ArgumentParser()
    p.add_argument('kind',choices=['fma','intmix','freq','encode','fast','work','vector'])
    p.add_argument('modes')
    p.add_argument('--threads',type=int,choices=[1,6,12,18],default=18)
    p.add_argument('--reps',type=int,default=7)
    a=p.parse_args()
    need(0<len(a.modes)<=60 and set(a.modes)<=set(c.NAMES),'unknown mode')
    with capture(a.kind+str(a.threads)) as r:
        for code in a.modes:
            if a.kind in ('fma','intmix','freq'):
                peak(r,code,a.threads,a.kind,a.reps)
            else:
                fixed(r,code,a.kind,a.threads)

if __name__=='__main__':cli()

