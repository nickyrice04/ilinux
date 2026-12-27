"""Before and after for the faster encoder driver, in one session: its switch off and on, order alternated. Started by ../live-floor.sh.
   STUB=slow or STUB=fast rehearses with the original driver and a pretend switch ("fast" keeps a CPU busy when the switch is on)."""
import fcntl,json,os,signal,statistics as st,subprocess as sp,sys,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab,compare as c
R=lab.ROOT;STUB=os.environ.get('STUB','');KNOB=R/'work/stub-knob' if STUB else Path('/sys/module/apple_ave/parameters/soc_floor')
VOTE='/sys/kernel/debug/apple-pmc/286806000.power-management/status'
def vote():
    for l in sp.run(['sudo','-n','cat',VOTE],capture_output=True,text=True,timeout=10).stdout.splitlines():
        if l.startswith('agent3'):return int(l.split()[2],16)
def put(v):
    if STUB:KNOB.write_text(v+'\n')
    else:sp.run(['sudo','-n','tee',str(KNOB)],input=v,text=True,stdout=sp.DEVNULL,check=True)
def main():
    if STUB:KNOB.write_text('Y\n')
    if not KNOB.exists():sys.exit('STOP: the faster driver is not running (restart after driver/apply.sh, then driver/check.sh)')
    prior=KNOB.read_text().strip();d=lab.dev();res=[];bad=[]
    signal.signal(signal.SIGTERM,lambda *_:sys.exit('stopped'))
    with open(lab.LOCK) as lk:
        signal.signal(signal.SIGALRM,lambda *_:sys.exit('time limit'));signal.alarm(1500);fcntl.flock(lk,fcntl.LOCK_EX);signal.alarm(225)
        base=len(lab.klog());threading.Thread(target=c.sample,daemon=True).start();child=None
        def run(cmd):
            nonlocal child
            child=sp.Popen(cmd,stdout=sp.PIPE,stderr=sp.PIPE,text=True);mid=[]
            time.sleep(.5);mid=vote();o,e=child.communicate(timeout=60)
            if child.returncode:bad.append(e.strip()[-300:] or f'exit {child.returncode}')
            return o,mid
        try:
            jobs=[('1080p h264',['-s','1920x1080','-i','work/t2-1920x1080.nv12','-n','500']),('4K hevc',['-s','3840x2160','-i','work/t2-3840x2160.nv12','-n','150','-c','-r','20000000'])]
            plan=[(n,a,k) for n,a in jobs for k in 'NYYNNY']+[('whole export, 1440 frames',None,k) for k in 'NYYN']
            plan=[x for x in plan if os.environ.get('ONLY','') in x[0]]   # ONLY=export repeats one part
            for name,a,k in plan:
                put(k);time.sleep(3.2)            # the encoder switches off 2 s after the last stream; the switch counts at the next start
                spin=sp.Popen([str(R/'tools/spin'),'12']) if STUB=='fast' and k=='Y' else None
                try:
                    q=dict(job=name,switch=k,vote_before=vote());t=time.monotonic()
                    if a:o,q['vote_during']=run([str(R/'tools/avebench'),'-d',d,*a]);q['fps']=json.loads(o)['fps'] if not bad else None
                    else:
                        o,q['vote_during']=run([*c.FF,*c.REF,'-frames:v','1440',*c.c4,'-g','30','-b:v','10M',str(R/'work/live.mp4')]);e=time.monotonic();time.sleep(4.1)
                        q.update(s=round(e-t,2),fps=round(1440/(e-t),1),J_plus4=round(c.joules(t,e+4),1))
                finally:
                    if spin:spin.kill();spin.wait()
                res.append(q);print(q,flush=True);new=[l for l in lab.klog()[base:] if 'Speaker protection granted' not in l and 'centauri' not in l]   # sound and Wi-Fi, nothing to do with video
                if new:bad.append('new kernel message: '+' | '.join(new[:5]))
                if q['vote_before']:bad.append(f"the vote was not given back: {q['vote_before']:#x}")
                if not STUB and q['vote_during']!=(0x20 if k=='Y' else 0):bad.append(f"vote while encoding is {q['vote_during']}, switch {k}")
                if bad:break
        except (sp.SubprocessError,OSError,ValueError) as e:bad.append(repr(e)[:300])
        finally:
            signal.alarm(0)
            if child and child.poll() is None:child.kill()
            put(prior)
        time.sleep(3.2);end=vote();back=KNOB.read_text().strip()==prior
        if end:bad.append(f'vote left behind: {end:#x}')
    s={}
    for n in dict.fromkeys(x['job'] for x in res):
        f={k:[x['fps'] for x in res if x['job']==n and x['switch']==k and x.get('fps')] for k in 'NY'}
        if f['N'] and f['Y']:s[n]=dict(before=st.median(f['N']),after=st.median(f['Y']),gain=round(st.median(f['Y'])/st.median(f['N']),2),runs=[len(f['N']),len(f['Y'])])
    verdict='STOPPED: '+'; '.join(bad) if bad else 'GAIN' if s and all(v['gain']>1.5 for v in s.values()) else 'NO CLEAR GAIN'
    out=R/'results'/('live-floor'+(f'-stub-{STUB}' if STUB else '')+('-'+os.environ['ONLY'] if os.environ.get('ONLY') else '')+'.json')
    out.write_text(json.dumps(dict(when=time.strftime('%F %T'),kernel=os.uname().release,verdict=verdict,switch_restored=back,summary=s,runs=res),indent=1))
    print(json.dumps(s,indent=1));print(verdict,'| switch put back:',back,'|',out);(R/'work/live.mp4').unlink(missing_ok=True);sys.exit(bool(bad))
main()
