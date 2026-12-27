# Client runs as the invoking user. The guard is embedded at packaging time.
import argparse,fcntl,json,os,select,signal,statistics,subprocess,sys,tempfile,time
from pathlib import Path
from contextlib import contextmanager
from types import SimpleNamespace
guard_env={'__name__':'checks'}
exec(GUARD,guard_env)
g=SimpleNamespace(**guard_env)
check=g.require
clock=time.monotonic
HERTZ=os.sysconf('SC_CLK_TCK')
PANEL=Path('/sys/class/backlight/apple-panel-bl/brightness')
POWER=Path('/sys/class/hwmon/hwmon10/power1_input')
LOCK=Path('/run/user')/str(os.getuid())/'eyelinux-v10.lock'
def stamp():
    counts=list(map(int,Path('/proc/stat').read_text().splitlines()[0].split()[1:]))
    return clock(),sum(counts[i] for i in (0,1,2,5,6))
class Trigger:
    def __init__(self):
        self.hi=self.lo=0
    def update(self,load,mode):
        self.hi=self.hi+1 if load>=2.5 and mode=='stock' else 0
        self.lo=self.lo+1 if load<1.25 and mode in ('ramp','fast') else 0
        if self.hi>=2:
            self.hi=0
            return b'B'
        if self.lo>=4:
            self.lo=0
            return b'S'
        return b'.'
class Client:
    def __init__(self,proc,log):
        self.p,self.log=proc,log
        self.state='stock'
        self.last=stamp()
        self.trigger=Trigger()
        self.cool=0
        self.events=[]
        self.buffer=b''
    def event(self,label):
        self.events.append((clock(),label))
        self.log(event=label,limits=g.limits(),hotspot=g.read()['die_c'])
    def tick(self,enabled):
        check(self.p.poll() is None,'guard exited, check limits')
        if select.select([self.p.stdout],[],[],0)[0]:
            b=os.read(self.p.stdout.fileno(),2048)
            check(b,'guard closed')
            self.buffer+=b
        while b'\n' in self.buffer:
            line,self.buffer=self.buffer.split(b'\n',1)
            label=line.decode().strip()
            if label=='fast':self.state='fast'
            elif label.startswith('stock ') or label=='skip':
                check(g.original(),'return to stock unconfirmed')
                self.state='stock'
                self.cool=clock()+(21 if label!='skip' else 3)
            else:raise RuntimeError('unexpected guard response')
            self.event(label)
        now,count=stamp()
        dt=now-self.last[0]
        if dt<.49:return
        check(dt<2,'sampling delay')
        util=(count-self.last[1])/HERTZ/dt
        self.last=now,count
        t=g.sample()
        active=enabled and now>=self.cool
        cmd=self.trigger.update(util if active else 0,self.state)
        if cmd==b'B':
            if t['die_c']<65:
                self.state='ramp';self.event('request')
            else:cmd=b'.'
        if cmd==b'S':self.state='restoring'
        self.p.stdin.write(cmd)
@contextmanager
def managed(seconds,log):
    check(sys.stdin.isatty() and 'NoNewPrivs:\t0' in Path('/proc/self/status').read_text(),
          'Use a normal local terminal, as your non-root account.')
    subprocess.run(['/usr/bin/sudo','-v'],check=True)
    g.baseline()
    p=subprocess.Popen(['/usr/bin/sudo','-n','/usr/bin/python3','-I','-S','-B','-c',GUARD,str(seconds)],
                       stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=0,cwd='/')
    try:
        check(select.select([p.stdout],[],[],8)[0] and p.stdout.readline().strip()==b'ready','guard not ready')
        yield Client(p,log)
    finally:
        for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,signal.SIG_IGN)
        try:
            try:p.stdin.write(b'Q')
            except BrokenPipeError:pass
            p.stdin.close()
            p.wait(timeout=21)
        finally:
            ok=g.original()
            log(restored=ok,limits=g.limits(),request=g.requested())
            check(ok,'STOP. Run sudo ilinux-cpu safe and check ilinux-cpu status')
        check(p.returncode==0,'guard stopped early, stock verified')
def session(seconds,log):
    with managed(seconds+2,log) as c:
        stop=clock()+seconds
        print('Automatic AC session active. Ctrl+C restores stock.',flush=True)
        while clock()<stop:
            c.tick(stop-clock()>6)
            time.sleep(.5)
