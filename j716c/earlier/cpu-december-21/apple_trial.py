"""Compare the kernel's Apple High Power and Balanced modes without setting a fan target or CPU cap.
Always launch this as the regular owner. --check, --simulate and --control do not call sudo.
"""
from pathlib import Path
import contextlib,fcntl,hashlib,importlib,os,json,select,signal,subprocess as sp,sys,time,tempfile,types,resource
HERE=Path(__file__).resolve().parents[2]/"parity/src"
sys.path.insert(0,str(HERE))
import labkit as l,watch,cyber
from labkit import b,need,sha,read
p=importlib.import_module('fan-pairs')
PIN='0ddecc385356eacb0fee10ff14a30a5741f25d2962d7d89906f5e62ee1a3248a'
def source():
    payload=(HERE/'platform-guard.py').read_bytes()
    need(hashlib.sha256(payload).hexdigest()==PIN,'platform guard changed')
    return payload.decode('ascii')
def lib():
    mod=types.ModuleType('trial_guard')
    exec(compile(source(),'platform-guard','exec'),mod.__dict__)
    return mod
G=lib()
SUDO=['/usr/bin/sudo']
RECOVERY='If still in performance mode, restore from your Terminal with sudo /usr/bin/tee /sys/class/platform-profile/platform-profile-0/profile <<< balanced'
def simulate():
    # Module copies receive only fake state. Exercise the actual guard's success and failure paths.
    for name in ('normal','eof','invalid','readback','pressure','timeout','signal','ac','start','other','io'):
        g=lib();events=[];current=[b'balanced'];t=[0];health_calls=[0]
        def mode():return current[0]
        def set_(value):
            events.append(value)
            if name=='io' and value==b'balanced'and events.count(value)<3:raise OSError('transient')
            current[0]=value
            if name=='readback'and value==b'performance':raise RuntimeError('readback')
        def test(limit):
            health_calls[0]+=1
            if limit==53 and name=='start':raise RuntimeError('warm')
            if limit==77:
                if name in ('pressure','ac'):raise RuntimeError('check')
                if name=='signal':raise InterruptedError()
                if name=='other':current[0]=b'low-power'
        def now():
            t[0]+=1
            return 999 if name=='timeout'and t[0]>1 else t[0]
        g.read_mode=mode;g.set_mode=set_;g.health=test;g.now=now
        g.print=lambda *a,**kw:None
        r,w=os.pipe()
        if name!='eof':os.write(w,b'X' if name=='invalid' else b'R')
        os.close(w)
        try:
            success=False
            try:
                g.wait(300,r)
                success=True
            except (RuntimeError,InterruptedError):pass
            need(success==(name in ('normal','io')) and mode()==(b'low-power' if name=='other' else b'balanced'),name)
            need((not events if name=='start'else events[0]==b'performance')and
                 all(v==b'balanced'for v in events[1:]),'unexpected writes')
        finally:os.close(r)
        print('simulated',name,'OK')
    # The fallback child only uses pipes and a mock state here. No privilege and no file writes.
    for trigger in ('closing','deadline'):
        g=lib();r,w=os.pipe();a,z=os.pipe()
        def fake():
            os.write(z,b'R')
            return True
        g.restore=fake
        pid=os.fork()
        if pid==0:
            try:
                os.close(w);os.close(a)
                g.backup(r,g.now()+3 if trigger=='closing'else g.now()-2)
            finally:os._exit(1)
        os.close(r);os.close(z)
        if trigger=='closing':os.close(w)
        try:
            need(select.select([a],[],[],4)[0]and os.read(a,1)==b'R','backup did not run')
            need(os.waitpid(pid,0)[1]==0,'test backup failed')
        finally:
            os.close(a)
            if trigger=='deadline':os.close(w)
        print('simulated watchdog',trigger,'OK')
