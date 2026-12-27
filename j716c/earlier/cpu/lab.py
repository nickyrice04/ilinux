"""Unprivileged fixed work and control measurements for this J716c."""
from pathlib import Path
import os,time,hashlib,json,statistics,math,tempfile,signal,subprocess as sp,sys
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D.parent/'auto'),str(D.parent/'reuse')]
import guard as thermal
from session_lock import acquire
need=thermal.require
clock=time.monotonic
HOME=Path.home()
BENCH=HOME/'eyelinux/build/match/bin/cpubench'
WORK=D/'work'
POWER=Path('/sys/class/hwmon/hwmon10')
PANEL=Path('/sys/class/backlight/apple-panel-bl')
POL=thermal.POL
BASE=thermal.BASE
READOUT=HOME/'eyelinux/benchmarks/results/macos-2026-12-12-match/peak.json'
def sanity():
    thermal.baseline()
    need(os.getuid()!=0 and os.sched_getaffinity(0)==set(range(18)),'need all 18 CPUs as ordinary user')
    need((POWER/'power1_label').read_text().strip()=='Total System Power' and
         (POWER/'temp7_label').read_text().strip()=='TCMb','unexpected sensors')
    for f,h in [(WORK,'f0798d72139ee0fe2e4538edf6a8be477a4f4348e1e6f78d8fb24954b656b8bf'),
                (BENCH,'4f91fc3b790eac0c4605a21aed11548989e5fcdcdfc39e9844621e41a2b38f65')]:
        need(hashlib.sha256(f.read_bytes()).hexdigest()==h,'binary changed '+f.name)
    need(all((POL/f'policy{i}/scaling_governor').read_text().strip()=='schedutil' for i in (0,6,12)),
         'different governor')
    need(display()>0,'display off')
    sp.run([WORK,'--check'],stdout=sp.DEVNULL,timeout=3,check=True)
def display():
    return int((PANEL/'actual_brightness').read_text())
def freqs(name):
    return [int((POL/f'policy{i}'/name).read_text()) for i in (0,6,12)]
def read():
    state=thermal.sample()
    w=int((POWER/'power1_input').read_text())/1e6
    t=max(int((POWER/'temp7_input').read_text())/1e3,state['die_c'])
    need(0<w<250 and 0<t<84,'power or hotspot limit')
    return dict(t=clock(),W=w,C=t,fan=state['fans_rpm'],panel=display(),
        request=state['requested_khz'],maximum=list(thermal.limits()),minimum=freqs('scaling_min_freq'),
        current=freqs('scaling_cur_freq'))
def window(rows,start,end):
    need(rows[0]['t']<=start<end<=rows[-1]['t'],'measurement bounds')
    total=0
    used=[]
    for x,y in zip(rows,rows[1:]):
        lo=max(x['t'],start);hi=min(y['t'],end)
        if hi<=lo:continue
        dt=y['t']-x['t']
        need(0<dt<.6,'power telemetry gap')
        w=x['W']+(y['W']-x['W'])*((lo+hi)*.5-x['t'])/dt
        total+=w*(hi-lo)
        used.append(x)
    return dict(s=end-start,J=total,W=total/(end-start),peak=max(r['C']for r in used),n=len(used),
                updates=sum(a['W']!=b['W'] for a,b in zip(used,used[1:])))
def work(kernel=0,policy=0,n=18,tiles=720):
    return list(map(str,(WORK,kernel,policy,n,n*tiles)))
def cpubench(n=18,kernel='fma'):
    return [str(BENCH),kernel,'-t',str(n),'-s','0.35','-r','1']
def validate(argv,value):
    if argv[0]==str(WORK):
        k,p,n,size=map(int,argv[1:])
        need([value[x]for x in ('kernel','policy','threads','chunks','iters')]==[k,p,n,size,1048576] and
             len(value['workers'])==n and all(w[2]>0 for w in value['workers']) and
             sum(w[2] for w in value['workers'])==size and value['checksum']>0 and
             math.isclose(value['GFLOPs'],size*1048576*192e-9) and
             math.isclose(value['rate']*(value['t1']-value['t0']),value['GFLOPs'],rel_tol=1e-5),'work validation')
    elif argv[0]==str(BENCH):
        need(value['kernel']==argv[1] and value['threads']==int(argv[3]) and
             value['qos']=='none' and value['reps']==1 and value['aggregate_median']>0,'control failed')
    else:raise RuntimeError('unexpected worker')
class Session:
    def __init__(self,name,tick=None,check=None):
        self.folder=Path(tempfile.mkdtemp(dir=D/'runs',prefix=name+'-'))
        self.panel=display()
        self.tick=tick
        self.check=check
        self.count=0
        self.next=0
        self.rows=[]
        self.samples=(self.folder/'meter.jsonl').open('x',buffering=1)
        self.log=(self.folder/'results.jsonl').open('x',buffering=1)
        print('Results',self.folder,flush=True)
    def __enter__(self):
        self.sample()
        return self
    def __exit__(self,*_):
        self.samples.close()
        self.log.close()
    def sample(self):
        if self.tick:self.tick()
        x=read()
        need(x['panel']==self.panel>0,'display changed')
        if self.check:self.check(x)
        else:need(x['request']==2100000 and tuple(x['maximum'])==BASE,'unexpected policy')
        self.rows.append(x)
        print(json.dumps(x),file=self.samples)
        return x
    def rest(self,seconds,until=None,timeout=120):
        start=clock()
        while True:
            x=self.sample()
            if clock()-start>=seconds and (not until or until(x)):return x
            need(clock()-start<timeout,'recovery or ramp timed out')
            time.sleep(.097)
    def run(self,argv,timeout=12,validator=validate,decode=json.loads):
        self.sample()
        start=clock()
        p=sp.Popen(argv,stdout=sp.PIPE,stderr=sp.PIPE,stdin=sp.DEVNULL,start_new_session=True)
        try:
            while p.poll() is None:
                self.sample()
                need(clock()-start<timeout,'workload timeout')
                try:p.wait(timeout=.085)
                except sp.TimeoutExpired:pass
            stop=clock()
            stdout,err=p.communicate(timeout=1)
            need(not p.returncode,'worker failed '+str(p.returncode)+' '+err.decode(errors='replace')[:100])
            value=decode(stdout)
            validator(argv,value)
            self.sample()
            return dict(argv=argv,begin=start,end=stop,output=value)
        finally:
            if p.poll() is None:
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                p.wait(timeout=3)
    def record(self,**row):
        self.count+=1
        print(json.dumps(dict(index=self.count,**row),allow_nan=False),file=self.log)
    def done(self):
        thermal.baseline()
        with (self.folder/'complete').open('x') as f:print(self.count,file=f)
def signals():
    os.umask(0o077)
    def cancel(*_):raise KeyboardInterrupt
    for sig in (signal.SIGHUP,signal.SIGTERM):signal.signal(sig,cancel)
