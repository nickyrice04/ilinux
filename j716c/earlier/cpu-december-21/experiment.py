#!/usr/bin/python3 -IB
"""Owner-supervised, finite comparison of two bounded request-timing changes.

--check performs a read-only validation of this boot and the lab artifacts.
--trial uses an expiring selection and a temporary requester in /run, monitors
the original thermal service, and restores the original unit on every exit.
"""
import argparse,base64,contextlib,hashlib,importlib,json,os,resource,select,signal,stat
import subprocess as sp,sys,tempfile,time,statistics
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path[:0]=[str(HERE),str(ROOT/'parity/src'),str(ROOT/'reuse')]
import reserve_guard as g,generate,watch,session_lock
b=watch.b
lab=b.t
need=g.must
GUARD='4f7c71c066d31ddc54e48637887e6e4d045ad1fc7b3666d6241ab6042703435c'
ARTIFACTS={
    HERE/'reserve_guard.py':GUARD,
    HERE/'candidate.py':g.PIN,
    ROOT/'cpu/work':'f0798d72139ee0fe2e4538edf6a8be477a4f4348e1e6f78d8fb24954b656b8bf',
    Path('/usr/bin/ffmpeg'):'fc5db7b88a2a96e9a9036fbc9533d8b3ec16abbc31526b285e996ae1d81b9fcd',
}
SAMPLES={'light':('work',1),'medium':('work',6),'wide':('work',18),'encode':('encode',16)}
REST=31.0
RETRIES=2
ORDERS={'pilot':[('light','01'),('medium','10'),('wide','01')],
        'light':[('light','01101001')],
        'parallel':[('medium','1001'),('wide','0110'),('encode','1001')],
        'full':[('light','01101001'),('medium','1001'),('wide','0110'),('encode','1001')]}
def source():
    for p,h in ARTIFACTS.items():
        need(p.resolve()==p and not p.lstat().st_mode&0o022 and g.digest(p.read_bytes())==h,'drift '+str(p))
    data=generate.image().encode()
    need(g.digest(data)==g.PIN,'generated candidate changed')
    body=(HERE/'reserve_guard.py').read_text()
    need(body.count('PAYLOAD=None')==1,'guard template')
    blob=base64.b64encode(data)
    return body.replace('PAYLOAD=None',f'import base64\nPAYLOAD=base64.b64decode({blob!r},validate=True)')
def preflight():
    need(sys.flags.isolated and os.getuid()==os.geteuid()==1000 and
         ROOT==Path.home()/'Projects/eyelinux','owner session')
    compile(source(),'<guard>','exec')
    g.controls()
    g.check_host()
    return b.settings()
def setkey(value):
    need(value in '01' and len(value)==1,'mode')
    fd=os.open(g.KEY,os.O_WRONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        m=os.fstat(fd)
        need(stat.S_ISREG(m.st_mode) and m.st_size==1 and m.st_uid==1000 and m.st_nlink==1 and
             m.st_gid==0 and stat.S_IMODE(m.st_mode)==0o640,'bad key')
        expected=b'T' if value=='1' else b'0'
        need(os.pwrite(fd,expected,0)==1 and g.KEY.read_bytes()==expected,'key readback')
    finally:os.close(fd)
@contextlib.contextmanager
def temporary():
    before=g.check_host()
    g.health(55)
    cmd=['/usr/bin/sudo','-n','--','/usr/bin/python3','-I','-S','-B','-c',source()]
    proc=None
    try:
        with session_lock.inhibit():
            proc=sp.Popen(cmd,cwd='/',stdin=sp.PIPE,stdout=sp.PIPE,bufsize=0)
            need(select.select([proc.stdout],[],[],40)[0],'requester startup timeout')
            reply=proc.stdout.readline(100).split()
            need(len(reply)==3 and reply[0]==b'ACTIVE' and int(reply[2])==before[0] and
                 int(reply[1])==g.state(g.UNIT,True) and proc.poll() is None,'activation failed')
        print('Temporary requester',int(reply[1]),'· unchanged thermal controller',before[0],flush=True)
        yield proc
    finally:
        mask=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGINT,signal.SIGTERM,signal.SIGHUP})
        try:
            if proc:
                with contextlib.suppress(Exception):setkey('0')
                with contextlib.suppress(OSError):proc.stdin.write(b'R')
                proc.stdin.close()
                status=proc.wait(timeout=75)
                msg=proc.stdout.read()
                proc.stdout.close()
                need(g.check_host()[0]==before[0],'thermal controller or restoration')
                print('Original requester and thermal controller verified.',flush=True)
                need(status==0 and msg==b'RESTORED\n','guard ended early')
        finally:signal.pthread_sigmask(signal.SIG_SETMASK,mask)
