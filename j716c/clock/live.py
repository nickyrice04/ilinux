"""Live functional check of the controller. Needs the trial running. Restores each control it touches."""
import fcntl,json,os,subprocess as sp,sys,time
from pathlib import Path
R=Path('/home/omarchy/Projects/eyelinux'); sys.path[:0]=[str(R/'qwen'),str(R/'reuse')]
P=[Path(f'/sys/devices/system/cpu/cpufreq/policy{i}/scaling_max_freq') for i in (0,6,12)]
caps=lambda:[int(p.read_text())//1000 for p in P]
st=lambda:json.loads(Path('/run/eyelinux-cpu/status').read_bytes()); th=lambda:json.loads(Path('/run/ilinux-cpu/thermal.json').read_bytes())
PROF=Path('/sys/class/platform-profile/platform-profile-0/profile')
FULL=[4380,4380,4608]; SAFE=[1992,1992,1980]; CHAT=[2964,2964,2880]; bad=[]
def until(f,secs=8):
    a=time.monotonic()
    while time.monotonic()-a<secs:
        if f(): return round(time.monotonic()-a,3)
        time.sleep(.01)
def check(name,f,secs=8):
    t=until(f,secs); print(('ok  ' if t is not None else 'FAIL'),name,t,caps(),st()['state'],st()['policy'],th()['die_c'],flush=True)
    if t is None: bad.append(name)
def root(*a,data=None): sp.run(['sudo','-n',*a],check=True,input=data,text=True,stdout=sp.DEVNULL)
def profile(v): root('tee',str(PROF),data=v+'\n')
was=PROF.read_text().strip(); GATE=Path('/sys/fs/cgroup/user.slice/cpu.uclamp.min'); gate=lambda:GATE.read_text().strip()
try:
    check('full when cool',lambda:caps()==FULL and st()['state']=='ready',15)
    check('hint on',lambda:gate()=='max',3)
    a=time.monotonic(); q=sp.Popen(['systemd-run','--user','--scope','-q','--slice=app.slice','--unit=claude-hint-probe','sleep','6'],stdin=sp.DEVNULL)
    g=Path(f'/sys/fs/cgroup/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service/app.slice/claude-hint-probe.scope/cpu.uclamp.min')
    t=until(lambda:g.exists(),3); check('new app gets the hint',lambda:g.read_text().strip()=='max',2)
    bg=g.parents[2]/'background.slice/cpu.uclamp.min'; print('ok  ' if not bg.exists() or bg.read_text().strip()!='max' else 'FAIL','background jobs left alone'); q.terminate(); q.wait()
    import session_lock
    a=time.monotonic(); f=session_lock.inhibit(); print('ok   lock client satisfied after',round(time.monotonic()-a,3),caps(),st()['state']); check('hint off under lock',lambda:gate()!='max',1)
    f.close(); check('full after release',lambda:caps()==FULL)
    with open(session_lock.LOCK,'a') as s:
        fcntl.flock(s,fcntl.LOCK_EX|fcntl.LOCK_NB); check('chat waiting',lambda:caps()==CHAT and st()['state']=='work')
        import service
        x=th(); service.between_questions(x,[n*1000 for n in caps()]); print('ok   chat guard accepts it')
    check('full after chat',lambda:caps()==FULL)
    root('ilinux-cpu','3000'); check('explicit 3000',lambda:caps()==CHAT and st()['state']=='external control')
    sp.run(['eyelinux-cpu','adaptive'],stdout=sp.DEVNULL); check('adaptive again',lambda:caps()==FULL and st()['state']=='ready')
    sp.run(['eyelinux-cpu','stock'],stdout=sp.DEVNULL); check('stock',lambda:caps()==SAFE and st()['state']=='stock selected')
    sp.run(['eyelinux-cpu','adaptive'],stdout=sp.DEVNULL); check('adaptive again',lambda:caps()==FULL and st()['state']=='ready')
    profile('low-power'); check('power saver',lambda:caps()==SAFE and st()['policy']=='power saver' and gate()!='max')
    profile('performance'); check('performance',lambda:caps()==FULL and st()['policy']=='performance')
    profile(was); check('back to '+was,lambda:st()['policy']==was)
    q=sp.run(['eyelinux-status'],capture_output=True,text=True); print('status exit',q.returncode,(q.stdout+q.stderr)[-700:])
    pid=int(sp.check_output(['systemctl','show','-P','MainPID','ilinux-thermald.service'])); 
    ns=lambda:int(sp.check_output(['systemctl','show','-P','CPUUsageNSec','ilinux-thermald.service'])); a=ns(); time.sleep(10); print('cpu %% of a core over 10 s: %.3f'%((ns()-a)/1e8),'rss KiB',sp.check_output(['ps','-o','rss=','-p',str(pid)],text=True).strip())
    root('kill','-9',str(pid)); check('killed: safe',lambda:caps()==SAFE,3); check('restarted',lambda:caps()==FULL and st()['state']=='ready',12)
finally:
    if PROF.read_text().strip()!=was: profile(was)
    sp.run(['eyelinux-cpu','adaptive'],stdout=sp.DEVNULL)
print('FAILED '+', '.join(bad) if bad else 'all passed'); sys.exit(bool(bad))
