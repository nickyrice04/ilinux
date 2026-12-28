"""Root side of live-fault.sh. Like live_bind.py, with three differences: complaints that damaged video is supposed to cause are
reported but do not stop the test; it adds the two fixed device names and removes them again; and if the decoder is already on
because it has been installed, it leaves binding, names and firmware alone and only watches the kernel log. If it is installed
but off (a kernel not checked yet), it uses the installed firmware and names, and lets go of the decoder again at the end."""
import hashlib,json,os,re,select,signal,subprocess,sys,tempfile,time
from pathlib import Path
SHA='585f0a54c47078cb1c8c5928d7937dbcb99391aab53cec8f712af30c15071d5f'; SIZE=73728; LIMIT=316
NAME='2309080000.avd'; DRV=Path('/sys/bus/platform/drivers/avd'); DEV=Path('/sys/bus/platform/devices')/NAME; LINK=DEV/'driver'
PARAM=Path('/sys/module/firmware_class/parameters/path'); REF=Path('/sys/module/apple_avd/refcnt'); PD=Path('/sys/kernel/debug/pm_genpd/avd_sys')
OURS=re.compile(r'avd|2309080000|2309020000'); GRAVE=re.compile(r'avd|2309080000|2309020000|dart|iommu|pmgr|genpd|SError|BUG|Oops|WARNING|Internal error|panic|hung|stall|Call trace|Unable to handle',re.I)
FINE=re.compile(r'cannot alloc new empty domain')
# Our driver talking about bad video or about one of its own resets that worked. Anything about giving up, or from the DART, is not in here.
FAULT=re.compile(r'^avd 2309080000\.avd: (?!.*(?:retired|recover: .*failed|parked|inactive|not restored|not touching|did not start|WARNING|final runtime))')
# Before it resets the decoder the driver takes away all its memory and waits 5 ms, so that writes still on their way bounce off (avd-pm.c,
# avd_pm_park: "Outstanding transfers drain into faults before any reset"). Only between those two log lines are such faults expected.
# The kernel prints ten of them in five seconds and counts the rest; the count comes out at the start of the next burst.
DRAIN=re.compile(r'^apple-dart 2309020000\.iommu: translation fault: SID:\d+ (?:read|write) |^apple_dart_t8110_v2_irq: \d+ callbacks suppressed$')
class Judge:
    """One kernel line after the other: is it a reason to stop?"""
    def __init__(s,strict): s.strict=strict; s.cut=False; s.since=None; s.drains=0
    def __call__(s,msg,level):
        if msg.startswith('avd 2309080000.avd: recover: '):
            w=msg.split('recover: ',1)[1]
            if w.startswith('start'): s.since=time.monotonic()
            if w=='block DMA': s.cut=True; s.drains+=1
            elif w!='stop firmware': s.cut=False
            if w=='done': s.since=None
        if 'decoder resting after repeated resets' in msg: s.cut=False   # memory stays blocked, but nothing may be on its way any more
        if s.strict: return level<=4 and bool(GRAVE.search(msg)) and not FINE.search(msg) or level<=2
        if s.cut and level in(3,4) and DRAIN.match(msg): return False
        return (level<=4 and bool(GRAVE.search(msg)) or level<=2) and not FINE.search(msg) and not FAULT.search(msg)
    def stuck(s): return s.since is not None and time.monotonic()-s.since>3
class Count:
    """The memory guard's own interrupt counter also sees what the kernel did not print. It may only rise during a reset."""
    def __init__(s,judge,read): s.j=judge; s.read=read; s.n=read(); s.d=judge.drains
    def __call__(s,log):
        why=log(); n=s.read()
        if n!=s.n and s.d==s.j.drains and not s.j.cut: why=log() or why   # a reset may have begun after the log was read
        if s.j.cut: return why
        if s.d!=s.j.drains: s.d=s.j.drains; n=s.read()
        elif n!=s.n: why=why or f'the memory guard reported {n-s.n} faults outside a reset'
        s.n=n; return why
def guard():
    """Interrupt 0x10978 (0x978 in the device tree, 0x10000 for a wired line) belongs to the decoder's memory guard alone."""
    d=[p for p in Path('/sys/kernel/irq').iterdir() if (p/'hwirq').read_text().strip()=='67960' and (p/'actions').read_text().strip()=='apple-dart fault handler']
    need(len(d)==1 and Path('/sys/bus/platform/devices/2309020000.iommu/of_node/interrupts').read_bytes()[8:12]==(0x978).to_bytes(4,'big'),'memory guard interrupt not found')
    return lambda: sum(map(int,(d[0]/'per_cpu_count').read_text().split(',')))
