"""A disposable synthetic installation. Real verifier functions, tiny made-up files, no processes.

Taken verbatim from the project and run in this interpreter: the runtime check in
dsh-launch.py, extra.py, local_files.py, pack.read, status-update.current,
dsh-install.check, and release.py's activation, release, check_cli and verify.
Synthetic: every file they look at, the launcher and client around those
functions, and the DSH part of eyelinux-status.
"""
import ast,contextlib,hashlib,importlib,io,json,os,shutil,subprocess,sys,types
from pathlib import Path
from unittest import mock
import compose
PROJECT=compose.PROJECT
QWEN='Qwen4 deployment'
FAILED=QWEN+' — ai/release.py verify'
TRIPPED=[]
HIDDEN=('/proc/','/sys/','/dev/shm','/run/',str(Path.home()/'.local')+'/')
def guard(event,args):
    """Record and refuse any process, and any open of a live path."""
    bad=event in ('subprocess.Popen','os.system','os.exec','os.posix_spawn','os.fork','os.forkpty','socket.connect')
    if event=='open' and isinstance(args[0],(str,bytes)):bad=os.fsdecode(args[0]).startswith(HIDDEN)
    if bad:
        TRIPPED.append((event,str(args[0])));raise AssertionError('refused '+event)
sys.addaudithook(guard)

def text(name):return (PROJECT/name).read_bytes().decode()
def functions(name,*wanted):
    body=text(name)
    found={n.name:ast.get_source_segment(body,n) for n in ast.parse(body).body if isinstance(n,ast.FunctionDef)}
    return '\n'.join(found[w] for w in wanted)+'\n'
def label():
    for node in ast.parse(text('parity/src/status.py')).body:
        if isinstance(node,ast.Assign) and node.targets[0].id=='APPS':return ast.literal_eval(node.value)['dsh'][1]
DSH=label()
def digest(b):return hashlib.sha256(b).hexdigest()
def space(code,file='synthetic',**names):
    module=types.ModuleType('part');module.__file__=file;module.__dict__.update(names)
    exec(compile(code,file,'exec'),module.__dict__)
    return module

PROGRAM='''#!/usr/bin/python3 -IB
import contextlib,hashlib,json,os,stat,sys
from pathlib import Path
BASE=Path({base!r});BOOK=Path({book!r});PIN={pin!r};RELEASE=Path({release!r});EXTRA={extra!r}
{functions}
def main():
    # {title}
    integrity(sys.argv[1:]==['--check'])
    if EXTRA:check_extra()
    if {broken!r}:raise ValueError('own check')
    if '--status' in sys.argv:print(json.dumps(dict(desktop='fixture',models=[])))
    return 0
if __name__=='__main__':raise SystemExit(main())
'''
RELEASE='''from audit_links import files,tx,desktop,pack,sp
from pathlib import Path
import json,os,re,stat
HERE=Path(__file__).resolve().parent
digest,need,read=pack.digest,pack.need,pack.read
LAUNCHER,CLIENT,DIST='eyelinux-dsh','eyelinux-qwen4',HERE/'dist'
BASE=HERE/'baseline';PRE={pre!r};KEY='qwen4';APP='bin/'+LAUNCHER;COMMAND='bin/'+CLIENT
DSH=files.ref('dsh');RECORD=HERE/'activation'
{functions}
if __name__=='__main__':files.user();verify()
'''

