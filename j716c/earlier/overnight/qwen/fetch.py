"""Resume only the 22 pinned data objects from the Mac's exact public repository.

No model code or credentials, no cache purges, no third-party downloads.
"""
import concurrent.futures, datetime, fcntl, json, os, re, shutil, signal
from pathlib import Path
import subprocess as sp
import sys, threading, time
ROOT=Path.home()/'eyelinux'
sys.path.insert(0,str(ROOT/'benchmarks/eyelinux/qwen4'))
from checkpoint import MANIFEST as M,check_file,inspect
BASE=ROOT/'build/night/hf'
DIR=BASE/'weights'
TARGET=ROOT/'build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp'
REV='a6ecad024f2202ba0f0969d5f98d2e4498494619'
URL=f'https://huggingface.co/mlx-community/Qwen4-35B-A3B-oQ8e-mtp/resolve/{REV}/'
DEADLINE=datetime.datetime(2026,12,13,14,40,tzinfo=datetime.timezone.utc).timestamp()
aborted=threading.Event()
_previous_errors=None
_slow_until=0.

def backoff():
    global _slow_until
    _slow_until=time.monotonic()+240

def transfer_settings():
    # Never change or scan the network. Re-evaluate for each bounded range so
    # roaming onto the crowded lower band limits duty cycle as well as rate.
    global _previous_errors
    try:
        errors=int(Path('/sys/class/net/wlp1s0f0/statistics/tx_errors').read_text())
        if _previous_errors is not None and errors-_previous_errors>=3:
            backoff()
        _previous_errors=errors
        if time.monotonic()<_slow_until:return 32<<20,'4000K','52',2.5
        resp=sp.check_output(['/usr/bin/iw','dev','wlp1s0f0','link'],timeout=2,stderr=sp.DEVNULL)
        freq=re.search(rb'\bfreq:\s*(\d+)',resp)
        speed=re.search(rb'rx bitrate:\s*(\d+)',resp)
        if freq and int(freq[1])>=4900:
            return 64<<20,'9000K','85',.22
        if speed and int(speed[1])>=110:
            return 56<<20,'6650K','66',.9
    except (ValueError,OSError,sp.SubprocessError):
        pass
    return 32<<20,'4400K','52',2.5

def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def safe():
    require(not aborted.is_set() and time.time()<DEADLINE,'transfer ended')
    t=json.loads(Path('/run/ilinux-cpu/thermal.json').read_text())
    require(-1<time.time()-t['t']<5 and 0<t['die_c']<80 and t['requested_khz']==2100000 and
            len(t['fans_rpm'])==2 and t['fan_assist']['status'] in ('engaged','idle'),'temperature or thermal manager')
    require(Path('/sys/class/power_supply/macsmc-ac/online').read_text().strip()=='1','AC required')
    require(shutil.disk_usage(BASE).free>(32<<30),'free space reserve')
    return t['die_c']
