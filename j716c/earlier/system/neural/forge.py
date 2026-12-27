"""Fixed offline operations for Vane. No arbitrary arguments reach the program."""
from pathlib import Path
import hashlib,json,os,resource,secrets,signal,stat,subprocess as sp,sys,tempfile,time
HERE=Path(__file__).resolve().parent
LAB=HERE.parent/'lab'
sys.path.insert(0,str(LAB))
from guard import Stop,lease,Monitor,need,USERCG,limits
from runner import Scope,box,Job,retire
from enter import cap
ANE=HERE.parents[1]/'ane'
VANE=ANE/'upstream/vane'
LEAN=ANE/'dl/lean/lean-4.35.0-linux_aarch64.tar.zst'
PARENT=Path('/home/omarchy/eyelinux/build/astra-lab')
SCRATCH=PARENT/'vane-cpu-26B123'
LOG=HERE/'evidence'
SHA='f5eba5db076ec58986250dabe2fd2e606942c3b6'
JOIN=('go-join','go-basejoin')
NEON=('go-neon','go-tune','go-pure','go-join')
GO=('go-stock','go-delta','go-stage','go-bench','go-fast','go-scan','go-basejoin',*NEON)
BASE_INPUTS={'bootstrap','build','smoke','attention',*GO}
def extras(phase):
    if phase in GO:
        files=['go_check.py','go_sources.json']
        if phase not in ('go-stock','go-basejoin'):files+=['delta.patch','prefix_test.go']
        if phase in ('go-stage','go-bench'):files+=['rows_test.go']
        if phase in NEON:files+=['neon.patch','group_test.go','lanes_arm64_test.go']
        if phase in ('go-fast','go-scan',*NEON):
            files+=['contiguous.patch','scan.patch','commit_test.go','scan_test.go']
        f=[(HERE/'runtime'/k,'/opt/'+k) for k in files]
        if phase in JOIN:f+=example_files()+[(HERE/'attention.py','/opt/attention.py'),(HERE/'runtime/attention_test.go','/opt/attention_test.go')]
        return f
    if phase=='attention':return example_files()+[(HERE/'attention.py','/opt/attention.py')]
    return example_files() if phase=='smoke' else []
def owned(p):
    need(p.resolve()==p and p.is_dir() and p.stat().st_uid==os.getuid() and
         not p.stat().st_mode&0o022,'work directory identity')
def tree():
    owned(PARENT)
    need(os.statvfs(PARENT).f_bavail*os.statvfs(PARENT).f_frsize>10<<30,'storage low')
    if not SCRATCH.exists():
        SCRATCH.mkdir(mode=0o700)
        (SCRATCH/'owner.sha').write_text(SHA+'\n')
    owned(SCRATCH)
    mark=SCRATCH/'owner.sha'
    need(not mark.is_symlink() and stat.S_ISREG(mark.stat().st_mode) and mark.stat().st_size==41
         and mark.read_text()==SHA+'\n' and not SCRATCH.stat().st_mode&0o077,'work directory stamp')
    return SCRATCH
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class Single(Scope):
    def __init__(self,tmp,key,phase,wd):
        self.inode=self.proc=None
        self.slice=key+'.slice'
        self.unit=key+'a.scope'
        self.cg=USERCG/self.slice/self.unit
        self.expected=limits(4096,30,64)
        need(not self.cg.exists(),'scope exists')
        paths=[(HERE/'sources.json','/opt/sources.json')]
        if phase=='bootstrap':paths+=[(LEAN,'/opt/archive'),(VANE/'Vane','/opt/vendor/Vane'),(VANE/'Main.lean','/opt/vendor/Main.lean')]
        paths.extend(extras(phase))
        if phase in GO:
            paths.append((ANE/'toolchains/go','/opt/go'))
            paths.extend((VANE/k,'/opt/vendor/'+k)
                         for k in ('cmd','internal','pkg','tests/models','go.mod','LICENSE'))
        self.spec=tmp/'spec.json'
        self.spec.write_text(json.dumps(dict(phase=phase)))
        payload=box(Job(HERE/'guest.py',{},mounts=paths,cwd='/work'),self.spec)
        payload[payload.index('--chdir'):payload.index('--chdir')]=['--bind',str(wd),'/work']
        self.out=tempfile.TemporaryFile(dir=tmp)
        self.err=tempfile.TemporaryFile(dir=tmp)
        options=dict(MemoryHigh='3072M',MemoryMax='4096M',MemorySwapMax='0',TasksMax='64',CPUWeight='30',
                     RuntimeMaxSec='78s',TimeoutStopSec='2s',OOMPolicy='kill')
        args=['/usr/bin/systemd-run','--user','--quiet','--scope','--collect','--unit='+self.unit,
              '--slice='+self.slice]+sum((['-p',k+'='+v] for k,v in options.items()),[])+[
              '--','/usr/bin/python3','-IBS',str(HERE/'enter.py'),self.unit,self.slice,*payload]
        self.proc=sp.Popen(args,stdin=sp.PIPE,stdout=self.out,stderr=self.err,close_fds=True,start_new_session=True)
