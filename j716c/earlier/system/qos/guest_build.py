"""Guest-only. Syntax checks and code generation run in separate cgroups."""
import concurrent.futures as cf
import ctypes
import hashlib
import json
import os
from pathlib import Path
import resource
import struct
import subprocess
import sys
import threading
import time
sys.path.insert(0,'/')
from guest import ready, emit, check, spec

def set_max(n):
    check(n in (754,1024))
    def attrs():
        s=Path('/proc/self/sched').read_text()
        return [int(x.rsplit(':',1)[1]) for x in s.splitlines() if x.startswith('effective uclamp.')]
    check(attrs()==[0,1024])
    if n!=1024:
        fmt='=IIQiIQQQII'
        data=struct.pack(fmt,struct.calcsize(fmt),0,0x40,os.nice(0),0,0,0,0,0,n)
        check(ctypes.CDLL(None).sched_setattr(0,data,0)==0)
        check(attrs()==[0,n])

def run(argv):
    proc=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL)
    try:
        _,w,r=os.wait4(proc.pid,0)
        proc.returncode=os.waitstatus_to_exitcode(w)
    finally:
        if proc.returncode is None:
            proc.kill()
            proc.wait()
    check(proc.returncode==0)
    return r.ru_utime+r.ru_stime

def armed_clamp(s):
    return int([line.split(':')[-1] for line in s.splitlines() if line.startswith('effective uclamp.max')][0])

def observe(end,stat):
    # PID namespace is private. Read only guest Clang processes. Samples describe
    # the last CPU, and are neither per-core residency nor frequency samples.
    seen=False
    while not end.wait(.11):
        for path in Path('/proc').glob('[0-9]*/stat'):
            try:
                label,tail=path.read_text().split(') ',1)
                if '(clang' not in label:continue
                cpu=int(tail.split()[36])
                if not seen:
                    stat['effective_max']=armed_clamp(path.with_name('sched').read_text())
                    seen=True
                stat['cores'][cpu]+=1
            except (FileNotFoundError,ProcessLookupError):
                pass

def build(p):
    mask=p['cpus']
    jobs=p['jobs']
    inputs=p['inputs']
    sequence=p['sequence']
    check(4<=jobs<=16 and 8<=mask<=18 and len(inputs)==16)
    check(sorted(sequence)==sorted(list(range(16))*p['repeat']) and 1<=p['repeat']<=3)
    def do(t):
        i,k=t
        argv=inputs[k]
        dest=Path(f'/output/file-{i}.o')
        check(not dest.exists() and argv[-4]=='-c' and argv[-3]=='-o')
        args=[*argv[:-4],'-c','-o',str(dest),argv[-1]]
        start=time.monotonic()
        cpu=run(args)
        check(4096<=dest.stat().st_size<=4<<20)
        with dest.open('rb') as f:
            check(f.read(4)==b'\x7fELF')
            f.seek(0)
            digest=hashlib.file_digest(f,'sha256').hexdigest()
        check(digest==p['digests'][k])
        return (k,start-t0,time.monotonic()-start,cpu)
    t0=ready()
    os.nice(10)
    os.sched_setaffinity(0,range(mask))
    set_max(p['clamp'])
    check(os.nice(0)==10 and os.sched_getaffinity(0)==set(range(mask)))
    end=threading.Event()
    stat=dict(cores=[0]*18,effective_max=None)
    probe=threading.Thread(target=observe,args=(end,stat))
    probe.start()
    try:
        with cf.ThreadPoolExecutor(max_workers=jobs) as pool:
            results=list(pool.map(do,enumerate(sequence)))
    finally:
        end.set()
        probe.join()
    t1=time.monotonic()
    check(stat['effective_max']==p['clamp'])
    r=resource.getrusage(resource.RUSAGE_CHILDREN)
    check(r.ru_oublock==0)
    emit('result',role='build',start=t0,end=t1,seconds=t1-t0,jobs=jobs,mask=mask,
         calls=results,sampling=stat,correct=len(results),writes=r.ru_oublock,
         cpu=r.ru_utime+r.ru_stime,ctx=[r.ru_nvcsw,r.ru_nivcsw])

def edit(p):
    t0=ready()
    time.sleep(.16)
    rows=[]
    for index in (12,14)*p['repeat']:
        argv=p['inputs'][index]
        start=time.monotonic()
        cpu=run([*argv[:-4],'-fsyntax-only','-Wno-unused-command-line-argument',argv[-1]])
        finish=time.monotonic()
        check(0<cpu<=finish-start+.05)
        rows.append([index,start-t0,finish-start,cpu])
        time.sleep(.08)
    emit('result',role='edit',start=t0,checks=rows,end=finish)

def pulse(p):
    t0=ready()
    # The 120 Hz canary measures a CPU wake-up deadline only.
    t=t0+.1
    rows=[]
    for i in range(1,p['repeat']*120+1):
        goal=t+i/120
        left=goal-time.monotonic()
        if left>0:time.sleep(left)
        rows.append(round((time.monotonic()-goal)*1e6))
    emit('result',role='pulse',start=t0,late_us=rows,end=time.monotonic())

p=spec()
{'edit':edit,'build':build,'pulse':pulse}[p['role']](p)