def inspect():
    need(os.getuid()==os.geteuid()==1000 and not sys.flags.no_site and sys.flags.isolated and
         HERE==Path.home()/'Projects/eyelinux/parity/src','use the owner account and python3 -I -B')
    need(p.proof()==read(p.PROOF),'fixed-work tool changed')
    need(G.identity()==b'balanced','expected the Apple balanced platform profile')
    settings=b.settings()
    print('Matched J716c, kernel, thermal services and fixed-work test. Apple mode balanced.',flush=True)
    print('Nothing has changed. Use --trial only in your own Terminal on AC.',flush=True)
    return settings
def elevated():
    s=Path('/proc/self/status').read_text().splitlines()
    need(next(v.split()[-1] for v in s if v.startswith('NoNewPrivs:'))=='0'and
         sys.stdin.isatty()and sys.stderr.isatty(),'use a normal local Terminal with sudo')
    need(G.identity()==b'balanced','Apple mode changed')
    G.health(53)
    need(sp.check_output([*SUDO,'-n','--','/usr/bin/id','-u'],stdin=sp.DEVNULL,timeout=6)==b'0\n','noninteractive sudo unavailable')
@contextlib.contextmanager
def switch(active):
    if not active:
        need(G.read_mode()==b'balanced','profile')
        yield None
        return
    G.health(53)
    proc=sp.Popen([*SUDO,'-n','--','/usr/bin/python3','-I','-S','-B','-c',source()],
         cwd='/',stdin=sp.PIPE,stdout=sp.PIPE,bufsize=0)
    started=False
    try:
        need(select.select([proc.stdout],[],[],8)[0]and proc.stdout.readline(30)==b'ACTIVE\n','could not activate Apple High Power')
        need(G.read_mode()==b'performance'and proc.poll()is None,'driver refused the request')
        started=True
        yield proc
    finally:
        mask=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGHUP,signal.SIGTERM,signal.SIGINT})
        try:
            try:proc.stdin.write(b'R')
            except BrokenPipeError:pass
            proc.stdin.close()
            done=False
            try:
                status=proc.wait(timeout=9)
                done=bool(select.select([proc.stdout],[],[],.2)[0])and proc.stdout.readline(30)==b'BALANCED\n'
            except sp.TimeoutExpired:status=None
            proc.stdout.close()
            need(G.read_mode()==b'balanced','Mode restoration unconfirmed. '+RECOVERY)
            print('Apple platform mode confirmed balanced.',flush=True)
            if started:need(done and status==0,'guard stopped early, balanced confirmed')
        finally:signal.pthread_sigmask(signal.SIG_SETMASK,mask)
