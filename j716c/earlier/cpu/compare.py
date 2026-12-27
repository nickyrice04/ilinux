"""Compare four bounded CPU ceilings on AC, always returning to the original one."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import *
import select,contextlib,argparse
import ceiling
PINS='80d6892774f31c939187b21004e1af4b55083dcf7cb7a7bd7fad9d44a2c59b60'
def payload():
    p=D/'ceiling.py'
    data=p.read_bytes()
    need(hashlib.sha256(data).hexdigest()==PINS,'guard changed')
    return data.decode('ascii')
def privilege():
    need(sys.stdin.isatty() and 'NoNewPrivs:\t0' in Path('/proc/self/status').read_text(),
         'Use your local Terminal, not a restricted or root shell.')
    sp.run(['/usr/bin/sudo','-v'],check=True)
def authorize(mode):
    need(mode in ceiling.PLAN,'unavailable mode')
    return sp.Popen(['/usr/bin/sudo','-n','/usr/bin/python3','-I','-S','-B','-c',payload(),mode],
                    stdin=sp.PIPE,stdout=sp.PIPE,bufsize=0,cwd='/')
def wait_word(proc,expected):
    need(select.select([proc.stdout],[],[],6)[0] and proc.stdout.readline().strip()==expected,
         'unexpected guard response')
def check_step(x,mode,stable):
    end=ceiling.PLAN[mode]
    need(all(a<=b<=c for a,b,c in zip(BASE,x['maximum'],end)),'unexpected ceiling')
    need(x['request'] in (2100000,int(mode)*1000),'another controller')
    if stable:need(x['request']==int(mode)*1000 and tuple(x['maximum'])==end,'changed during test')
def ready(x,mode):
    return x['request']==int(mode)*1000 and tuple(x['maximum'])==ceiling.PLAN[mode]
class Pulse:
    def __init__(self,mode,process):
        self.mode=mode
        self.p=process
        self.status='ramp'
        self.finished=False
        self.buf=b''
        self.fast_at=None
        self.restored_at=None
    def tick(self):
        if self.finished:return
        proc=self.p
        if select.select([proc.stdout],[],[],0)[0]:
            buf=os.read(proc.stdout.fileno(),128)
            if buf:
                self.buf+=buf
                while b'\n' in self.buf:
                    line,self.buf=self.buf.split(b'\n',1)
                    if line==b'fast' and self.status in ('ramp','stopping'):
                        self.fast_at=clock()
                        if self.status=='ramp':self.status='live'
                    elif line==b'stock idle' and self.status=='stopping':
                        self.finished=True
                        self.restored_at=clock()
                    else:raise RuntimeError('guard stopped or unexpected ceiling state')
            else:need(self.finished,'guard closed before restoration')
        if self.status!='stopping':
            need(proc.poll() is None,'guard stopped')
            proc.stdin.write(b'.')
    def check(self,x):
        check_step(x,self.mode,self.status=='live')
    def stop(self):
        if self.status!='stopping' and not self.finished:
            self.status='stopping'
            self.p.stdin.write(b'S')
@contextlib.contextmanager
def temporary(s,mode,prewarm=True):
    need(thermal.original(),'original state required')
    p=authorize(mode)
    pulse=Pulse(mode,p)
    try:
        wait_word(p,b'ready')
        s.tick,s.check=pulse.tick,pulse.check
        start=clock()
        p.stdin.write(b'B')
        if prewarm:s.rest(0,lambda x:pulse.status=='live' and ready(x,mode),timeout=11)
        yield pulse,clock()-start
        pulse.stop()
        s.rest(0,lambda x:pulse.finished,timeout=9)
    finally:
        s.tick=s.check=None
        prior={z:signal.signal(z,signal.SIG_IGN) for z in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT)}
        try:
            try:
                if not pulse.finished and p.poll() is None:
                    try:p.stdin.write(b'Q')
                    except BrokenPipeError:pass
                p.stdin.close()
                p.wait(timeout=24)
                p.stdout.close()
            finally:
                need(thermal.original(),'RESTORE UNCONFIRMED. Run sudo ilinux-cpu safe')
            need(p.returncode==0,'guard stopped early, original ceilings confirmed')
        finally:
            for sig,handler in prior.items():signal.signal(sig,handler)
def cases():
    # The matched cpubench score is always measured on the original executable.
    # The second job is fixed work and verified by the original arithmetic.
    return [('2100',0),('2100',3),('2652',3),('3000',3),('3500',3),
            ('2100',0),('3500',3),('3000',3),('2652',3),('2100',3),('2100',0)]
def lease(trial):
    # Allow an in-progress stock measurement to finish before authentication.
    if not trial:return acquire()
    end=clock()+125
    waiting=False
    while True:
        try:return acquire()
        except RuntimeError as exc:
            if 'is active' not in str(exc) or clock()>=end:raise
            if not waiting:
                print('Waiting for an active measurement to finish before starting.',flush=True)
                waiting=True
            time.sleep(.25)
def trial(s,mode,k):
    s.rest(3,lambda x:x['C']<63,timeout=120)
    req=clock()
    isboost=mode!='2100'
    ctx=temporary(s,mode) if isboost else contextlib.nullcontext((None,0))
    with ctx as (pulse,ramp):
        s.rest(.5)
        # Keep the original calibration and timing distinct from the fixed-energy interval.
        rate=s.run(cpubench(),timeout=4)
        s.rest(4.5,lambda x:x['C']<68,timeout=8)
        pre=window(s.rows,s.rows[-1]['t']-2.5,s.rows[-1]['t'])
        r=s.run(work(k,k),timeout=7)
        if pulse:pulse.stop()
        s.rest(6.08)
    need(thermal.original(),'rollback failed. Run sudo ilinux-cpu safe')
    whole=window(s.rows,r['begin'],r['end']+6)
    busy=window(s.rows,r['begin'],r['end'])
    need(whole['updates']>=6 and whole['n']>=64,'power telemetry')
    # Original NEON output from the independent fixed-work control, including FP32 reduction.
    need(r['output']['checksum']==1304611660800,'invalid output')
    clocks=[v for v in s.rows if r['begin']<=v['t']<=r['end']]
    expected=ceiling.PLAN[mode] if mode!='2100' else BASE
    need(clocks and all(tuple(v['maximum'])==expected for v in clocks),'job ceilings')
    return dict(mode=mode,kernel=k,control=rate,job=r,ramp=ramp,system=whole,active=busy,idle=pre,
                request_at=req,restored=thermal.original())
def main():
    args=argparse.ArgumentParser(description=__doc__)
    which=args.add_mutually_exclusive_group(required=True)
    which.add_argument('--check',action='store_true')
    which.add_argument('--control',action='store_true')
    which.add_argument('--trial',action='store_true')
    flags=args.parse_args()
    with lease(flags.trial):
        sanity();payload()
        if flags.check:
            print('Ready. AC and stock limits, exact CPU controls, sensors and kernel answers checked.');return
        if flags.trial:
            print('Temporary AC trial. Keep brightness steady, avoid other heavy work. Ctrl+C cancels.',flush=True)
            privilege()
            sanity()
        opts=cases() if flags.trial else [('2100',0),('2100',3)]
        outcomes=set()
        with Session('sweep' if flags.trial else 'pilot')as s:
            for i,(mode,k) in enumerate(opts):
                print('Test',i+1,'of',len(opts),'limit',mode,'MHz',flush=True)
                data=trial(s,mode,k)
                outcomes.add(data['job']['output']['checksum'])
                need(len(outcomes)==1,'different arithmetic results')
                s.record(**data)
                print('Original %.1f, fixed work %.1f GFLOP/s, %.2f J, peak %.1f C, stock verified.'
                 %(data['control']['output']['aggregate_median'],data['job']['output']['rate'],
                   data['system']['J'],data['system']['peak']),flush=True)
            s.rest(0,lambda x:x['C']<64)
            s.done()
        print('Complete. All work agreed. Stock ceilings restored.',flush=True)
if __name__=='__main__':
    signals()
    try:main()
    except KeyboardInterrupt:sys.exit('Cancelled. '+('Stock verified.' if thermal.original() else 'Run sudo ilinux-cpu safe'))
    except (OSError,sp.SubprocessError,RuntimeError)as exc:sys.exit('Stopped. '+str(exc))
