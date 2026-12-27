"""A single temporary decoder comparison. Only bind.py runs elevated."""
from pathlib import Path
import os, sys, fcntl, hashlib, json, select, statistics, subprocess as sp, tempfile, time, signal
here=Path(__file__).resolve().parent
drv=here/'usr/lib/dri'
fw=Path.home()/'eyelinux/build/eyelinux/private-rr6ft7x6/avd-fw-v5-t2.bin'
dev=Path('/sys/bus/platform/devices/2309080000.avd')
sync=Path('/sys/bus/platform/devices/2380600000.power-management:power-controller@1d8/state_synced')
power=Path('/sys/class/hwmon/hwmon10/power1_input')
param=Path('/sys/module/firmware_class/parameters/path')
screen=Path('/sys/class/backlight/apple-panel-bl/brightness')
temp=Path('/run/ilinux-cpu/thermal.json')
ac=Path('/sys/class/power_supply/macsmc-ac/online')
taint=Path('/proc/sys/kernel/tainted')
def check(ok,msg):
    if not ok: raise RuntimeError(msg)
def pinned(path,sha):
    b=path.read_bytes()
    check(hashlib.sha256(b).hexdigest()==sha,'checksum mismatch '+path.name)
    return b
def sample():
    x=json.loads(temp.read_text())
    check(-1<time.time()-x['t']<4 and 0<x['die_c']<82,'temperature or telemetry')
    check(x['cap_khz']==1992000 and x['requested_khz']==2100000,'unexpected CPU limits')
    check(ac.read_text().strip()=='1' and screen.read_text()==panel,'AC or brightness changed')
    check(taint.read_text()==taint0,'kernel taint changed')
    w=int(power.read_text())/1e6
    check(0<w<200,'power range')
    return time.monotonic(),w,x['die_c']
def emit(**data):
    print(json.dumps(data),flush=True)
    if log:
        with log.open('a') as f: print(json.dumps(data),file=f)
def idle(name,duration=12):
    print('Sampling',name,flush=True)
    rows=[sample()]
    while rows[-1][0]-rows[0][0]<duration:
        time.sleep(.25);rows.append(sample())
    emit(idle=name,median_w=statistics.median(z[1] for z in rows),peak_c=max(z[2] for z in rows),synced=sync.read_text().strip())
