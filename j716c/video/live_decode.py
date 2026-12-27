"""Hardware against software video decoding on this Mac. Run through live-decode.sh. --rehearse uses a stand-in for the driver and
software for both sides, so it needs no root and touches no device."""
import fcntl,hashlib,json,os,re,resource,select,signal,statistics as st,subprocess as sp,sys,time
from pathlib import Path
H=Path(__file__).resolve().parent; A=sys.argv[1:]; REH='--rehearse' in A; INJ=next((a.split('=')[1] for a in A if a.startswith('--inject=')),''); FAST='--fast' in A
sys.path.insert(0,str(H)); import browser_probe as bp
PINS=json.loads((H/'pins.json').read_text()); C=H/'clips'; F=H/'upstream/fate'; G=H.parent.parent/'system/followup/avdframes/fixtures'
HW=next(p for p in Path('/sys/class/hwmon').glob('hwmon*') if (p/'name').read_text().strip()=='macsmc_hwmon')
SYS=next(p for p in HW.glob('power*_label') if p.read_text().strip()=='Total System Power'); SYS=SYS.with_name(SYS.name.replace('_label','_input'))
AC=Path('/sys/class/power_supply/macsmc-ac/online'); PANEL=Path('/sys/class/backlight/apple-panel-bl/brightness'); DEV=Path('/sys/bus/platform/devices/2309080000.avd')
RES=H/'results'/time.strftime('live-decode-%Y%m%d-%H%M%S'+('-rehearsal' if REH else '')+'.json'); R=dict(rehearsal=REH,kernel=os.uname().release,at=time.time(),steps=[]); T0=time.monotonic(); BUDGET=222
def save(): RES.write_text(json.dumps(R,indent=1)+'\n')
def note(**k): R['steps'].append(dict(t=round(time.monotonic()-T0,1),**k)); save(); print(json.dumps({x:y for x,y in k.items() if x!='raw'})[:400],flush=True)
class Stop(Exception): pass
def need(ok,why):
    if not ok: raise Stop(why)
def therm(): return json.loads(Path('/run/ilinux-cpu/thermal.json').read_text())
def cpu():
    v=[int(x) for x in Path('/proc/stat').read_text().split('\n',1)[0].split()[1:9]]; return (sum(v)-v[3]-v[4])/os.sysconf('SC_CLK_TCK')
def irqs():
    n=0
    for l in Path('/proc/interrupts').read_text().splitlines():
        if '2309080000.avd' in l: n+=sum(int(x) for x in l.split()[1:os.cpu_count()+1] if x.isdigit())
    return n
class Driver:
    """The root helper. Every wait in this file goes through .check(), so a kernel message or a lost helper stops the test."""
    def __init__(s):
        code=(H/'live_bind.py').read_bytes(); need(hashlib.sha256(code).hexdigest()==PINS['live_bind.py'],'live_bind.py changed since it was reviewed')
        blob=(H/'fw/avd-fw-v5-t2.bin').read_bytes(); need(hashlib.sha256(blob).hexdigest()==PINS['fw/avd-fw-v5-t2.bin'],'firmware file changed')
        cmd=[sys.executable,'-IB',str(H/'stub_bind.py'),INJ] if REH else ['/usr/bin/sudo','-n','/usr/bin/python3','-I','-S','-B','-c',code.decode()]
        s.buf=b''; s.why=None; s.done=None; s.p=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,start_new_session=True); s.p.stdin.write(blob); s.p.stdin.flush()
        s.bound=False; end=time.monotonic()+20
        while not s.bound:
            need(time.monotonic()<end,'the driver did not bind within 20 s'); s.read(.1); need(not s.why,s.why)
    def read(s,t=0):
        if select.select([s.p.stdout],[],[],t)[0]:
            d=os.read(s.p.stdout.fileno(),65536)
            if not d: s.why=s.why or 'the root helper ended'; return
            s.buf+=d
            while b'\n' in s.buf:
                l,s.buf=s.buf.split(b'\n',1); x=json.loads(l)
                if x.get('bound'): s.bound=True
                if 'alarm' in x or 'error' in x: s.why=x.get('alarm') or x.get('error')
                if 'released' in x: s.done=x
                note(driver=x)
    def check(s): s.read(); need(not s.why,'stopped: '+str(s.why))
    def close(s):
        try: s.p.stdin.close()
        except OSError: pass
        end=time.monotonic()+14
        while s.p.poll() is None and time.monotonic()<end: s.read(.1)
        for _ in range(20):
            s.read(.02)
            if s.done: break
        return bool(s.done and s.done['released'] and s.done['path_ok'])
