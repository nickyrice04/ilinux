"""Publish a small optional launcher. No rc file, default policy or persistent unit."""
from pathlib import Path
import os,sys,stat,shutil,subprocess as sp,tempfile,json,hashlib,signal,time
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import deliver
from deliver import need,b
H=Path.home()
BIN=H/'.local/bin'
CHILD=r'''
import os,sys,json,signal
from pathlib import Path
base=Path('/sys/fs/cgroup'+Path('/proc/self/cgroup').read_text().strip().split('::',1)[1])
assert base.name.endswith('.scope') and base.parent.name=='app.slice'
assert int((base/'cpu.weight').read_text())==25
assert os.getpriority(os.PRIO_PROCESS,0)==10 and os.sched_getscheduler(0)==os.SCHED_OTHER
assert os.environ['LAB_TEXT']=='one $TWO' and sys.argv[2:]==['$HOME','--literal','','x y','*','line\n2']
assert os.environ['LAB_FOLDER']==os.getcwd() and sys.stdin.readline()=='line\n'
assert sorted(os.sched_getaffinity(0))==list(range(18))
if sys.argv[1]=='cancel':signal.signal(signal.SIGINT,lambda *_:sys.exit(130))
print(str(base),flush=True)
if sys.argv[1]=='cancel':signal.pause()
sys.exit(37)
'''
def validate(tool,path,meta):
    s=path.lstat()
    need(path.is_file()and not path.is_symlink()and s.st_nlink==1 and
        s.st_uid==1000 and stat.S_IMODE(s.st_mode)==0o700 and
        meta['name']==path.name=='eyelinux-'+tool and b.sha(path)==meta['digest'],'launcher changed')
def background(path,folder):
    initial=Path('/proc/self/cgroup').read_text()
    need(os.getpriority(os.PRIO_PROCESS,0)==0,'parent priority')
    env=dict(os.environ,LAB_TEXT='one $TWO',LAB_FOLDER=str(folder))
    for mode in ('exit','cancel'):
        cmd=[path,'--','/usr/bin/python3','-I','-B','-c',CHILD,mode,'$HOME','--literal','','x y','*','line\n2']
        p=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,text=True,env=env,cwd=folder,start_new_session=True)
        try:
            import select
            p.stdin.write('line\n')
            p.stdin.flush()
            need(select.select([p.stdout],[],[],7)[0],'test timed out')
            name=p.stdout.readline().strip()
            if not name:
                p.wait(timeout=4)
                raise RuntimeError('scope failed '+p.stderr.read()[-400:])
            need(name.startswith('/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/')and
                name.endswith('.scope'),'unexpected scope')
            if mode=='cancel':os.killpg(p.pid,signal.SIGINT)
            rc=p.wait(timeout=6)
            need(rc in ((130,-2)if mode=='cancel'else(37,))and not p.stdout.read()and
                 not p.stderr.read(),'status '+str(rc))
            for _ in range(60):
                if not os.path.exists(name):break
                time.sleep(.05)
            need(not os.path.exists(name),'lingering scope')
        finally:
            if p.poll()is None:
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                p.wait(timeout=5)
            for f in (p.stdin,p.stdout,p.stderr):f.close()
    need(Path('/proc/self/cgroup').read_text()==initial and os.getpriority(os.PRIO_PROCESS,0)==0,'parent changed')
    return dict(inputs='args, directory, env, pipe',scope='app.slice',weight=25,nice=10,
                inherited_cpus=18,exit=37,interrupt=True,reaped=True)
def command(operation,tool):
    os.umask(0o077)
    tests={'background':background}
    need(tool in tests and operation in ('test','install','verify','remove')and
        os.getuid()==os.geteuid()==1000 and deliver.safe(BIN),'arguments')
    local=D/('eyelinux-'+tool)
    target=BIN/local.name
    record=deliver.B/('receipt-'+tool+'.json')
    if operation in ('verify','remove'):
        meta=b.read(record)
        validate(tool,target,meta)
        if operation=='remove':
            target.unlink()
            record.unlink()
        print(tool,operation,'verified')
        return
    with tempfile.TemporaryDirectory(dir=deliver.B)as t:
        folder=Path(t)
        tmp=folder/local.name
        digest=b.sha(local)
        deliver.file(tmp,local,0o700)
        meta=dict(name=local.name,digest=digest)
        validate(tool,tmp,meta)
        meta['smoke']=tests[tool](tmp,folder)
        if operation=='install':
            need(not shutil.which(local.name) and not os.path.lexists(record)and not os.path.lexists(target),'already present')
            deliver.file(target,tmp,0o700)
            try:
                validate(tool,target,meta)
                need(tests[tool](target,folder)==meta['smoke'],'verification')
                with record.open('x')as f:json.dump(meta,f,indent=2)
            except BaseException:
                validate(tool,target,meta)
                target.unlink()
                raise
    print(tool,operation,'passed',meta['smoke'])
if __name__=='__main__':command(*sys.argv[1:])
