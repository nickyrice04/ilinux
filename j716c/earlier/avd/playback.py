"""Stock mpv vs two decode threads. Null presentation, no user scripts or configuration."""
from pathlib import Path
import fcntl,json,os,resource,subprocess,time,statistics,sys,tempfile
root=Path(__file__).resolve().parent
os.chdir(root)
os.umask(0o077)
lock=(Path('/run/user')/str(os.getuid())/'eyelinux-v10.lock').open('rb')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
panel=Path('/sys/class/backlight/apple-panel-bl/brightness')
level=panel.read_text()
sensor=Path('/sys/class/hwmon/hwmon10/power1_input')
assert sensor.with_name('power1_label').read_text().strip()=='Total System Power'
def sample():
    t=json.loads(Path('/run/ilinux-cpu/thermal.json').read_text())
    assert 0<t['die_c']<82 and -1<time.time()-t['t']<3 and t['cap_khz']==1992000
    assert panel.read_text()==level and Path('/sys/class/power_supply/macsmc-ac/online').read_text().strip()=='1'
    p=int(sensor.read_text())/1e6
    assert 0<p<200
    return time.monotonic(),p,t['die_c']
def run(n,clip,extra=[]):
    args=['mpv','--no-config','--no-audio','--no-osc','--vo=null','--no-input-terminal','--no-load-scripts','--script=video-count.lua','--no-msg-color','--term-status-msg=',*extra]
    if n:args+=['--vd-lavc-threads='+str(n)]
    args.append(clip)
    b=resource.getrusage(resource.RUSAGE_CHILDREN)
    a=[sample()]
    p=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    try:
        while p.poll() is None:
            time.sleep(.1);a.append(sample())
            assert a[-1][0]-a[0][0]<18
        msg=p.stdout.read()
        assert p.returncode==0 and 'check 0 0 360 359 ' in msg and 'End of file' in msg,msg[-300:]
    finally:
        if p.poll() is None:p.kill();p.wait()
    e=resource.getrusage(resource.RUSAGE_CHILDREN)
    elapsed=a[-1][0]-a[0][0]
    assert 11.8<elapsed<12.6
    for i in range(30): time.sleep(.1);a.append(sample())
    assert max(y[0]-x[0] for x,y in zip(a,a[1:]))<.5
    return dict(threads=n or 'auto',clip=clip,seconds=elapsed,frames=360,dropped=0,panel=int(level),cpu_s=e.ru_stime+e.ru_utime-b.ru_stime-b.ru_utime,voluntary=e.ru_nvcsw-b.ru_nvcsw,joules=sum((y[0]-x[0])*(y[1]+x[1])/2 for x,y in zip(a,a[1:])),peak_c=max(x[2] for x in a))
if __name__=='__main__':
    if not __debug__:sys.exit('checks required')
    out=Path(tempfile.mkdtemp(dir=root,prefix='mpv.'))/'results.jsonl'
    print(out,flush=True)
    for n in [0,2,2,0]:
        time.sleep(2)
        report=run(n,'twelve.mp4')
        print(report,flush=True)
        with out.open('a') as f: print(json.dumps(report),file=f)
