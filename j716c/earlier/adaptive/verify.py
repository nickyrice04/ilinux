"""Read-only verification of both service images, selection and desktop settings."""
import json,os,stat,sys,time,subprocess as sp
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import governor as g,control as c
from response import bootstrap as setup,build
import motion

def require(ok,reason):
    if not ok:raise RuntimeError(reason)
CLOCK=Path('/etc/systemd/system/ilinux-thermald.service.d/90-clockd.conf')
BUILT=D.parent/'summit/rollout/clock'
def clock_service():
    """The single controller that replaced both services on December 23. Same strictness, new expectations."""
    image=Path('/usr/local/lib/eyelinux-clockd')
    for a,b in ((image,BUILT/'clockd'),(CLOCK,BUILT/'90-clockd.conf')):
        st=a.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022 and st.st_nlink==1,'unexpected permissions on '+str(a))
        require(a.read_bytes()==b.read_bytes(),'installed '+a.name+' differs from the tested one')
    show=lambda unit,field:sp.check_output(['systemctl','show','-P',field,unit],text=True,timeout=6).strip()
    unit=setup.THERM
    require(show(unit,'UnitFileState')=='enabled' and show(unit,'SubState')=='running' and int(show(unit,'MainPID'))>1,'inactive '+unit)
    require(show(unit,'DropInPaths').split()[-1]==str(CLOCK) and 'path='+str(image)+' ' in show(unit,'ExecStart'),'different active unit')
    require(show(unit,'WatchdogUSec')=='10s' and str(image)+' --restore-safe' in show(unit,'ExecStopPost'),'missing watchdog or cleanup')
    require(show(setup.CPUNAME,'UnitFileState')=='disabled' and show(setup.CPUNAME,'ActiveState')=='inactive','the replaced service is active')
    require(c.status().get('policy'),'controller did not report its profile')
    return {unit:dict(MainPID=show(unit,'MainPID'),NRestarts=show(unit,'NRestarts'),CPUUsageNSec=show(unit,'CPUUsageNSec'))}
def verify():
    require(os.getuid()==os.geteuid()==1000,'normal desktop user only')
    g.platform()
    setup.verified(setup.ORIGINAL)
    setup.verified(dict(zip(setup.TARGETS,setup.PINS)))
    require(build.smart()==setup.TARGETS[1].read_text() and build.render()==setup.TARGETS[0].read_text(),
            'emitted service code changed')
    replaced=CLOCK.exists()
    extra=c.SINGLE.exists()
    option=None
    if replaced:result=clock_service()
    elif extra:
        from light import install
        light,_=install.setup()
        if c.TIMING.exists():
            from cadence import install as timing
            option=timing.checked()
        else:light.layout(True)
    elif c.TIMING.exists():raise RuntimeError('timing overlay without single-thread guard')
    for n,owner in [(c.MODE,1000),(g.HOLD,0),(c.WAKE,1000)]+([(c.SINGLE,1000)] if extra else []):
        setup.secure(n.parent)
        st=n.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_uid==owner and not st.st_mode&0o022 and st.st_nlink==1,
                'unexpected permissions on '+str(n))
    if not replaced:result={}
    for i,name in enumerate(() if replaced else (setup.THERM,setup.CPUNAME)):
        fields='ActiveState,SubState,UnitFileState,MainPID,NRestarts,WatchdogUSec,DropInPaths,CPUUsageNSec,MemoryCurrent'
        v=sp.check_output(['systemctl','show','-p',fields,name],text=True,timeout=6)
        info=dict(l.split('=',1) for l in v.splitlines())
        require(info['UnitFileState']=='enabled' and info['ActiveState']=='active' and
                info['SubState']=='running' and int(info['MainPID'])>1,'inactive '+name)
        want=[str(setup.TARGETS[i+2])]
        if extra:want.append(str(light.TARGETS[i+2]))
        if option and i:want.append(str(option.TARGETS[1]))
        require(info['DropInPaths'].split()==want,'different service overrides')
        execstart=sp.check_output(['systemctl','show','-P','ExecStart',name],text=True,timeout=5)
        image=option.TARGETS[0] if option and i else (light if extra else setup).TARGETS[i]
        require(str(image) in execstart,'different active unit')
        if i==1:
            require(info['WatchdogUSec']=='4s','missing watchdog')
            clean=sp.check_output(['systemctl','show','-P','ExecStopPost',name],text=True,timeout=5)
            require(str(image if extra else setup.LIB/'eyelinux-cpu.py') in clean,'missing cleanup')
        result[name]=info
    selected=c.selection()
    info=c.status()
    require(info['profile']==c.MODES[selected].decode('ascii') and
            info['state'] not in ('telemetry unavailable','external control'),'controller inactive or overridden')
    s=json.loads(g.STATE.read_bytes())
    g.health(s,time.time())
    require(all((p/'scaling_governor').read_text().strip()=='schedutil' for p in g.POL),'different governor')
    for n,target in [('eyelinux-cpu',D/'control.py'),('eyelinux-balanced',D.parent/'cpu/balanced.py'),
                     ('eyelinux-ffmpeg',D.parent/'cpu/codec/ffmpeg.py')]:
        command=Path.home()/'.local/bin'/n
        require(command.is_symlink() and command.resolve()==target and os.access(command,os.X_OK),'check '+n)
    for n,target in [('eyelinux-boost',D/'eyelinux-boost'),('eyelinux-auto',D.parent/'auto/eyelinux-auto')]:
        command=Path.home()/'.local/bin'/n
        require(command.read_bytes()==target.read_bytes() and os.access(command,os.X_OK),'check '+n)
    return dict(services=result,selection=selected,state=info['state'],wake=c.WAKE.read_text()=='1',
                single_mhz=c.single() if extra else None,timing=c.timing(),timing_option=option is not None,
                requested_khz=info['request_khz'],thermal_khz=s['requested_khz'],temperature=s['die_c'],
                power='AC' if int(g.AC.read_bytes()) else 'battery',balanced=g.balanced(),
                display=motion.screen(),animations=motion.current(),portal=motion.portal(),
                limits=[int((p/'scaling_max_freq').read_bytes()) for p in g.POL],
                minima=[int((p/'scaling_min_freq').read_bytes()) for p in g.POL],events=s['events'])
if __name__=='__main__':
    try:
        data=verify()
        print(json.dumps(data,indent=2,allow_nan=False))
    except (OSError,RuntimeError,sp.SubprocessError,KeyError,ValueError) as e:
        raise SystemExit('Check failed. '+str(e))