def ff(hw,verify,seconds=12):
    name='avd' if hw else 'cpu'
    env=dict(PATH='/usr/bin:/bin',LANG='C',HOME=str(Path.home()))
    accel=['-hwaccel','none','-c:v','h264']
    if hw:
        media=[d for d in Path('/sys/bus/media/devices').glob('media[0-9]*') if d.resolve().is_relative_to(dev.resolve())]
        media=[d for d in media if Path('/dev',d.name).is_char_device()]
        check(len(media)==1,'need exactly one AVD media node')
        env.update(LIBVA_DRIVERS_PATH=str(drv),LIBVA_DRIVER_NAME='v4l2_request',
                   LIBVA_V4L2_REQUEST_MEDIA_PATH='/dev/'+media[0].name)
        accel=['-hwaccel','vaapi','-hwaccel_device','/dev/dri/renderD128','-hwaccel_output_format','vaapi']
    pace=[] if verify else ['-readrate','1','-stream_loop',str(seconds//3-1)]
    post=['-vf',('hwdownload,format=nv12,' if hw else '')+'format=yuv420p','-f','framemd5'] if verify else ['-progress','pipe:1','-f','null']
    cmd=['/usr/bin/ffmpeg','-nostdin','-nostats','-loglevel','error','-xerror',*accel,*pace,'-i',str(here/'fixture.mp4'),'-an','-fps_mode','passthrough',*post,'-']
    rows=[sample()]
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        p=sp.Popen(cmd,env=env,stdout=out,stderr=err,stdin=sp.DEVNULL)
        try:
            while p.poll() is None:
                time.sleep(.1);rows.append(sample())
                check(rows[-1][0]-rows[0][0]<seconds+9,'decoder timeout')
            err.seek(0);out.seek(0)
            msg=err.read(700).decode(errors='replace')
            check(p.returncode==0,name+' decode failed '+msg)
            lines=out.read().decode().splitlines()
        finally:
            if p.poll() is None:p.kill()
            p.wait(timeout=4)
    elapsed=rows[-1][0]-rows[0][0]
    if verify:
        hashes=[r.split()[-1] for r in lines if r and not r.startswith('#')]
        check(len(hashes)==90 and hashlib.sha256(('\n'.join(hashes)+'\n').encode()).hexdigest()=='b319c627d87ed0776d6b2768bb450fc742bf95dfc880ce6c601904671a40f8d6','frame mismatch')
        emit(verified=name,matched_frames=90)
    else:
        info=dict(r.split('=',1) for r in lines if '=' in r)
        check(info.get('progress')=='end' and int(info['frame'])==30*seconds and
              info['drop_frames']==info['dup_frames']=='0' and abs(elapsed-seconds)<1.5,'invalid real-time run')
        for _ in range(30):
            time.sleep(.1);rows.append(sample())
        check(max(b[0]-a[0] for a,b in zip(rows,rows[1:]))<.6,'sampling gap')
        joules=sum((b[0]-a[0])*(b[1]+a[1])/2 for a,b in zip(rows,rows[1:]))
        emit(decode=name,frames=int(info['frame']),elapsed=round(elapsed,2),total_j=round(joules,2),peak_c=max(z[2] for z in rows))
def trial(root,blob):
    sp.run(['/usr/bin/sudo','-v'],check=True)
    idle('before')
    check(sample()[2]<65,'wait for cooler start')
    proc=sp.Popen(['/usr/bin/sudo','-n','/usr/bin/python3','-I','-S','-B','-c',root.decode()],stdin=sp.PIPE,stdout=sp.PIPE)
    try:
        proc.stdin.write(blob);proc.stdin.flush()
        check(select.select([proc.stdout],[],[],15)[0] and proc.stdout.readline().strip()==b'bound','probe failed or timed out')
        check(param.read_bytes()==b'\n' and (dev/'driver').resolve()==Path('/sys/bus/platform/drivers/avd'),'unexpected binding')
        time.sleep(3)
        emit(bound=True,search_path_restored=True)
        idle('bound')
        ff(True,True)
        time.sleep(3)
        for hw in [False,True,True,False]:
            check(proc.poll() is None,'binding expired')
            ff(hw,False)
    finally:
        try:proc.stdin.close()
        except BrokenPipeError:pass
        proc.wait(timeout=18)
        restored=not (dev/'driver').is_symlink() and param.read_bytes()==b'\n'
        emit(binding_restored=restored,synced=sync.read_text().strip(),helper_exit=proc.returncode)
        check(restored,'STOP. Check driver and firmware state before further work.')
        check(proc.returncode==0,'helper error')
    time.sleep(2);idle('after')
def main(mode):
    global panel,taint0,log
    os.umask(0o077)
    check(os.geteuid()!=0 and os.uname().release=='7.3.0-1-58-ARCH','run as a regular user on v10')
    lock=(Path('/run/user')/str(os.getuid())/'eyelinux-v10.lock').open('rb')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    panel=screen.read_text();taint0=taint.read_text();log=None
    check(int(taint0)==4 and (dev/'waiting_for_supplier').read_text().strip()=='0','kernel state changed')
    check(not (dev/'driver').is_symlink() and param.read_bytes()==b'\n','unexpected initial state')
    check(power.with_name('power1_label').read_text().strip()=='Total System Power','wrong sensor')
    check(sample()[2]<65,'let machine cool')
    root=pinned(here/'bind.py','8c78f0430bf696c9315f8598f1dff829b09b448b3d495e9897e0b1ee28bfaeb5')
    blob=pinned(fw,'585f0a54c47078cb1c8c5928d7937dbcb99391aab53cec8f712af30c15071d5f')
    pinned(drv/'v4l2_request_drv_video.so','5b510cc858ae61b91e3181dbf8cc481c75e23e38a7453d876f2ec8bbddf36999')
    pinned(here/'fixture.mp4','dd53c794a1926ea087ba65bc61f702a005dda8112078f69c952cdea243f6e601')
    ff(False,True)
    if mode=='--check':
        ff(False,False,3)
        print('Preflight only, no hardware changes.')
        return
    check(Path('/dev/dri/renderD128').is_char_device(),'render node unavailable')
    log=Path(tempfile.mkdtemp(dir=here,prefix='trial.'))/'summary.jsonl'
    print('Trial log',log,flush=True)
    for sig in (signal.SIGTERM,signal.SIGHUP):
        signal.signal(sig,signal.default_int_handler)
    emit(display=int(panel),initial_synced=sync.read_text().strip())
    try: trial(root,blob)
    except BaseException as e:
        emit(error=str(e)[:650] or type(e).__name__)
        raise
    emit(complete=True)
if __name__=='__main__':
    if sys.argv[1:] not in (['--check'],['--run']):sys.exit('choose --check or --run')
    main(sys.argv[1])
