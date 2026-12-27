"""Unattended AC controls. Require one panel state per run, never change it."""
from pathlib import Path
import datetime as dt, fcntl, json, os, signal, stat, subprocess as sp, sys, time
HOME=Path.home()
ROOT=HOME/'eyelinux'
HERE=Path(__file__).resolve().parent
RAW=ROOT/'build/match/raw'
LOG=ROOT/'build/night'
MATCH=ROOT/'benchmarks/match'
LOCK=Path('/run/user')/str(os.getuid())/'eyelinux-v10.lock'
LIMIT=dt.datetime(2026,12,13,14,54,tzinfo=dt.timezone.utc).timestamp()
COHORT=os.environ.get('LAB_PANEL','locked')
DPMS,ACTUAL,LOCKED={'locked':('Off',0,b'true'),'awake':('On',240,b'false')}[COHORT]
sys.path.insert(0,str(MATCH))
import visit
def need(ok,why):
    if not ok: raise RuntimeError(why)
def lock():
    f=os.fdopen(os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600),'r+')
    st=os.fstat(f.fileno())
    need(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_nlink==1, 'lock owner or type')
    fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    return f
def context():
    quiet=os.environ.get('LAB_QUIET','')
    if quiet:
        need(quiet.isalnum() and len(quiet)<=16,'unexpected desktop controls')
        marker=LOG/(quiet+'.quiet')
        need(marker.is_file() and not marker.is_symlink(),'idle control ended')
        pid=int(marker.read_text())
        need(pid>1 and Path('/proc',str(pid)).stat().st_uid==os.getuid(),'idle control lost')
    info = Path('/proc/meminfo').read_text().splitlines()
    available = int(next(i for i in info if i.startswith('MemAvailable:')).split()[1]) // 1024
    need(available >= 16384, 'less than 16 GiB available memory')
    panel,=Path('/sys/class/drm').glob('card*-eDP-*/dpms')
    power=Path('/sys/class/power_supply')
    display=Path('/sys/class/backlight/apple-panel-bl')
    online=int((power/'macsmc-ac/online').read_text())
    dpms=panel.read_text().strip()
    actual=int((display/'actual_brightness').read_text())
    level=int((display/'brightness').read_text())
    need(online==1 and dpms==DPMS and actual==ACTUAL and level==240,'panel or AC changed')
    limits=[int(Path(f'/sys/devices/system/cpu/cpufreq/policy{i}/scaling_max_freq').read_text()) for i in (0,6,12)]
    need(limits==[1992000,1992000,1980000], 'stock caps changed')
    thermal=json.loads(Path('/run/ilinux-cpu/thermal.json').read_text())
    need(-1<time.time()-thermal['t']<4 and 0<thermal['die_c']<85 and thermal['requested_khz']==2100000
         and thermal['fan_assist']['status'] in ('idle','engaged') and len(thermal['fans_rpm'])==2
         and all(type(v)==int and v>=0 for v in thermal['fans_rpm'])
         and not any(thermal['events'].get(k) for k in ('sensor-lost','down','hard')), 'thermal or policy guard')
    need(time.time()<LIMIT and not (LOG/'finish').exists(),'end of lab')
    batt=power/'macsmc-battery'
    return dict(t=time.monotonic(),wall=time.time(),online=online,dpms=dpms,actual=actual,level=level,
                charge=int((batt/'capacity').read_text()),state=(batt/'status').read_text().strip(),
                temp=thermal['die_c'],fan=thermal['fans_rpm'],caps=limits,available_mib=available,
                desktop='spare' if quiet else COHORT)
def check_lock():
    need(sp.check_output(['omarchy-shell','lock','isLocked'],timeout=4).strip()==LOCKED,'lock state changed')
def run(args,trace,extra_check=None):
    check_lock()
    start=context()
    print(json.dumps(dict(start=start)),file=trace,flush=True)
    p=sp.Popen(args,cwd=ROOT)
    try:
        while p.poll() is None:
            x=context()
            if extra_check is not None:extra_check()
            if x['t']-start['t']>30:
                print(json.dumps(dict(live=x)),file=trace,flush=True)
                start=x
            try:p.wait(timeout=1)
            except sp.TimeoutExpired:pass
        need(p.returncode==0, f'child exit {p.returncode}')
        check_lock()
        print(json.dumps(dict(end=context())),file=trace,flush=True)
    finally:
        if p.poll() is None:
            p.terminate()
            p.wait(timeout=20)
def main(group,label):
    os.umask(0o077)
    jobs=visit.schedule(group,label,RAW)
    with lock(),(LOG/f'{label}-{group}.trace').open('x') as trace:
        run([sys.executable,'-I','-B',MATCH/'visit.py',group,label,'--run'],trace)
        for plan,n,_ in jobs:
            rows=visit.read(RAW/n/'samples.jsonl')
            need(rows and all(r['ac']==1 and r['brightness']==.4 and r['actual_brightness']==ACTUAL/600 for r in rows),
                'unstable display or AC, reject')
            print('Validated',COHORT,'AC',plan,len(rows),'samples, max °C',max(r['TCMb'] for r in rows))
if __name__=='__main__':
    def terminate(*args):raise SystemExit(143)
    signal.signal(signal.SIGTERM,terminate)
    signal.signal(signal.SIGHUP,terminate)
    main(*sys.argv[1:])