class World:
    def __init__(self,root,edit=None,sizes=(4096,0,70000,300)):
        self.home=root/'home';self.project=self.home/'Projects/eyelinux';self.local=self.home/'.local'
        self.ai=self.project/'summit/ai';self.runtime=self.project/'parity/bin/runtime'
        self.book=self.local/'share/eyelinux/parity-dsh/files.json'
        self.dsh,self.chat=self.local/'bin/eyelinux-dsh',self.local/'bin/eyelinux-qwen4'
        self.cache=root/'cache';self.cache.mkdir(mode=0o700)
        self.reads={}
        shared=functions('parity/src/dsh-launch.py','sha','validate_runtime','integrity')
        self.functions=compose.swap(shared,"Path('/run/user')/str(os.getuid())",f'Path({str(self.cache)!r})')+\
            text('summit/ai/extra.py')
        self.sp=types.ModuleType('subprocess')
        for name in ('DEVNULL','PIPE','SubprocessError','TimeoutExpired','CalledProcessError'):
            setattr(self.sp,name,getattr(subprocess,name))
        self.sp.run,self.sp.check_output=self.run,lambda argv,**k:self.run(argv,check=True,**k).stdout
        files=space(compose.swap(text('parity/src/local_files.py'),"BASE=Path.home()/'.local'",f'BASE=Path({str(self.local)!r})'),
                    str(self.project/'parity/src/local_files.py'))
        pack=space('import hashlib,stat\n'+functions('summit/ai/pack.py','need','digest','read'),PARENT='',CHILD='child')
        tx=space('import stat\n'+functions('parity/src/status-update.py','current'),need=files.need)
        desktop=space(functions('parity/src/dsh-install.py','check'),files=files,sp=self.sp,json=json,Path=Path,
            COMMAND=self.dsh,ENTRY='share/applications/eyelinux-dsh.desktop',
            app=types.SimpleNamespace(VERSION='fixture'),loc=types.SimpleNamespace(defaults=lambda:[]))
        self.links=types.SimpleNamespace(files=files,tx=tx,desktop=desktop,pack=pack,sp=self.sp)
        for i,size in enumerate(sizes):self.put(self.runtime/f'{i}.bin',(digest(str(i).encode()).encode()*2048)[:size],0o600)
        self.install(edit)
        self.activate(self.release('q4-fixture0'))
    def put(self,path,data,mode):
        """Replace a file, as the project's own updates do."""
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        folder=path.parent.stat().st_mode&0o777
        path.parent.chmod(0o700)
        new=path.with_name(path.name+'.new')
        new.write_bytes(data if isinstance(data,bytes) else data.encode());new.chmod(mode)
        os.replace(new,path);path.parent.chmod(folder)
    def program(self,title,extra,release,broken=False):
        return PROGRAM.format(base=str(self.project/'parity'),book=str(self.book.parent),pin=self.pin,title=title,
            release=str(release),extra=extra,broken=broken,functions=self.functions).encode()
    def install(self,edit=None):
        """The original DSH: manifest, launcher, entry, receipt and the baseline that release.py pins."""
        rows={}
        for p in sorted(self.runtime.glob('*.bin')):
            s=p.stat();rows[str(p)]=[s.st_dev,s.st_ino,s.st_ctime_ns,s.st_size,digest(p.read_bytes())]
        if edit:edit(rows)
        book=json.dumps(rows).encode();self.pin=digest(book)
        entry=self.local/'share/applications/eyelinux-dsh.desktop'
        launcher=self.program('original DSH',{},self.ai)
        self.put(self.book,book,0o400);self.put(entry,'[Desktop Entry]\n',0o600)
        receipt=(json.dumps({'bin/eyelinux-dsh':dict(sha256=digest(launcher),mode=0o500),
            'share/applications/eyelinux-dsh.desktop':dict(sha256=digest(entry.read_bytes()),mode=0o600),
            'share/eyelinux/parity-dsh/files.json':dict(sha256=self.pin,mode=0o400)},indent=2)+'\n').encode()
        self.original={self.dsh:(launcher,0o500),self.links.files.ref('dsh'):(receipt,0o600)}
        self.put(self.ai/'baseline/eyelinux-dsh',launcher,0o400);self.put(self.ai/'baseline/dsh.json',receipt,0o400)
        (self.ai/'baseline').chmod(0o500)
        self.links.pack.PARENT=digest(launcher)
        self.put(self.ai/'release.py',RELEASE.format(pre=digest(receipt),functions=functions('summit/ai/release.py',
            'encoded','private','release','new_receipt','activation','check_cli','verify')),0o600)
    def release(self,name,broken=False,client=lambda b:b,desktop=True):
        """Stage one release and return the six files that activate it, in switch.py's order."""
        d=self.ai/'dist'/name;worker=b'# '+name.encode()
        extra={'worker.py':(len(worker),0o400,digest(worker))}
        rows={'worker.py':(worker,0o400),'eyelinux-dsh':(self.program('DSH '+name,extra,d,broken),0o500),
              'eyelinux-qwen4':(client(self.program('client '+name,extra,d)),0o500)}
        meta=json.dumps(dict(base=self.links.pack.PARENT,child='child',
                             files={k:(len(b),m,digest(b)) for k,(b,m) in rows.items()})).encode()
        for key,(b,m) in rows.items():self.put(d/key,b,m)
        self.put(d/'release.json',meta,0o400);d.chmod(0o500);d.parent.chmod(0o700)
        launcher,chat=rows['eyelinux-dsh'][0],rows['eyelinux-qwen4'][0]
        table=json.loads(self.original[self.links.files.ref('dsh')][0])
        table['bin/eyelinux-dsh']['sha256']=digest(launcher)
        receipt=(json.dumps(table,indent=2)+'\n').encode()
        record=dict(name=name,meta=digest(meta),desktop=desktop,command=digest(chat),launcher=digest(launcher),receipt=digest(receipt))
        installed={self.dsh:(launcher,0o500),self.links.files.ref('dsh'):(receipt,0o600)} if desktop else self.original
        return {self.chat:(chat,0o500),self.links.files.ref('qwen4'):
                    (json.dumps({'bin/eyelinux-qwen4':dict(sha256=digest(chat),mode=0o500)}),0o600),**installed,
                self.ai/'activation/eyelinux-dsh':(launcher,0o400),self.ai/'activation/record.json':(json.dumps(record),0o400)}
    def activate(self,image,only=None):
        for path,(data,mode) in image.items():
            if only is None or path in only:self.put(path,data,mode)
        (self.ai/'activation').chmod(0o500)

    # Processes are replaced by running the same source here.
    def run(self,argv,*,check=False,**_):
        argv=[str(a) for a in argv]
        if argv[0]=='/usr/bin/desktop-file-validate':code,out=0,''
        elif argv[0]==str(self.local/'bin/eyelinux-status'):code,out=self.status('--verify' in argv)
        elif '-c' in argv:i=argv.index('-c');code,out=self.execute(argv[i+1],'-c',argv[i+1:])
        else:
            argv=argv[2:] if argv[0]=='/usr/bin/python3' else argv
            code,out=self.execute(Path(argv[0]).read_bytes(),argv[0],argv)
        if check and code:raise subprocess.CalledProcessError(code,argv)
        return subprocess.CompletedProcess(argv,code,out,'')
    def execute(self,code,file,argv):
        out=io.StringIO();paths=list(sys.path);importlib.invalidate_caches()
        module=types.ModuleType('__main__');module.__file__=file
        # Each real process has its own modules. release_once.py replaces desktop.check in its own.
        links=types.SimpleNamespace(**vars(self.links));links.desktop=types.SimpleNamespace(check=self.links.desktop.check)
        try:
            with mock.patch.object(sys,'argv',argv),mock.patch.dict(sys.modules,subprocess=self.sp,audit_links=links), \
                 contextlib.redirect_stdout(out),contextlib.redirect_stderr(io.StringIO()):
                sys.modules.pop('release',None)
                exec(compile(code,file,'exec'),module.__dict__)
            return 0,out.getvalue()
        except SystemExit as e:return e.code if type(e.code) is int else int(e.code is not None),out.getvalue()
        except Exception:return 1,out.getvalue()
        finally:sys.path[:]=paths
    def status(self,full):
        """status.py's DSH rows: inspect the receipt, then run dsh-install.py verify."""
        good,bad=['fixture'],[]
        if full:
            try:self.links.files.inspect('dsh')
            except (OSError,KeyError,TypeError,ValueError,RuntimeError):bad.append('File check · dsh')
            else:
                try:
                    with contextlib.redirect_stdout(io.StringIO()):self.links.desktop.check()
                    good.append(DSH)
                except Exception:bad.append(DSH)
        return int(bool(bad)),json.dumps(dict(kernel='test',full=full,verified=good,failures=bad,notes=[]))

    def check(self,variant,desktop_first,between=None):
        """verify_all() for the Qwen4 row. between() runs after the first of the two jobs."""
        source,wrapper=variant
        health=load(source,self.home);health.sp=self.sp
        health.ThreadPoolExecutor=Ordered(desktop_first,between and (lambda:between(self)))
        self.put(self.local/'bin/eyelinux-status','',0o500)
        if wrapper:self.put(self.ai/'release_once.py',wrapper,0o600)
        real=hashlib.file_digest
        def count(f,kind):
            if f.name.startswith(str(self.runtime)):self.reads[f.name]=self.reads.get(f.name,0)+1
            return real(f,kind)
        with mock.patch.object(hashlib,'file_digest',count):
            info=health.verify_all([(QWEN,'ai/release.py',('verify',))])
        return types.SimpleNamespace(dsh=DSH in info['verified'],qwen=QWEN in info['verified'],failures=info['failures'],
                                     passes=max(self.reads.values(),default=0))