MADE=[]
NAMES={'video4linux':'/dev/video-dec0','media':'/dev/media-dec0'}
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
FW=Path('/usr/lib/firmware/apple/avd-fw-v5-t2.bin')
def load():
    """Installed but off: the driver finds firmware and names by itself. Loading it also binds it."""
    need(hashlib.sha256(FW.read_bytes()).hexdigest()==SHA and PARAM.read_bytes()==b'\n','the installed firmware is not the checked one')
    if DRV.exists(): put(DRV/'bind',NAME.encode())
    else: subprocess.run(['/usr/bin/modprobe','apple_avd'],check=True,timeout=15,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL)
    need(LINK.is_symlink() and LINK.resolve()==DRV,'bind failed'); end=time.monotonic()+5
    while not all(map(os.path.exists,NAMES.values())): need(time.monotonic()<end,'the fixed device names did not appear'); time.sleep(.1)
def name(on):
    for kind,link in NAMES.items():
        link=Path(link)
        if not on:
            if link in MADE: link.unlink(missing_ok=True)
            continue
        d=[p.name for p in Path('/sys/class',kind).iterdir() if DEV.resolve() in p.resolve().parents and re.fullmatch(r'(video|media)\d+',p.name)] if Path('/sys/class',kind).is_dir() else [p.name for p in Path('/sys/bus/media/devices').iterdir() if DEV.resolve() in p.resolve().parents]
        need(len(d)==1 and not link.is_symlink() and not link.exists(),'device name '+str(link)+' not free'); link.symlink_to(d[0]); MADE.append(link)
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
    os.umask(0o077); need(os.geteuid()==0 and os.uname().release in('7.3.0-1-58-ARCH','7.3.0-1-100-eye1-ARCH'),'wrong kernel or user')
    need(b'apple,j716c' in Path('/proc/device-tree/compatible').read_bytes().split(b'\0'),'wrong machine')
    for s in(signal.SIGHUP,signal.SIGINT,signal.SIGTERM): signal.signal(s,signal.SIG_IGN)
    blob=sys.stdin.buffer.read(SIZE); need(len(blob)==SIZE,'short firmware')
    strict='strict' in sys.argv[1:]   # good clips only: then every complaint of the decoder ends the test
    judge=Judge(strict); k=os.open('/dev/kmsg',os.O_RDONLY|os.O_NONBLOCK); os.lseek(k,0,os.SEEK_END); why=None
    def log():
        bad=None
        while True:
            try: r=os.read(k,8192).decode(errors='replace')
            except BlockingIOError: return bad or ('a reset of the decoder did not finish in 3 s' if judge.stuck() else None)
            except OSError: continue
            head,_,msg=r.partition(';'); msg=msg.split('\n')[0][:300]; level=int(head.split(',')[0])&7
            if 'UFW' in msg or 'MAC=' in msg: continue
            if OURS.search(msg) or level<=2 or(level<=4 and GRAVE.search(msg)): say(kernel=msg,level=level)
            if judge(msg,level): bad=bad or msg
    here=LINK.is_symlink(); count=Count(judge,guard()); say(before=domain(),installed=here,guard=count.n)
    try:
        if here: pass
        elif FW.exists(): load()
        else: bind(blob); time.sleep(.5); name(True)
        why=count(log)
        if why: raise RuntimeError('kernel message at bind: '+why)
        say(bound=True); end=time.monotonic()+LIMIT; tick=0
        while time.monotonic()<end:
            if select.select([sys.stdin.buffer],[],[],.2)[0]: break
            why=count(log)
            if why: say(alarm=why); select.select([sys.stdin.buffer],[],[],6); break
            tick+=1
            if tick%25==0: say(domain=domain())
        else: say(alarm='time limit')
    finally:
        time.sleep(.3); name(False) if not here else None; ok=here or release(); time.sleep(.5); log(); say(guard=count.read(),drains=judge.drains); say(released=ok,path_ok=PARAM.read_bytes()==b'\n',after=domain())
if __name__=='__main__':
    try: main()
    except Exception as e: say(error=f'{type(e).__name__}: {e}'); sys.exit(1)
