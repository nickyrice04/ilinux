"""Only loaded as /case.py in the private CPU lab."""
import hashlib,json,os,resource,subprocess as sp,sys,tempfile,time
from pathlib import Path
sys.path[:0]=['/','/opt']
from guest import check,ready,emit,spec

WORK=Path('/work')
TC=WORK/'lean-4.35.0-linux_aarch64'
LEAN=str(TC/'bin/lean')
REF='c8f0f8a3920e839718b1343e6781fd80a3e9b1024fbcd7078eb30f54e806b028'
def sha(p):
    check(p.is_file() and not p.is_symlink())
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def run(argv,timeout=35):
    before=time.monotonic()
    with tempfile.TemporaryFile(dir='/tmp') as log:
        proc=sp.run(argv,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT,timeout=timeout,env={
            'LEAN_PATH':str(WORK),'LEAN_NUM_THREADS':'2','PATH':'/usr/bin','LC_ALL':'C',
            'HOME':'/tmp','TZ':'UTC'})
        size=log.tell()
        check(size<1<<20)
        log.seek(0)
        return dict(rc=proc.returncode,ms=round((time.monotonic()-before)*1000,2),
                    size=size,log=log.read(1400).decode('utf-8','replace').strip())
def bootstrap(order):
    p=Path('/opt/archive')
    check(sha(p)==REF)
    root=TC.name+'/'
    # No proof collection, LLVM, C compiler or editor modules.
    pick=['bin/lean','lib/lean/*.so','lib/lean/Init.*','lib/lean/Init','LICENSE','LICENSES']
    result=run(['/usr/bin/tar','--zstd','-xf',str(p),'--no-same-owner','--no-same-permissions',
                '--exclude=*.ilean','--exclude=*.a','--wildcards']+[root+x for x in pick])
    details={'archive':REF,'unpack':result,'modules':len(order)}
    if result['rc']!=0:return False,details
    for name,pin in order.items():
        src=Path('/opt/vendor')/name
        check(sha(src)==pin)
        dst=WORK/name
        dst.parent.mkdir(exist_ok=True,parents=True)
        if not dst.exists():
            with dst.open('xb') as f:f.write(src.read_bytes())
        check(sha(dst)==pin)
    details['version']=v=run([LEAN,'--version'])
    return v['rc']==0 and '4.35.0' in v['log'],details

def build(order,begin):
    rows=[]
    done=0
    for name,pin in order.items():
        src=Path(name)
        check(sha(src)==pin)
        obj=src.with_suffix('.olean')
        stamp=src.with_suffix('.done')
        if stamp.exists():
            row=json.loads(stamp.read_bytes())
            check(row['source']==pin and row['olean']==sha(obj))
            done+=1
            continue
        if time.monotonic()-begin>34:break
        result=run([LEAN,'-j2','-DwarningAsError=true','-o',str(obj),name],timeout=30)
        if result['rc']!=0:return False,dict(done=done,rows=rows,failed=name,detail=result)
        row=dict(source=pin,olean=sha(obj),ms=result['ms'])
        with stamp.open('x') as f:json.dump(row,f)
        rows.append(dict(name=name,**row))
        done+=1
    return True,dict(done=done,complete=(done==len(order)),rows=rows)

if __name__=='__main__':
    cfg=spec()
    start=ready()
    check(not Path('/dev/accel').exists() and Path.cwd()==WORK)
    os.umask(0o077)
    os.sched_setaffinity(0,{0,1})
    os.nice(19)
    order=json.loads(Path('/opt/sources.json').read_text())
    phase=cfg['phase']
    if phase=='bootstrap':ok,d=bootstrap(order)
    elif phase=='build':ok,d=build(order,start)
    elif phase.startswith('go-'):
        import go_check
        ok,d=go_check.exercise(phase,LEAN,sha)
    elif phase=='attention':
        import attention
        ok,d=attention.exercise(LEAN,run)
    elif phase=='smoke':
        import example
        ok,d=example.exercise(LEAN,run)
    else:raise ValueError(phase)
    emit('result',start=start,elapsed=time.monotonic()-start,ok=ok,**d)
