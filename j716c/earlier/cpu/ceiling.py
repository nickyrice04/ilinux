"""J716c one-interval guard, derived from ../auto/guard.py. No paths, workload or shell text from the client."""
import hashlib,json,os,select,signal,subprocess,sys,time
from pathlib import Path

CPU='/usr/local/bin/ilinux-cpu'
ENV={'PATH':'/usr/bin:/bin','LANG':'C','PYTHONSAFEPATH':'1','PYTHONNOUSERSITE':'1'}
D=Path('/run/ilinux-cpu')
BASE=(1992000,1992000,1980000)
PLAN={
    '2304':(2304000,2304000,2292000),
    '2652':(2652000,2652000,2580000),
    '3000':(2964000,2964000,2880000),
    '3500':(3240000,3240000,3432000),
}
MODE=None
FAST=None
POL=Path('/sys/devices/system/cpu/cpufreq')
AC=Path('/sys/class/power_supply/macsmc-ac/online')
CLOCK=time.monotonic
def require(ok,why):
    if not ok:raise RuntimeError(why)
def limits():
    return tuple(int((POL/f'policy{i}/scaling_max_freq').read_text()) for i in (0,6,12))
def read():
    return json.loads((D/'thermal.json').read_text())
def requested():
    return int((D/'request').read_text())
def original():
    return requested()==2100000 and limits()==BASE and read()['requested_khz']==2100000
def healthy(t,now):
    require(-1<now-t['t']<3 and 1<t['die_c']<85,'hotspot or sensor')
    require(t['fan_assist']['status'] in ('idle','engaged') and len(t['fans_rpm'])==2 and
            all(type(n)==int and n>=0 for n in t['fans_rpm']),'fan status')
    require(not any(t['events'].get(k) for k in ('down','hard','sensor-lost')),'thermal event')
def sample():
    require(AC.read_text().strip()=='1','AC lost')
    t=read()
    healthy(t,time.time())
    hw=Path('/sys/class/hwmon/hwmon10')
    require((hw/'temp7_label').read_text().strip()=='TCMb' and
            0<int((hw/'temp7_input').read_text())<84000,'fresh hotspot limit')
    return t
def service():
    subprocess.run(['/usr/bin/systemctl','is-active','--quiet','ilinux-thermald.service'],
                   check=True,timeout=1,cwd='/',env=ENV,stdin=subprocess.DEVNULL)
def baseline():
    require(os.uname().release=='7.3.0-1-58-ARCH' and b'apple,j716c' in
            Path('/proc/device-tree/compatible').read_bytes().split(b'\0'),'unexpected platform')
    for path,digest in [(CPU,'4e30c8d5a4fa25f48cf8137835c9be6683df750ce80735efcdfa0dc40e0908fe'),
                        ('/usr/local/lib/ilinux/thermald','e838d27ca5bfce5dbda20e6e0cd12d9fdfd300f5848f05045a1aa5f107805413')]:
        st=os.stat(path)
        require(st.st_uid==0 and not st.st_mode&0o022 and
                hashlib.sha256(Path(path).read_bytes()).hexdigest()==digest,'unexpected thermal binaries')
    service()
    require(original() and sample()['die_c']<65,'need stock profile and cool start')
def command(mode):
    require(mode=='safe' or (mode==MODE and mode in PLAN),'invalid mode')
    return subprocess.Popen([CPU,mode],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                            env=ENV,cwd='/',start_new_session=True)
def stop_process(p):
    if p is not None and p.poll() is None:
        try:os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        p.wait(timeout=2)
def restore():
    for _ in range(2):
        p=None
        try:
            p=command('safe')
            p.wait(timeout=6)
            if p.returncode==0 and original():return
        except Exception:pass
        finally:stop_process(p)
    raise RuntimeError('restore unconfirmed, run sudo ilinux-cpu safe')
def backup(fd,deadline):
    # This supervisor owns the controller, so loss of the client or the
    # main guard cannot leave an outstanding boost write after rollback.
    require(select.select([fd],[],[],2)[0] and os.read(fd,1)==b'.','no start pulse')
    require(CLOCK()<deadline-3 and sample()['die_c']<65,'start expired or warm')
    p=None
    try:
        p=command(MODE)
        start=last=CLOCK()
        while CLOCK()<deadline:
            now=CLOCK()
            require(now-last<2.5,'lost guard heartbeat')
            sample()
            result=p.poll()
            require(result in (None,0) and (result==0 or now-start<5),'controller failed')
            if select.select([fd],[],[],.25)[0]:
                msg=os.read(fd,256)
                if not msg or b'!' in msg:break
                last=CLOCK()
    finally:
        try:stop_process(p)
        finally:restore()
def start_backup(deadline):
    rd,wr=os.pipe()
    pid=os.fork()
    if not pid:
        os.close(wr)
        try:
            os.setsid()
            backup(rd,deadline)
        except BaseException as exc:
            print('Supervisor stopped:',exc,file=sys.stderr,flush=True)
            os._exit(2)
        os._exit(0)
    os.close(rd)
    return pid,wr
def recv(timeout):
    if not select.select([0],[],[],timeout)[0]:return None
    b=os.read(0,128)
    if not b or b'Q' in b:return b'Q'
    require(all(v in b'.S' for v in b),'invalid command')
    return b'S' if b'S' in b else b'.'
def burst(end):
    baseline()
    start=last=checked=CLOCK()
    until=min(end,start+30)
    pid,fd=start_backup(until)
    try:
        reached=False
        while True:
            now=CLOCK()
            if now>=until-.15:return 'deadline'
            t=sample()
            require(now-last<2.5,'client lost')
            os.write(fd,b'.')
            if now-checked>=2:
                service();checked=now
            if now-start>=1.5:require(requested()==int(MODE)*1000,'request changed')
            actual=limits()
            require(all(lo<=v<=hi for lo,v,hi in zip(BASE,actual,FAST)),'unexpected ceilings')
            ready=actual==FAST and t['requested_khz']==int(MODE)*1000
            require(ready or (not reached and now-start<9),'unstable or missing ramp')
            if ready and not reached:
                service();reached=True
                print('fast',flush=True)
            msg=recv(.25)
            if msg in (b'Q',b'S'):return 'quit' if msg==b'Q' else 'idle'
            if msg is not None:last=CLOCK()
    finally:
        os.close(fd)
        _,status=os.waitpid(pid,0)
        if status!=0 or not original():
            restore()
            raise RuntimeError('supervisor stopped, safe profile requested again')
def main():
    global MODE,FAST
    require(os.geteuid()==0,'external authentication required')
    require(len(sys.argv)==2 and sys.argv[1] in PLAN,'one fixed step required')
    MODE=sys.argv[1]
    FAST=PLAN[MODE]
    os.chdir('/')
    for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM):signal.signal(sig,signal.SIG_IGN)
    # The only incoming instructions are start, heartbeat and stop. No filenames or commands.
    baseline()
    print('ready',flush=True)
    require(select.select([0],[],[],4)[0] and os.read(0,1)==b'B','start missing')
    reason=burst(CLOCK()+29)
    require(original(),'check stock profile')
    print('stock',reason,flush=True)
if __name__=='__main__':main()
