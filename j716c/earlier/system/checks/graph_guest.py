"""Synthetic sound guest. Only a fixed device-free test can run inside these namespaces."""
import json, os, resource, signal, subprocess as sp, sys, time
from hashlib import sha256
from pathlib import Path
sys.path.insert(0,'/')
from guest import emit,ready,check,spec

args=spec()
t0=ready()
os.nice(19)
os.sched_setaffinity(0,[4])
for r in (resource.RLIMIT_RTPRIO,resource.RLIMIT_NICE,resource.RLIMIT_CORE):
    resource.setrlimit(r,(0,0))
resource.setrlimit(resource.RLIMIT_FSIZE,(8<<20,8<<20))
check(os.nice(0)==19 and Path('/etc/passwd').read_text().startswith('test:x:1000:'))
for k,mb in [('home',8),('run',8),('sys',1),('dev/shm',8),('tmp',32),('output',96)]:
    v=os.statvfs('/'+k)
    check(0<v.f_blocks*v.f_frsize<=mb<<20)
check(not any(Path(x).exists() for x in ('/run/dbus','/run/udev','/dev/snd','/dev/dri','/sys/class','/home/omarchy')))
for k,pin in args['pins'].items():
    p=Path('/opt')/k
    check(p.stat().st_size<=524288 and sha256(p.read_bytes()).hexdigest()==pin)
root=Path('/output/summit/sound/tool')
root.mkdir(parents=True)
for k in ('appaudio.py','test_appaudio.py'):
    (root/k).write_bytes((Path('/opt')/k).read_bytes())
if 'launch.diff' in args['pins']:
    result=sp.run(['patch','--fuzz=0','--batch','--forward','--no-backup-if-mismatch','-s','-p1','-i','/opt/launch.diff'],
                  cwd='/output',stdin=sp.DEVNULL,capture_output=True,timeout=1)
    check(result.returncode==0)
check(root.samefile('/tool'))
env={'PATH':'/usr/bin','HOME':'/home/test','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','XDG_RUNTIME_DIR':'/run/user',
    'PIPEWIRE_RUNTIME_DIR':'/run/user','XDG_CONFIG_HOME':'/home/test/.config',
    'XDG_DATA_HOME':'/home/test/.local/share','XDG_CACHE_HOME':'/home/test/.cache',
    'XDG_STATE_HOME':'/home/test/.local/state','GIO_USE_VFS':'local',
    'PULSE_SERVER':'unix:/run/user/pulse/native','MALLOC_ARENA_MAX':'2'}
case=args['case']
if case.startswith('pulse'):
    # libpulse may size a memfd at 64 MiB before the connection. Keep the
    # file ceiling and use the regular socket transport in this lab instead.
    cfg=Path('/output/pulse-client.conf')
    cfg.write_text('autospawn = no\nenable-shm = no\nshm-size-bytes = 2097152\n')
    env['PULSE_CLIENTCONFIG']=str(cfg)
steps=[]
r={}
code=-1
try:
    out=Path('/output/results')
    err=Path('/output/log')
    with out.open('xb') as a,err.open('xb') as b:
        code=sp.run(['dbus-run-session','--','/usr/bin/python3','-IBSu','/opt/routes.py',case],
                    stdout=a,stderr=b,stdin=sp.DEVNULL,env=env,cwd='/home/test',timeout=15.3).returncode
    check(out.stat().st_size<=65536 and err.stat().st_size<=65536)
    if code:steps.append(err.read_text(errors='replace')[-700:])
    else:r=json.loads(out.read_bytes())
except Exception as err:
    steps.append(type(err).__name__)
emit('result',ok=code==0 and r.get('ok') is True,scenario=case,seconds=time.monotonic()-t0,
     digest=sha256((root/'appaudio.py').read_bytes()).hexdigest(),sample=r,checks=steps or r.get('checks',{}))