def trial(log):
    check(POWER.with_name('power1_label').read_text().strip()=='Total System Power','power meter')
    panel=PANEL.read_text()
    def measure():
        t=g.sample()
        check(PANEL.read_text()==panel,'panel changed')
        w=int(POWER.read_text())/1e6
        check(0<w<200,'power out of range')
        return clock(),w,t['die_c'],g.limits()
    hashes=set()
    with managed(285,log) as c:
        deadline=clock()+265
        log(panel=int(panel),protocol='stock auto auto stock')
        for idx,enabled in enumerate((False,True,True,False)):
            start=clock()
            while (clock()<start+3 or c.state!='stock' or g.sample()['die_c']>=58 or
                   (enabled and clock()<c.cool+.2)):
                check(clock()<deadline-38,'cooldown timeout')
                c.tick(False);time.sleep(.1)
            check(g.original(),'job started outside stock profile')
            c.trigger=Trigger()
            c.events.clear()
            c.last=stamp()
            name='auto' if enabled else 'stock'
            print('Encoding',idx+1,'of 4,',name,flush=True)
            rows=[measure()]
            p=subprocess.Popen(('/usr/bin/ffmpeg -nostdin -v error -f lavfi -i testsrc2=size=1920x1080:rate=30 '
                '-frames:v 2400 -c:v libx264 -threads 16 -preset medium -crf 20 -f hash -hash sha256 -').split(),
                stdout=subprocess.PIPE,stdin=subprocess.DEVNULL)
            try:
                while p.poll() is None:
                    time.sleep(.1);c.tick(enabled);rows.append(measure())
                    check(rows[-1][0]-rows[0][0]<29,'encoding timed out')
                check(p.returncode==0,'FFmpeg failed')
                digest=p.stdout.read().decode().strip()
                check(len(digest)==71 and digest.startswith('SHA256='),'missing digest')
                hashes.add(digest)
            finally:
                if p.poll() is None:p.kill();p.wait()
            end=rows[-1][0]
            while rows[-1][0]<end+7:
                time.sleep(.1);c.tick(enabled);rows.append(measure())
            check(len(hashes)==1,'output mismatch')
            check(c.state=='stock' and g.original(),'idle restore missing')
            events=[event for _,event in c.events]
            check(events==(['request','fast','stock idle'] if enabled else []),'unexpected events '+str(events))
            if not enabled:check(all(r[3]==g.BASE for r in rows),'stock ceilings changed')
            check(max(y[0]-x[0] for x,y in zip(rows,rows[1:]))<.55,'power data gap')
            joules=sum((y[0]-x[0])*(x[1]+y[1])/2 for x,y in zip(rows,rows[1:]))
            log(mode=name,job_s=round(end-rows[0][0],3),system_j=round(joules,2),
                peak_c=max(x[2] for x in rows),start_c=rows[0][2],digest=digest,
                steps_s={event:round(t-rows[0][0],2) for t,event in c.events})
    log(complete=True)
def main():
    parser=argparse.ArgumentParser(description='Temporary load-triggered boost at stock idle limits, AC only.')
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--check',action='store_true',help='read-only readiness test')
    group.add_argument('--trial',action='store_true',help='compare four generated video encodes')
    group.add_argument('--session',type=int,metavar='SECONDS',help='15 to 1798 seconds. No login or boot changes.')
    args=parser.parse_args()
    os.umask(0o077)
    check(os.getuid()!=0,'run as regular user')
    if args.session is not None:check(15<=args.session<=1798,'choose 15 to 1798 seconds')
    with os.fdopen(os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600),'r+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if Path('/var/lib/eyelinux-cpu/inhibit').exists():
            sys.path.insert(0,str(Path.home()/'Projects/eyelinux/reuse'))
            from session_lock import inhibit
            lock.cpu_pause=inhibit()
        g.baseline()
        if args.check:
            print('AC, stock limits, thermal service and guard inputs verified. No changes.');return
        folder=Path.home()/'Projects/eyelinux/auto'
        outfile=None
        if args.trial:
            outfile=Path(tempfile.mkdtemp(dir=folder,prefix='trial.'))/'summary.jsonl'
            print('Summary',outfile,flush=True)
        def log(**fields):
            row=json.dumps(fields)
            print(row,flush=True)
            if outfile:
                with outfile.open('a') as f:print(row,file=f)
        for sig in (signal.SIGHUP,signal.SIGTERM):signal.signal(sig,signal.default_int_handler)
        if args.trial:trial(log)
        else:session(args.session,log)
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:sys.exit(130)
    except Exception as e:sys.exit('Stopped: '+str(e))
