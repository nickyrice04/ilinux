"""Only run in the existing test sandbox. The host's sysfs is not mounted."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import runpy
import signal
import struct
import subprocess
import sys
import time

sys.path.insert(0,'/')
from guest import check, ready, emit, spec

ROOT=Path('/tmp/test with spaces Ω')
PY=[sys.executable,'-IBS']
PROBE="""import os,sys,json
from pathlib import Path
p=Path('/proc/self/sched').read_text()
caps={r.split()[1]:int(r.split(':')[-1]) for r in p.splitlines() if r.startswith('effective uclamp.')}
print(json.dumps(dict(pid=os.getpid(),cpus=sorted(os.sched_getaffinity(0)),caps=caps,prio=os.nice(0),
    mode=os.sched_getscheduler(0),args=sys.argv[2:],cwd=os.getcwd(),value=os.getenv('VALUE'),job=os.getenv('MAKEFLAGS'),
    locale=os.getenv('LC_CTYPE'),channel=os.read(int(sys.argv[1]),2).decode(),
    scope=Path('/proc/self/cgroup').read_text())))
"""
SAMPLE=['a b','\\','--allow-fast-cores','6','--','a;echo secret','$HOME','λ']
ENV=dict(HOME='/tmp',PATH='/usr/bin',VALUE='x\\z',MAKEFLAGS='-j7',LC_ALL='C')
def start():
    t0=ready()
    pins=spec()
    parent=os.getpid()
    inherited=(os.sched_getaffinity(0),os.nice(0),os.sched_getscheduler(0))
    check(inherited==(set(range(18)),0,os.SCHED_OTHER))
    ROOT.mkdir()
    for name,path in [('old',Path('/opt/original')),('new',Path('/opt/candidate'))]:
        src=path.read_text()
        check(hashlib.sha256(src.encode()).hexdigest()==pins[name])
        # Supply only the known J716c test topology. The binary OS interface,
        # scheduler, process tree, descriptors and exec are real.
        check(src.count('"/sys/devices/system/cpu"')==src.count('"/sys/firmware/devicetree/base/compatible"')==1)
        src=src.replace('"/sys/devices/system/cpu"','"/tmp/hardware"')
        src=src.replace('"/sys/firmware/devicetree/base/compatible"','"/tmp/board"')
        (ROOT/name).write_text(src)
    cpu=Path('/tmp/hardware')
    cpu.mkdir()
    (Path('/tmp/board')).write_bytes(b'apple,j716c\0apple,t6050\0')
    for k in ('online','present'):(cpu/k).write_text('0-17\n')
    for i in range(18):
        p=cpu/('cpu'+str(i))
        c=p/'topology'
        c.mkdir(parents=True)
        (p/'cpu_capacity').write_text(str(754 if i<12 else 1024))
        (c/'cluster_id').write_text(str(i//6))
        (c/'core_id').write_text(str(i%6))
    tests=[]
    def run(args,rc=0,version='new',fd=(),setup=None):
        with subprocess.Popen(PY+[str(ROOT/version),*args],env=ENV,cwd=ROOT,pass_fds=fd,preexec_fn=setup,
             stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as p:
            out,err=p.communicate(timeout=2)
            if p.returncode!=rc:
                raise RuntimeError(str([rc,p.returncode,err[:300]]))
            check(rc or not err)
            return out,p.pid

    def status(n,version='new',mask=tuple(range(18)),nice=0,cap=1024,policy=os.SCHED_OTHER):
        def setup():
            os.sched_setaffinity(0,mask)
            os.nice(nice)
            if policy!=os.SCHED_OTHER:os.sched_setscheduler(0,policy,os.sched_param(0))
            if cap!=1024:
                raw=struct.pack('=IIQiIQQQII',56,0,0x40,os.nice(0),0,0,0,0,0,cap)
                if ctypes.CDLL(None).sched_setattr(0,raw,0)!=0:os._exit(90)
        args=(['--allow-fast-cores',str(n)] if n else [])+['--']
        a,b=os.pipe()
        try:
            os.write(b,b'ok')
            out,pid=run(args+PY+['-c',PROBE,str(a)]+SAMPLE,version=version,fd=(a,),setup=setup)
        finally:
            os.close(a);os.close(b)
        info=json.loads(out)
        expected=sorted(set(range(12+n))&set(mask))
        check(info.pop('pid')==pid and info['cpus']==expected and info['mode']==policy)
        check(info['prio']==max(nice,10) and info['caps']=={'uclamp.min':0,'uclamp.max':min(cap,754) if n else cap})
        check(info['args']==SAMPLE and info['cwd']==str(ROOT) and info['value']==ENV['VALUE'] and
              info['job']==ENV['MAKEFLAGS'] and info['locale'] is None and info['channel']=='ok')
        check(info.pop('scope')==Path('/proc/self/cgroup').read_text())
        tests.append(dict(count=n,cap=cap,priority=nice,profile=info['mode'],mask_size=len(mask),version=version))
        return info
    check(status(0,'old')==status(0))
    for i in (3,4,6):status(i)
    status(6,mask=list(range(12))+[13,16],nice=18,cap=590)
    status(4,nice=15,policy=os.SCHED_BATCH)
    status(6,mask=range(12),cap=754)
    check(run(['--dry-run','--',*SAMPLE],version='old')[0]==run(['--dry-run','--',*SAMPLE])[0])
    for v in ('0','1','-4','2','5','18','6.0',''):
        run(['--allow-fast-cores',v,'--','/usr/bin/true'],2)
    args=['--allow-fast-cores','6','--']
    run(args+['bogus-absent'],127)
    run(args+[str(ROOT/'new')],126)
    run(args+PY+['-c','raise SystemExit(37)'],37)
    marker=ROOT/'marker'
    probe=PY+['-c','from pathlib import Path;Path("marker").touch()']
    preview=json.loads(run(['--dry-run']+args+probe)[0])
    check(preview['requested_max']==754 and preview['inherited_max']==1024 and not marker.exists())
    run(args+probe,125,setup=lambda:os.sched_setaffinity(0,{0,1}))
    check(not marker.exists())
    for path in [cpu/'online',cpu/'cpu4/cpu_capacity',cpu/'cpu17/topology/core_id',Path('/tmp/board')]:
        orig=path.read_bytes();path.write_text('7')
        run(args+probe,125)
        path.write_bytes(orig)
        check(not marker.exists())
    g=runpy.run_path(str(ROOT/'new'))
    for bad in [(56,0,0,0,0,0,0,0,800,950),(56,0,0,0,0,0,0,0,1024,1024)]:
        try:g['hint'](bad)
        except ValueError:pass
        else:raise RuntimeError('clamp floor')
    # Check the process really changes image in place. Stop only that guest child.
    with subprocess.Popen(PY+[str(ROOT/'new'),*args,*PY,'-u','-c',
          'import os,time;print(os.getpid());time.sleep(2)'],env=ENV,cwd=ROOT,
          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as child:
        check(int(child.stdout.readline(40))==child.pid)
        child.terminate()
        check(child.wait(timeout=1)==-signal.SIGTERM)
    check(parent==os.getpid() and inherited==(os.sched_getaffinity(0),os.nice(0),os.sched_getscheduler(0)))
    emit('result',start=t0,success=True,cases=tests,DRY='same',invalid_options=8,topology_refusals=4,
         failures=[125,126,127],pass_status=37,term=True,elapsed=time.monotonic()-t0)

if __name__=='__main__':
    start()