def line(f,d):print(json.dumps(d,allow_nan=False,separators=(',',':')),file=f,flush=True)
class Observe:
    def __init__(self,fp):
        self.fp=fp
        self.sensors=watch.Sensors()
        self.rows=[]
        self.guard=None
        self.last_end=None
    def take(self,phase):
        if self.guard:need(self.guard.poll() is None,'guard exited')
        v=self.sensors.take()
        v.update(phase=phase,soc=int((watch.battery/'capacity').read_bytes()),
                 state=json.loads(g.STATUS.read_bytes())['state'])
        line(self.fp,v)
        need(v['soc']>=99 and v['ac']==1 and abs(v['charge_A'])<.15 and
             0<v['battery_C']<42 and 0<min(v['temp'],v['C'])<=max(v['C'],v['temp'])<76 and
             0<v['W']<155 and v['thermal_fans']==0 and -.5<v['age']<2.7 and
             not any(v['events'].get(k) for k in ('down','hard','sensor-lost')) and
             max(v['high'])<=3696 and v['request']<=3696 and v['panel']>0 and
             v['state'] not in ('external control','telemetry unavailable'),'power, CPU or temperature guard')
        if self.rows:
            need(v['panel']==self.rows[0]['panel'],'panel changed')
        self.rows.append(v)
        return v
    def quiet(self,limit=52,seconds=6):
        start=time.monotonic()
        while True:
            t=self.take('settle')
            need(t['t']-start<225,'no cool interval')
            if (t['t']-start>seconds and (self.last_end is None or t['t']-self.last_end>=REST)
                and len(self.rows)>25 and all(
                m['state']=='ready' and b.settled(m) and max(m['C'],m['temp'])<limit and
                not any(m['rpm']+m['targets']) and m['busy']<1.75 for m in self.rows[-24:])):
                return
            time.sleep(.124)
    def run(self,kind,k):
        name,threads=SAMPLES[kind]
        cmd,window=lab.fixed_cmd(name,threads)
        need(cmd[0] in map(str,ARTIFACTS),'worker path')
        self.quiet()
        setkey(k)
        a=time.monotonic()
        try:
            proc=sp.Popen(cmd,cwd='/',stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.DEVNULL,
                          env={'PATH':'/usr/bin','LC_ALL':'C'},start_new_session=True)
            try:
                while proc.poll() is None:
                    self.take('work')
                    need(time.monotonic()-a<window-3,'work timeout')
                    try:proc.wait(timeout=.112)
                    except sp.TimeoutExpired:pass
                e=time.monotonic()
                need(proc.returncode==0,'worker failed')
                value=proc.stdout.read(60000).decode().strip()
                lab.validate_fixed(dict(argv=cmd,value=value),name,threads)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(5)
                proc.stdout.close()
        finally:
            with contextlib.suppress(FileNotFoundError):setkey('0')
        while self.take('tail')['t']<max(a+window+.2,e+7.25):time.sleep(.125)
        job=dict(case=kind,enabled=k=='1',start=a,end=e,s=e-a,cmd=cmd,value=value,horizon=window)
        self.last_end=e
        return job
def disturbed(rows,j):
    # A second task during the idle tail can cost more than the change
    # measured here. Reject on the same independent criterion in both arms.
    # Never retry a safety failure, incorrect result, or a slow measurement.
    stop=j['end']
    tail=[v for v in rows if stop+1.5<=v['t']<=stop+7]
    need(len(tail)>=20,'incomplete recovery')
    if not b.settled(tail[-1]):return 'new request at recovery boundary'
    if sum(v['busy']>=2.5 for v in tail)>=4:return 'concurrent work in recovery'
    return None
