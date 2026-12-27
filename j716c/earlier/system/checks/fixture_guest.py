"""Private compiler and logic fixture. Never supplied through untrusted requests."""
from pathlib import Path
import hashlib,json,os,re,resource,runpy,signal,subprocess as sp,sys,time
sys.path.insert(0,'/')
from guest import ready,spec,emit
def require(value,msg='check'):
    if not value:raise RuntimeError(msg)
args=spec()
t0=ready()
os.nice(19)
os.sched_setaffinity(0,{4})
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
resource.setrlimit(resource.RLIMIT_FSIZE,(8<<20,8<<20))
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',QSG_RHI_BACKEND='software',
                  QML_DISABLE_DISK_CACHE='1',LIBGL_ALWAYS_SOFTWARE='1',XDG_RUNTIME_DIR='/tmp/space',
                  GIO_USE_VFS='local',LANG='C.UTF-8',LC_ALL='C.UTF-8',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
Path('/tmp/space').mkdir(mode=0o700)
require(Path.cwd()==Path('/output') and os.nice(0)==19 and os.sched_getaffinity(0)=={4})
require(not any(Path(x).exists() for x in ('/home/omarchy','/run/user','/dev/dri','/dev/snd','/sys/class','/run/dbus')))
require(os.statvfs('.').f_blocks*os.statvfs('.').f_frsize<=96<<20)
def sha(b):return hashlib.sha256(b).hexdigest()
def limited(p,cap=2<<20):
    p=Path(p)
    require(p.is_file() and p.stat().st_size<=cap,'oversized '+p.name)
    with p.open('rb') as f:b=f.read(cap+1)
    require(len(b)<=cap,'limit')
    return b
steps=[]
def call(command,*,cwd=None,ok=(0,),env=None,limit=14,cap=131072,keep=350):
    require(len(steps)<160 and 0<cap<=2<<20,'call limit')
    remain=16.8-(time.monotonic()-t0)
    require(remain>.12,'insufficient remaining time')
    t=time.monotonic()
    log=Path('/tmp')/('step%03d.log'%len(steps))
    with log.open('xb') as f:
        p=sp.Popen(command,cwd=cwd,stdin=sp.DEVNULL,env=env,stdout=f,stderr=sp.STDOUT,start_new_session=True)
        timed=False
        try:p.wait(min(limit,remain))
        except sp.TimeoutExpired:
            timed=True
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            p.wait(.3)
    b=limited(log,cap)
    log.unlink()
    text=b.decode('utf-8','replace')
    steps.append(dict(cmd=Path(command[0]).name,ms=round((time.monotonic()-t)*1000,2),rc=p.returncode,
                      timeout=timed,length=len(b),sha=sha(b),tail=text[-min(keep,1000):] if keep else ''))
    require(not timed and p.returncode in ok,steps[-1]['cmd']+' '+str(p.returncode)+' '+text[-1550:])
    return text
result=dict(label=args['label'],steps=steps,ok=False)
try:
    for k,h in args['inputs'].items():require(sha(limited(Path('/opt')/k))==h,'pin '+k)
    m=runpy.run_path('/opt/program',run_name='isolated_case')
    data=m['run'](args['label'],args['info'],require,call,limited)
    require(isinstance(data,dict) and data and len(json.dumps(data,allow_nan=False))<=165000,'result size')
    result.update(ok=True,data=data)
except Exception as e:
    import traceback
    result.update(error=(type(e).__name__+' '+str(e))[-1980:],traceback=traceback.format_exc(limit=4)[-2400:])
result['duration']=time.monotonic()-t0
emit('result',**result)