def example_files():
    return [(HERE/'example.py','/opt/example.py')]
def go(phase):
    need(phase in BASE_INPUTS,'unsupported phase')
    os.umask(0o077)
    cap(resource.RLIMIT_CORE,0)
    cap(resource.RLIMIT_AS,16<<30)
    cap(resource.RLIMIT_FSIZE,256<<20)
    cap(resource.RLIMIT_CPU,60)
    def interrupted(*args):
        for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):signal.signal(sig,signal.SIG_IGN)
        raise Stop('interrupted')
    for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):signal.signal(sig,interrupted)
    LOG.mkdir(exist_ok=True)
    key='eye'+secrets.token_hex(8)
    start=time.monotonic()
    out=LOG/(time.strftime('%Y%m%d-%H%M%S-')+phase+'-'+key[-5:]+'.json')
    rec=dict(phase=phase,epoch=time.time(),vane=SHA,code={p.name:digest(p) for p in
             [HERE/'forge.py',HERE/'enter.py',HERE/'guest.py',HERE/'sources.json']+
             [src for src,dst in extras(phase)]})
    with lease(), tempfile.TemporaryDirectory(dir=HERE,prefix='compiler-') as name:
        m=Monitor()
        m.sample(True)
        wd=tree()
        need(not (USERCG/(key+'.slice')).exists(),'slice exists')
        runner=Single(Path(name),key,phase,wd)
        identity=None
        try:
            while not (runner.setup() and runner.read('ready')):
                need(time.monotonic()<start+3,'no readiness')
                if runner.inode and not identity:identity=runner.cg.parent.stat().st_ino
                if time.monotonic()-m.origin-m.rows[-1]['t']>.1:m.sample()
                time.sleep(.005)
            identity=runner.cg.parent.stat().st_ino
            m.sample(True)
            tick=time.monotonic()+.2
            runner.send(f'{tick:.9f}\n'.encode())
            runner.proc.stdin.close()
            while runner.proc.poll() is None:
                now=time.monotonic()
                need(now<tick+68,'wall')
                m.sample()
                runner.live()
                time.sleep(max(.005,.12-(time.monotonic()-now)))
            rec['job']=runner.result()
        except BaseException as ex:
            rec['stop']=type(ex).__name__+' '+str(ex)[:160]
            rec['err']=os.pread(runner.err.fileno(),1024,0).decode('utf8','replace')
            print(rec['err'][-800:],file=sys.stderr)
            raise
        finally:
            try:
                runner.close()
                if identity:retire(runner.slice,identity)
                rec['retired']=True
            finally:
                rec.update(seconds=time.monotonic()-start,max_die=max(max(x['die'],x['soc']) for x in m.rows),
                           min_mib=min(x['mi'] for x in m.rows),profile=m.profile,ac=all(x['ac'] for x in m.rows))
                with out.open('x') as f:json.dump(rec,f,indent=1)
                print(out.name)
    row=rec['job']['result']
    print(json.dumps(row)[:800],round(rec['job']['finished']['usage']['memory.peak']/2**20),'MiB')
    need(row['ok'],'phase failed')
if __name__=='__main__':
    need(len(sys.argv)==3 and sys.argv[1]=='--cpu-only','Use --cpu-only PHASE')
    go(sys.argv[2])