def run(trial):
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    def stop(*_):raise KeyboardInterrupt()
    for sig in (signal.SIGINT,signal.SIGHUP,signal.SIGTERM):signal.signal(sig,stop)
    with b.t.lease():
        before=inspect()
        if trial:
            print('High Power first. Only the temporary platform-mode guard requests sudo. Then an ordinary Balanced control.',flush=True)
        d=Path(tempfile.mkdtemp(dir=l.RUNS,prefix='apple-mode-'+('paired-'if trial else 'control-')))
        print(d,flush=True)
        b.write(d/'plan.json',dict(settings=before,worker=p.proof(),guard=PIN,code=sha(__file__),trial=trial))
        sensor=watch.Sensors()
        history=[];results=[]
        with (d/'data.jsonl').open('x',buffering=1)as log,(d/'work.jsonl').open('x',buffering=1)as jobs:
            def sample(phase,high=False,guard=None):
                t=sensor.take()
                t.update(phase=phase,platform=G.read_mode().decode(),state=b.c.status()['state'],soc=int(G.SOC.read_bytes()))
                b.line(log,**t)
                history.append(t)
                cyber.control(t,history[0])
                need(t['platform']==('performance' if high else 'balanced')and
                     (not high or guard.poll()is None),'platform changed')
                need(t['soc']>=99 and abs(t['charge_A'])<.15 and not t['thermal_fans']and
                     (t['state']in ('work','ready','headroom','warm start','observing','cooling') or
                      (phase=='quiet' and t['state']=='guard hold')),'another power or fan control')
                return t
            def cool(minimum,bound=50):
                print('Waiting for stopped fans and a cool, quiet start.',flush=True)
                start=time.monotonic()
                while True:
                    t=sample('quiet')
                    if t['t']-start>=minimum and all(not any(z['rpm']+z['targets']) and max(z['C'],z['temp'])<bound
                        and z['state']=='ready' and z['busy']<1.9 and b.settled(z) for z in history[-10:]):return
                    need(t['t']-start<390,'no quiet window')
                    time.sleep(.175)
            def workload(high):
                label='High Power'if high else 'Balanced'
                with switch(high)as guard:
                    begin=time.monotonic()
                    while True:
                        t=sample('lead',high,guard)
                        need(t['t']-begin<12,'no quiet start after the mode check')
                        if t['t']-begin>=4.5 and all(z['state']=='ready' and b.settled(z)
                            and z['busy']<1.9 and max(z['C'],z['temp'])<53 for z in history[-6:]):break
                        time.sleep(.175)
                    need(b.settled(t) and max(t['C'],t['temp'])<53,'check limits and temperature')
                    print(label,'starting',t['C'],'°C · unchanged CPU controller',flush=True)
                    a=time.monotonic()
                    proc=sp.Popen(p.arg(300),stdin=sp.DEVNULL,stdout=sp.PIPE,start_new_session=True,
                                  env=dict(PATH='/usr/bin',LANG='C'))
                    try:
                        while proc.poll()is None:
                            sample('work',high,guard)
                            need(time.monotonic()-a<355,'work deadline')
                            try:proc.wait(timeout=.17)
                            except sp.TimeoutExpired:pass
                        e=time.monotonic()
                        sample('done',high,guard)
                        need(proc.returncode==0,'worker')
                        x=json.loads(proc.stdout.read())
                        need(x['threads']==18 and x['kernel']=='fma'and abs(x['aggregate_median']*(e-a)/290304-1)<.002,'accounting')
                    finally:
                        if proc.poll()is None:proc.kill();proc.wait(timeout=5)
                    while sample('recovery',high,guard)['t']<max(a+315.3,e+6.4):time.sleep(.173)
                    z=p.moment(history,a,e)
                    if e+6<a+315:z['equal_J']=b.lab.window(history,a,a+315)['J']
                r=dict(label=label,a=a,e=e,stats=z,output=x)
                results.append(r);b.line(jobs,**r)
                print(label,'· %.2f s · %.0f J through recovery · peak %.2f °C'%(z['seconds'],z['through_J'],z['C_peak']),
                      '· first fan',z['rotation'],'· first 2,304 MHz step',z['sustained_fallback'],flush=True)
            try:
                cool(15)
                if trial:
                    elevated()
                    cool(6)
                    workload(True)
                    cool(48)
                workload(False)
                start=time.monotonic()
                while True:
                    t=sample('return')
                    if t['t']-start>=7 and b.settled(t) and t['state']=='ready':break
                    need(t['t']-start<25,'no quiet finish')
                    time.sleep(.17)
            finally:
                need(G.read_mode()==b'balanced','Unconfirmed restoration. '+RECOVERY)
                print('Final platform mode balanced. Original CPU controller retained.',flush=True)
        need(before==b.settings()and b.settled(history[-1])and p.proof()==read(p.PROOF),'final system check')
        b.write(d/'report.json',dict(results=results,proof={k:sha(d/k) for k in ('plan.json','data.jsonl','work.jsonl')}))
        print('Complete. No profile changes saved.',flush=True)
if __name__=='__main__':
    try:
        need(os.getuid()==os.geteuid()==1000,'run as the regular owner')
        if sys.argv[1:]==['--simulate']:simulate()
        elif sys.argv[1:]==['--check']:inspect()
        elif sys.argv[1:]==['--control']:run(False)
        elif sys.argv[1:]==['--trial']:run(True)
        else:raise SystemExit('--check | --simulate | --control | --trial')
    except BlockingIOError:raise SystemExit('Another Eyelinux job is running. Wait until it has finished.')
    except KeyboardInterrupt:raise SystemExit('Cancelled. Verify with eyelinux-status.')
    except (ValueError,RuntimeError,KeyError,OSError,sp.SubprocessError)as e:raise SystemExit(str(e))
