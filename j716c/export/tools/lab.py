"""Runs a list of encoder timings under the lab lock and stops at the first new kernel message.
   lab.py OUT.json NAME=ARGS... ; ARGS are avebench options. "ARGS ++ COMMAND" runs COMMAND beside it. Two known lines are ignored: UFW firewall lines, and the
   power controller's "refused auxiliary buffer request", which comes every 15 minutes with or without this."""
import json,os,re,signal,subprocess as sp,sys,threading,time,fcntl
from pathlib import Path
H=Path(__file__).resolve().parent;ROOT=H.parent;LOCK=ROOT.parent/'lab.lock'
def klog():
    t=sp.run(['sudo','-n','dmesg'],capture_output=True,text=True,timeout=10).stdout.splitlines()
    return [x for x in t if '[UFW ' not in x and not ('apple_pmp' in x and 'refused auxiliary buffer request' in x)]
SAMPLER='''
import sys,time
f="/sys/kernel/debug/apple-pmc/286806000.power-management/status"
end=time.time()+float(sys.argv[1])
while time.time()<end:
    v=[l.split()[4] for l in open(f) if l.startswith("agent")]
    print(time.monotonic(),*v,flush=True);time.sleep(.04)
'''
def dev():
    for p in Path('/sys/class/video4linux').iterdir():
        if (p/'name').read_text().strip()=='apple-ave':return '/dev/'+p.name
    raise SystemExit('no encoder')
def irq():
    for l in open('/proc/interrupts'):
        if 'video-encoder' in l:return sum(int(x) for x in l.split()[1:] if x.isdigit())
def rails(rows,a,b):
    out={}
    for r in rows:
        t,*v=r.split()
        if a<=float(t)<=b:
            m=0;s=0
            for x in v:
                x=int(x,16);m=max(m,x&15);s=max(s,(x>>4)&15)
            k=f'dcs{m} soc{s}';out[k]=out.get(k,0)+1
    return out
def main():
    out=Path(sys.argv[1]);runs=[a.split('=',1) for a in sys.argv[2:]];res=[];d=dev()
    with open(LOCK) as lk:
        signal.signal(signal.SIGALRM,lambda *_:sys.exit('lock busy'));signal.alarm(1500);fcntl.flock(lk,fcntl.LOCK_EX);signal.alarm(0)
        base=klog();t0=time.time();sam=sp.Popen(['sudo','-n','python3','-I','-c',SAMPLER,'200'],stdout=sp.PIPE,text=True)
        rows=[];threading.Thread(target=lambda:[rows.append(x) for x in sam.stdout],daemon=True).start()
        try:
            for name,args in runs:
                if time.time()-t0>170:print('time is up');break
                args,_,side=args.partition(' ++ ');sd=None
                if side:sd=sp.Popen(side.split(),stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL);time.sleep(1.2)
                time.sleep(.6);i=irq();a=time.monotonic()
                ps=[sp.Popen([str(H/'avebench'),'-d',d,*x.split()],stdout=sp.PIPE,stderr=sp.PIPE,text=True) for x in args.split(' && ')]
                rr=[]
                for p in ps:
                    o,e=p.communicate(timeout=60);rr.append(json.loads(o) if p.returncode==0 else dict(error=e.strip()[-300:],code=p.returncode))
                b=time.monotonic();r=rr[0]
                if sd:
                    if sd.poll() is not None:r=dict(error=f'side command ended early ({sd.returncode})')
                    sd.terminate();sd.wait(10)
                if len(rr)>1:
                    bad=[x for x in rr if 'error' in x];r=dict(both=rr,wall_s=b-a,fps=sum(x['frames'] for x in rr)/max(x['whole_s'] for x in rr)) if not bad else bad[0]
                time.sleep(.1);r=dict(name=name,args=args,side=side,**r,irqs=irq()-i,rails=rails(rows,a+.1,b-.05),load=os.getloadavg()[0]);res.append(r)
                print(name,{k:r.get(k) for k in('fps','ms_per_frame','p50_ms','p99_ms','mean_latency_ms','first_frame_ms','mbps','irqs','rails','error') if r.get(k) is not None},flush=True)
                new=klog()[len(base):]
                if new or 'error' in r:
                    r['kernel']=new;print('STOP: ',*new,sep='\n');break
        finally:
            sp.run(['sudo','-n','kill',str(sam.pid)],capture_output=True)
        out.write_text(json.dumps(dict(when=time.strftime('%F %T'),kernel=os.uname().release,runs=res),indent=1))
if __name__=='__main__':main()