D=None
def guard():
    if D: D.check()
    x=therm(); need(time.time()-x['t']<5 and x['die_c']<96,'temperature'); need(AC.read_text().strip()=='1','the charger was removed'); need(PANEL.read_text()==panel,'brightness changed'); need(time.monotonic()-T0<BUDGET,'time budget used')
    return x['die_c']
def media():
    m=[d for d in Path('/sys/bus/media/devices').glob('media[0-9]*') if d.resolve().is_relative_to(DEV.resolve())]; need(len(m)==1,'expected one decoder media node'); return '/dev/'+m[0].name
def ffmpeg(f,hw,codec,args,out):
    """hw None: this build's normal software decoder."""
    env=dict(PATH='/usr/bin:/bin',LANG='C',HOME=str(Path.home())); acc=[]
    if hw and not REH:
        env.update(LIBVA_DRIVERS_PATH=str(H/'va'),LIBVA_DRIVER_NAME='v4l2_request',LIBVA_V4L2_REQUEST_MEDIA_PATH=media(),V4L2R_NO_ENCODE='1',V4L2R_NO_CONVERT='1'); acc=['-hwaccel','vaapi','-hwaccel_device','/dev/dri/renderD128','-hwaccel_output_format','vaapi']
    if hw and codec=='av1': acc+=['-c:v','av1'] if not REH else []
    pre,post=args; return ['/usr/bin/ffmpeg','-nostdin','-nostats','-v','error','-xerror',*acc,*pre,'-i',str(f),'-an','-fps_mode','passthrough',*post,*out],env
def watch(cmd,env,limit,power=False):
    ru=resource.getrusage(resource.RUSAGE_CHILDREN); c0=cpu(); i0=irqs(); t0=time.monotonic(); rows=[]
    with open(H/'work/ff.out','w+b') as o,open(H/'work/ff.err','w+b') as e:
        p=sp.Popen(cmd,env=env,stdin=sp.DEVNULL,stdout=o,stderr=e,preexec_fn=lambda:resource.setrlimit(resource.RLIMIT_FSIZE,(1<<26,1<<26)))
        try:
            while p.poll() is None:
                if power: rows.append((round(time.monotonic()-t0,3),int(SYS.read_text())/1e6))
                guard(); time.sleep(.1 if power else .02)
                if time.monotonic()-t0>limit: p.kill(); p.wait(5); return dict(ok=False,why='timed out')
        finally:
            if p.poll() is None: p.kill(); p.wait(5)
        wall=time.monotonic()-t0
        while power and time.monotonic()-t0<wall+1: rows.append((round(time.monotonic()-t0,3),int(SYS.read_text())/1e6)); guard(); time.sleep(.1)   # the sensor runs about a second late
        q=resource.getrusage(resource.RUSAGE_CHILDREN); own=q.ru_utime+q.ru_stime-ru.ru_utime-ru.ru_stime
        o.seek(0); e.seek(0); return dict(ok=p.returncode==0,out=o.read().decode(errors='replace'),why=e.read(1500).decode(errors='replace').strip()[-400:],wall=round(wall,2),cpu_s=round(own,2),other_cpu_s=round(cpu()-c0-own,2),irqs=irqs()-i0,rows=rows)
def idle(name,secs):
    rows=[]; e=time.monotonic()+secs; c=cpu()
    while time.monotonic()<e: rows.append(int(SYS.read_text())/1e6); guard(); time.sleep(.1)
    note(idle=name,W_median=round(st.median(rows),2),W_mean=round(st.mean(rows),2),other_cpu=round((cpu()-c)/secs,2))