def load(source,home):
    module=types.ModuleType('health')
    exec(compile(compose.swap(source,'HOME=Path.home()\n',f'HOME=Path({str(home)!r})\n'),'health.py','exec'),module.__dict__)
    return module

class Ordered:
    """The pool's jobs, one at a time in a chosen order, so a change can land between two known steps."""
    def __init__(self,desktop_first,between):self.first,self.between,self.jobs=desktop_first,between,[]
    def __call__(self,max_workers,thread_name_prefix):assert max_workers==3;return self
    def __enter__(self):return self
    def __exit__(self,*_):self.drain()
    def submit(self,fn,*args):
        job=types.SimpleNamespace(value=None,error=None)
        def work():
            try:job.value=fn(*args)
            except Exception as e:job.error=e
        def result():
            self.drain()
            if job.error:raise job.error
            return job.value
        job.result=result;self.jobs.append(work);return job
    def drain(self):
        jobs,self.jobs=self.jobs,[]
        if len(jobs)>1 and not self.first:jobs.reverse()
        for i,work in enumerate(jobs):
            work()
            if self.between and not i:hook,self.between=self.between,None;hook()

def clean(root):
    for base,dirs,_ in os.walk(root):
        for d in dirs:
            if not os.path.islink(os.path.join(base,d)):os.chmod(os.path.join(base,d),0o700)
    shutil.rmtree(root)