def log(*args):print(time.strftime('%H:%M:%S'),*args,flush=True)
def part(name,spec):
    safe()
    n=spec['bytes']
    path=DIR/name
    if path.exists():
        check_file(path,spec)
        return
    tmp=BASE/(name+'.part')
    if name=='model-00001-of-00013.safetensors' and not tmp.exists() and (BASE/'first.part').is_file():
        first=BASE/'first.part'
        require(first.stat().st_size==67108864,'different initial range')
        first.rename(tmp)
    for retry in range(2):
        with os.fdopen(os.open(tmp,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600),'r+b',buffering=0) as out:
            size=out.seek(0,2)
            require(0<=size<=n,'wrong local partial size')
            while size<n:
                step,rate,timeout,rest=transfer_settings()
                end=min(size+step,n)-1
                count=end-size+1
                args=['/usr/bin/curl','-q','--proto','=https','--proto-redir','=https','-Lfs','--max-redirs','5',
                      '--connect-timeout','12','--max-time',timeout,'--speed-limit','480000','--speed-time','8',
                      '--limit-rate',rate,
                      '--range',f'{size}-{end}','--max-filesize',str(count),'-w','%{stderr}%{http_code}|%{size_download}|%header{content-range}',URL+name]
                for attempt in range(15):
                    safe()
                    p=sp.Popen(args,stdout=out,stderr=sp.PIPE)
                    try:
                        while p.poll() is None:
                            safe()
                            try:p.wait(timeout=1)
                            except sp.TimeoutExpired:pass
                        stats=p.stderr.read(512).decode('ascii',errors='replace').strip()
                        ok=stats==f'206|{count}|bytes {size}-{end}/{n}' or (size==0 and count==n and stats==f'200|{count}|')
                        if p.returncode==0 and ok and out.tell()==end+1:break
                        backoff()
                        got=out.tell()-size
                        if (p.returncode in (18,28,56) and 0<got<count and
                            stats==f'206|{got}|bytes {size}-{end}/{n}'):
                            # Keep the contiguous prefix only when the range and
                            # exact byte count agree. Full-object hash still required.
                            end=size+got-1
                            count=got
                            log('Partial range',name,'kept',got)
                            if aborted.wait(15):raise RuntimeError('transfer stopped')
                            break
                        log('Retry',name,'offset',size,'curl',p.returncode,'HTTP',stats[:3] if stats[:3].isdigit() else 'unknown')
                    finally:
                        if p.poll() is None:
                            p.kill()
                            p.wait()
                        p.stderr.close()
                    out.seek(size)
                    out.truncate(size)
                    if aborted.wait(min(60,2**attempt)):raise RuntimeError('transfer stopped')
                else:raise RuntimeError('range unavailable '+name)
                size=end+1
                if size<n and aborted.wait(rest):raise RuntimeError('transfer stopped')
                if size<n and (size-1)//(256<<20)!=(size-1-count)//(256<<20):
                    log('Progress',name,size)
                if size>=1<<30 and (size-1)//(1<<30)!=(size-1-count)//(1<<30):log(name,size,'bytes')
            os.fsync(out.fileno())
        safe()
        try:check_file(tmp,spec)
        except ValueError:
            if retry:raise
            log('rejected hash, starting that object again',name)
            tmp.unlink()
            continue
        require(not path.exists(),'destination exists')
        tmp.chmod(0o400)
        tmp.rename(path)
        log('Verified',name)
        return

def main():
    os.umask(0o077)
    require(M['repo']=='mlx-community/Qwen4-35B-A3B-oQ8e-mtp' and M['revision']==REV,'wrong source')
    files=M['files']
    total=sum(spec['bytes'] for spec in files.values())
    require(len(files)==22 and total==62059263408 and all(re.fullmatch('[a-zA-Z0-9_.-]+',n)
           and n.endswith(('.json','.safetensors','.model')) for n in files),'unexpected manifest')
    require(not TARGET.exists() and not TARGET.is_symlink(),'model directory already exists')
    require(not DIR.is_symlink() and not TARGET.parent.is_symlink(),'unexpected symlink')
    DIR.mkdir(exist_ok=True,mode=0o700)
    require(shutil.disk_usage(BASE).free>total+(32<<30),'insufficient scratch space')
    begin=time.monotonic()
    fd=os.open(BASE,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    def stop(*a):aborted.set()
    for s in (signal.SIGINT,signal.SIGHUP,signal.SIGTERM):signal.signal(s,stop)
    order=sorted(files,key=lambda name:name.endswith('.safetensors'))
    log('Start',len(files),'data files',total,'bytes')
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        tasks=[pool.submit(part,k,files[k]) for k in order]
        try:
            for task in concurrent.futures.as_completed(tasks):task.result()
        except BaseException:
            aborted.set()
            for t in tasks:t.cancel()
            raise
    safe()
    require(set(x.name for x in DIR.iterdir())==set(files),'unexpected local entry')
    counts=inspect(DIR)
    require(not TARGET.exists(),'destination now in use')
    DIR.rename(TARGET)
    os.fsync(fd)
    log('Verified all individual hashes and index',len(counts),'tensors, seconds',round(time.monotonic()-begin,2))
if __name__=='__main__':main()