def exact(name,f,codec,deep,frames):
    fmt='yuv420p10le' if deep else 'yuv420p'; down='' if REH else 'hwdownload,format='+('p010le,' if deep else 'nv12,')
    cmd,env=ffmpeg(f,True,codec,([],['-frames:v',str(frames),'-vf',down+'format='+fmt,'-f','framemd5']),['-']); x=watch(cmd,env,15); got=[l.split()[-1] for l in x.pop('out','').splitlines() if l and l[0]!='#']; want=PINS['refs'][name]
    same=sum(a==b for a,b in zip(got,want)); note(exact=name,frames=len(got),want=len(want),same=same,verdict='exact' if same==len(want)==len(got) else 'WRONG' if got else 'refused',**{k:x[k] for k in('why','wall','irqs') if x.get(k)}); return same==len(want)==len(got)
def speed(name,f,codec):
    cmd,env=ffmpeg(f,True,codec,(['-stream_loop','1'],['-frames:v','360','-f','null']),['-']); x=watch(cmd,env,20); note(speed=name,ok=x['ok'],fps=round(360/x['wall'],1),cpu_s=x.get('cpu_s'),irqs=x.get('irqs'),why=x['why'])
SIDE=dict(s='software',c='software, capped',h='hardware')
def capped(cmd,env,percent=50):
    """The same command in its own process group, without the full-clock hint and limited to a share of the fastest core's speed."""
    env.update({k:os.environ[k] for k in('XDG_RUNTIME_DIR','DBUS_SESSION_BUS_ADDRESS') if k in os.environ})
    return ['systemd-run','--user','--scope','-q','--slice=app.slice','-p','CPUWeight=100','-p','MemoryMax=2G','-p','MemorySwapMax=0','bash','-c',
        f'g=/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup); echo 0 >$g/cpu.uclamp.min && echo {percent} >$g/cpu.uclamp.max && exec "$@"','b',*cmd],env
def paced(name,f,codec,o,secs):
    hw=o=='h'; n=int(secs*60); cmd,env=ffmpeg(f,hw,codec,(['-readrate','1','-stream_loop','-1'],['-frames:v',str(n),'-progress','pipe:1','-f','null']),['-']); 
    if o=='c': cmd,env=capped(cmd,env)
    x=watch(cmd,env,secs+6,True)
    info=dict(l.split('=',1) for l in x.pop('out','').splitlines() if '=' in l); w=[b for a,b in x['rows'] if a>=2.5]
    note(paced=name,side=SIDE[o],ok=x['ok'] and info.get('frame')==str(n),W=round(st.mean(w),2) if w else None,late_s=round(x['wall']-secs,2),cores=round(x['cpu_s']/x['wall'],3),other_cores=round(x['other_cpu_s']/x['wall'],2),irqs=x['irqs'],die_c=therm()['die_c'],why=x['why'],raw=x['rows'])
def browser(shim,clips,secs,screen):
    x=bp.run([C/c for c in clips],secs,hw=True,shim=shim,screen=screen,tick=guard); note(browser='with extra buffers' if shim else 'as built',irqs=irqs(),**x)