def measure(rows,j):
    a,e=j['start'],j['end']
    live=[v for v in rows if a<=v['t']<=e]
    seg=[v for v in rows if a<=v['t']<=e+7]
    need(len(live)>=6 and b.settled(seg[-1]) and e<a+j['horizon'],'measurement span')
    def energy(x,y):return b.lab.window(rows,x,y)
    perf=energy(a,e)
    tail=energy(a,e+7)
    idle=energy(a-4,a)
    common=energy(a,a+j['horizon'])
    return dict(s=e-a,J=perf['J'],tail_J=tail['J'],fixed_J=common['J'],idle_W=idle['W'],
        W=perf['W'],begin_C=live[0]['C'],peak_C=max(v['C'] for v in seg),fans=max(max(v['rpm']) for v in seg),
        pct_3696=100*sum(v['applied']==3696 for v in live)/len(live),
        pct_2964=100*sum(v['applied']==2964 for v in live)/len(live),
        pct_hold=100*sum(v['state']=='guard hold' for v in seg)/len(seg))
def summarize(metrics,order):
    out={}
    for kind in set(m['case'] for m in order):
        medians=[]
        for mode in (False,True):
            seq=[m for m,j in zip(metrics,order,strict=True) if j['case']==kind and j['enabled']==mode]
            medians.append({k:statistics.median(v[k] for v in seq) for k in seq[0]})
        before,after=medians
        out[kind]={'normal':before,'trial':after,'change_pct':{k:(after[k]/before[k]-1)*100
                   for k in ('s','tail_J','fixed_J')}}
    return out
def run(plan):
    need(sys.stdin.isatty() and sys.stderr.isatty(),'requires local tty for transient setup')
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    def cancel(*_):raise KeyboardInterrupt()
    for sig in [signal.SIGHUP,signal.SIGINT,signal.SIGTERM]:signal.signal(sig,cancel)
    with lab.lease():
        snapshot=preflight()
        folder=Path(tempfile.mkdtemp(dir=HERE.parent/'logs',prefix='cpu-'))
        print(folder,flush=True)
        b.write(folder/'plan.json',dict(name=plan,order=ORDERS[plan],settings=snapshot,pin=g.PIN,
                   guard=GUARD,code=g.digest(Path(__file__).read_bytes())))
        jobs=[];metrics=[];skipped=0
        with (folder/'meter.jsonl').open('x') as meter, (folder/'jobs.jsonl').open('x') as work, \
                (folder/'attempts.jsonl').open('x') as attempts:
            r=Observe(meter)
            r.quiet()
            with temporary() as proc:
                r.guard=proc
                for case,order in ORDERS[plan]:
                    for candidate in order:
                        for attempt in range(RETRIES+1):
                            job=r.run(case,candidate)
                            issue=disturbed(r.rows,job)
                            line(attempts,dict(index=len(jobs),attempt=attempt,job=job,rejected=issue))
                            if not issue:break
                            skipped+=1
                            print(case,candidate,'excluded:',issue,flush=True)
                            need(attempt<RETRIES and skipped<=6,'recovery repeatedly disturbed')
                        m=measure(r.rows,job)
                        jobs.append(job);metrics.append(m)
                        line(work,job)
                        print(case,candidate,*(f'{k}={m[k]:.2f}' for k in ('s','tail_J','fixed_J','begin_C','peak_C','pct_3696','pct_2964','pct_hold')),flush=True)
            r.guard=r.last_end=None
            r.quiet(limit=56,seconds=5)
        restored=preflight()
        need(snapshot['state']==restored['state'] and snapshot['controls']==restored['controls'],'changed settings')
        report=summarize(metrics,jobs)
        b.write(folder/'ok.json',dict(settings=restored,metrics=metrics,summary=report,skipped=skipped,
              proof={k:g.digest((folder/k).read_bytes()) for k in ('plan.json','meter.jsonl','jobs.jsonl','attempts.jsonl')}))
        print(json.dumps(report,indent=2))
if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--trial',choices=ORDERS)
    group.add_argument('--check',action='store_true')
    args=parser.parse_args()
    if args.check:
        now=preflight()
        print('Preflight passed at defaults. No service changes.')
    else:run(args.trial)
