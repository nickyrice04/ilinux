"""Root side of live-decode.sh. Accepts one checked firmware image on stdin, binds the video decoder, watches the kernel log,
releases on end of input, on the time limit, or at the first unexpected kernel message. Takes no commands and no paths."""
import hashlib,json,os,re,select,signal,sys,tempfile,time
from pathlib import Path
SHA='585f0a54c47078cb1c8c5928d7937dbcb99391aab53cec8f712af30c15071d5f'; SIZE=73728; LIMIT=228
NAME='2309080000.avd'; DRV=Path('/sys/bus/platform/drivers/avd'); DEV=Path('/sys/bus/platform/devices')/NAME; LINK=DEV/'driver'
PARAM=Path('/sys/module/firmware_class/parameters/path'); REF=Path('/sys/module/apple_avd/refcnt'); PD=Path('/sys/kernel/debug/pm_genpd/avd_sys')
OURS=re.compile(r'avd|2309080000|2309020000'); GRAVE=re.compile(r'avd|2309080000|2309020000|dart|iommu|pmgr|genpd|SError|BUG|Oops|WARNING|Internal error|panic|hung|stall|Call trace|Unable to handle',re.I)
FINE=re.compile(r'cannot alloc new empty domain')
def need(ok,why):
    if not ok: raise RuntimeError(why)
def say(**k): sys.stdout.write(json.dumps(k)+'\n'); sys.stdout.flush()
def put(p,b):
    with p.open('wb',buffering=0) as f: need(f.write(b)==len(b),'short sysfs write')
def domain():
    out={}
    for n in('current_state','active_time','total_idle_time'):
        try: out[n]=(PD/n).read_text().strip()
        except OSError: pass
    try: out['runtime']=(DEV/'power/runtime_status').read_text().strip()
    except OSError: pass
    return out
def bind(blob):
    need(hashlib.sha256(blob).hexdigest()==SHA,'wrong firmware'); need(not LINK.is_symlink() and REF.read_text().strip()=='0','decoder already in use')
    need(PARAM.read_bytes()==b'\n' and not Path('/usr/lib/firmware/apple/avd-fw-v5-t2.bin').exists(),'firmware search path or file is not in its usual state')
    with tempfile.TemporaryDirectory(prefix='avd-trial-',dir='/run') as t:
        (Path(t)/'apple').mkdir(mode=0o700); (Path(t)/'apple/avd-fw-v5-t2.bin').write_bytes(blob); want=os.fsencode(t)
        try:
            put(PARAM,want); need(PARAM.read_bytes()==want+b'\n','search path not taken'); put(DRV/'bind',NAME.encode())
        finally:
            if PARAM.read_bytes()==want+b'\n': put(PARAM,b'\0')
            need(PARAM.read_bytes()==b'\n','search path not restored')
    need(LINK.resolve()==DRV,'bind failed')
def release():
    if not LINK.is_symlink(): return True
    need(LINK.resolve()==DRV,'unexpected driver'); end=time.monotonic()+7
    while time.monotonic()<end:
        if REF.read_text().strip()=='0':
            time.sleep(.3)
            if REF.read_text().strip()=='0': put(DRV/'unbind',NAME.encode()); return not LINK.is_symlink()
        time.sleep(.2)
    return False   # still open somewhere: leave it bound rather than pull it from under a client
def main():
    os.umask(0o077); need(os.geteuid()==0 and os.uname().release=='7.3.0-1-58-ARCH','wrong kernel or user')
    need(b'apple,j716c' in Path('/proc/device-tree/compatible').read_bytes().split(b'\0'),'wrong machine')
    for s in(signal.SIGHUP,signal.SIGINT,signal.SIGTERM): signal.signal(s,signal.SIG_IGN)
    blob=sys.stdin.buffer.read(SIZE); need(len(blob)==SIZE,'short firmware')
    k=os.open('/dev/kmsg',os.O_RDONLY|os.O_NONBLOCK); os.lseek(k,0,os.SEEK_END); why=None
    def log():
        bad=None
        while True:
            try: r=os.read(k,8192).decode(errors='replace')
            except BlockingIOError: return bad
            except OSError: continue
            head,_,msg=r.partition(';'); msg=msg.split('\n')[0][:300]; level=int(head.split(',')[0])&7
            if 'UFW' in msg or 'MAC=' in msg: continue
            if OURS.search(msg) or level<=2 or(level<=4 and GRAVE.search(msg)): say(kernel=msg,level=level)
            if (level<=4 and GRAVE.search(msg) or level<=2) and not FINE.search(msg): bad=bad or msg
    say(before=domain())
    try:
        bind(blob); why=log()
        if why: raise RuntimeError('kernel message at bind: '+why)
        say(bound=True); end=time.monotonic()+LIMIT; tick=0
        while time.monotonic()<end:
            if select.select([sys.stdin.buffer],[],[],.2)[0]: break
            why=log()
            if why: say(alarm=why); select.select([sys.stdin.buffer],[],[],6); break
            tick+=1
            if tick%25==0: say(domain=domain())
        else: say(alarm='time limit')
    finally:
        time.sleep(.3); ok=release(); time.sleep(.5); log(); say(released=ok,path_ok=PARAM.read_bytes()==b'\n',after=domain())
if __name__=='__main__':
    try: main()
    except Exception as e: say(error=f'{type(e).__name__}: {e}'); sys.exit(1)