MAIN=[('h264-1080p60',C/'h264-1080p60.mp4','h264'),('hevc-2160p60',C/'hevc-2160p60.mp4','hevc'),('vp9-2160p60',C/'vp9-2160p60.webm','vp9'),('av1-2160p60',C/'av1-2160p60.webm','av1'),('av1-1080p60',C/'av1-1080p60.webm','av1'),('vp9-1080p60',C/'vp9-1080p60.webm','vp9'),('h264-2160p60',C/'h264-2160p60.mp4','h264')]
RISKY=[('hevc-main10',F/'WPP_A_ericsson_MAIN10_2.bit','hevc',True),('vp9p2-1080p60',C/'vp9p2-1080p60.webm','vp9',True),('av1p10-1080p60',C/'av1p10-1080p60.webm','av1',True),('av1-grain',G/'av1-grain.ivf','av1',False)]
N=dict(PINS.get('ref_frames',{}))
def test():
    global D
    s=2.5 if FAST else 7
    idle('before, driver unbound',2 if FAST else 6); need(guard()<85,'wait for the machine to cool down'); need(REH or R['steps'][-1]['other_cpu']<0.6,'the machine is busy, so watts would mean nothing. Nothing was touched. Try again when it is quiet')
    D=Driver(); time.sleep(1.5); guard(); idle('driver bound, nothing playing',2 if FAST else 6)
    good={n for n,f,c in MAIN if exact(n,f,c,False,N[n])}
    for n,f,c in MAIN[1:4]:
        if n in good: speed(n,f,c)
    plan=[('vp9-2160p60','schhcs'),('av1-1080p60','schhcs'),('h264-1080p60','chhc'),('hevc-2160p60','hc'),('av1-2160p60','ch')]
    e=time.monotonic()+5
    while time.monotonic()<e: guard(); time.sleep(.2)   # let the power sensor settle after the full-speed runs
    for n,order in plan:
        n,f,c=next(m for m in MAIN if m[0]==n)
        if n not in good: note(skipped=n,why='pixels were not exact'); continue
        for o in order: paced(n,f,c,o,s)
    with bp.Display() as d:
        browser(False,['h264-1080p60.mp4'],3,d); browser(True,['h264-1080p60.mp4','vp9-2160p60.webm','av1-2160p60.webm'],3,d)
    for n,f,c,deep in RISKY: exact(n,f,c,deep,N[n])
def main():
    global panel,D
    os.umask(0o077); (H/'work').mkdir(exist_ok=True); (H/'results').mkdir(exist_ok=True); need(os.geteuid()!=0,'run as the desktop user'); need(R['kernel']=='7.3.0-1-58-ARCH','written for kernel 58')
    for n,h in PINS['files'].items(): need(hashlib.sha256((H/n).read_bytes()).hexdigest()==h,n+' changed since it was reviewed')
    panel=PANEL.read_text(); R['brightness']=panel.strip(); R['profile']=json.loads(Path('/run/eyelinux-cpu/status').read_text())['policy']; ok=True; signal.signal(signal.SIGINT,signal.default_int_handler); signal.signal(signal.SIGTERM,signal.default_int_handler); signal.signal(signal.SIGHUP,signal.default_int_handler)
    if not REH: need(not (DEV/'driver').is_symlink() and Path('/sys/module/firmware_class/parameters/path').read_bytes()==b'\n','the decoder is not in its usual unbound state')
    try: test(); R['complete']=True
    except (Stop,KeyboardInterrupt,Exception) as e: R['stopped']=f'{type(e).__name__}: {e}'; note(stopped=R['stopped'])
    finally:
        if D: ok=D.close()
        R['restored']=ok and (REH or not (DEV/'driver').is_symlink()); R['seconds']=round(time.monotonic()-T0,1); save()
    if R['restored'] and R.get('complete'):
        D=None
        time.sleep(3)
        try: idle('after, driver released',2 if FAST else 6)
        except Stop: pass
    summary(); return 0 if R.get('complete') and R['restored'] else 1
def summary():
    P={}
    for x in R['steps']:
        if x.get('paced') and x['ok']: P.setdefault(x['paced'],{}).setdefault(x['side'],[]).append((x['W'],x['cores']))
    R['summary']={n:{s:dict(W=round(st.mean(w for w,_ in v),2),cores=round(st.mean(c for _,c in v),2),runs=[w for w,_ in v]) for s,v in d.items()} for n,d in P.items()}; save(); print('\nWatts for the whole laptop, and busy cores for the decoder process:')
    for n,d in R['summary'].items(): print(f'  {n:14}'+'   '.join(f"{s} {v['W']:.2f} W ({v['cores']:.2f}, {len(v['runs'])} runs)" for s,v in d.items()))
    print('Restored:',R['restored'],'  Stopped:',R.get('stopped','no'),'\nSaved',RES)
if __name__=='__main__': sys.exit(main())
