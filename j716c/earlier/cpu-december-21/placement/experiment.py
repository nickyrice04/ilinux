#!/usr/bin/python3 -IB
"""Compare 8 identical parallel compilation tasks on the default vs. 0–11 CPU mask.

Uses the currently installed CPU requester and a child-specific affinity.
No CPU service or firmware writes, and no host build outputs.
"""
from pathlib import Path
import argparse
import contextlib
import fcntl
import hashlib
import json
import math
import os
import resource
import shlex
import shutil
import signal
import statistics as st
import subprocess as sp
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent
SUMMIT=HERE.parents[1]
ROOT=SUMMIT.parent
sys.path[:0]=[str(SUMMIT/'toolchain'),str(ROOT/'parity/src'),str(ROOT/'reuse'),str(SUMMIT/'ai')]
import watch,session_lock
from env import K,P,sha,need
OUT=K.parent/'build58'
CPU=Path('/sys/devices/system/cpu')
STATUS=Path('/run/eyelinux-cpu/status')
PIN={P/'bin/clang':'c5fc51f8cf2267e9e5486c10de58f4a53bda800d61d59ac8f6415f2ab1b4c1d4',
     HERE/'worker.py':'aa34a20c8fd9a0c64b401c223deef65b91db0c6d10c0bfce4b1842f9fe8d2654',
     HERE/'companion.py':'2aec9b0401699ecbc35964b2420ebe5379ade253c9d7ce5c31b864204dd0b488',
     HERE/'files.json':'e108ce6c921d06c417874e5ac3fb3e45e6e60b9fc655b1bc349d4a0859e5bc12'}
MASK={'A':'0-17','B':'0-11'}
ORDER='ABBABAAB'

def valid_host():
    need(os.getuid()==os.geteuid()==1000 and ROOT==Path.home()/'Projects/eyelinux' and
         os.uname().release=='7.3.0-1-58-ARCH' and
         b'apple,j716c' in Path('/proc/device-tree/compatible').read_bytes().split(b'\0'),'host')
    need((CPU/'online').read_text().strip()=='0-17' and os.sched_getaffinity(0)==set(range(18)),
         'CPU availability or affinity')
    for i in range(18):
        p=CPU/('cpu%d'%i)
        need(int((p/'cpu_capacity').read_text())==(754 if i<12 else 1024) and
             (p/'topology/cluster_cpus_list').read_text().strip()==('0-5','6-11','12-17')[i//6],
             'wrong CPU topology')
    need(shutil.disk_usage('/dev/shm').free>4*2**30,'no scratch space')
    for p,h in PIN.items():need(sha(p)==h,'input drift '+p.name)

def inputs():
    spec=json.loads((HERE/'files.json').read_bytes())
    result=[]
    for name,pins in spec.items():
        p=OUT/name
        src=K/(name+'.c')
        cmd=p.with_name('.'+p.name+'.o.cmd')
        need(cmd==cmd.resolve() and src==src.resolve() and src.is_relative_to(K) and cmd.is_relative_to(OUT),
             'source path')
        with cmd.open('rb') as fp:line=fp.readline(32768)
        need(hashlib.sha256(line).hexdigest()==pins['cmd'] and sha(src)==pins['source'],'drift '+name)
        head,sep,tail=line.decode().partition(' := ')
        flags=shlex.split(tail)
        need(head=='savedcmd_'+name+'.o' and sep and flags[0]=='clang' and
             flags[1].startswith('-Wp,-MMD,') and flags[-4:]==['-c','-o',name+'.o',str(src)] and
             flags.count('-o')==1,'object command '+name)
        result.append([str(P/'bin/clang'),*flags[2:]])
    need(len(result)==16,'fixed set')
    return result

def command(spec,out,mode,companion=False):
    placement=['/usr/bin/taskset','--cpu-list',MASK[mode],'/usr/bin/nice','-n','10']
    cmd=['/usr/bin/bwrap','--unshare-all','--die-with-parent','--new-session','--cap-drop','ALL',
         '--ro-bind','/usr','/usr','--symlink','usr/lib','/lib','--symlink','usr/bin','/bin',
         '--proc','/proc','--dev','/dev','--tmpfs','/tmp','--clearenv',
         '--setenv','HOME','/tmp','--setenv','PATH','/usr/bin','--setenv','LC_ALL','C',
         '--setenv','LD_LIBRARY_PATH',str(P/'lib'),'--setenv','TZ','UTC',
         '--ro-bind',str(P),str(P),'--ro-bind',str(K),str(K),'--ro-bind',str(OUT),str(OUT),
         '--ro-bind',str(HERE/'worker.py'),'/worker.py','--ro-bind',str(spec),'/task.json',
         '--bind',str(out),'/output','--chdir',str(OUT)]
    if companion:
        return cmd+['--ro-bind',str(HERE/'companion.py'),'/companion.py','--',
                    '/usr/bin/python3','-ISB','/companion.py',MASK[mode]]
    return placement+cmd+['--','/usr/bin/python3','-ISB','/worker.py']

def dump(path,doc):
    with path.open('x') as f:json.dump(doc,f,indent=2);f.write('\n')

def count_cpu():
    with Path('/proc/stat').open() as fp:a=list(map(int,fp.readline().split()[1:9]))
    return (sum(a[:3])+sum(a[5:]))/os.sysconf('SC_CLK_TCK')

class Meter:
    def __init__(self,fp):
        self.s=watch.Sensors()
        self.fp=fp
        self.samples=[]
    def get(self,phase):
        v=self.s.take()
        status=json.loads(STATUS.read_bytes())
        v.update(soc=int((watch.battery/'capacity').read_text()),
                 pack_W=int((watch.battery/'power_now').read_text())/1e6,
                 phase=phase,mode=status['profile'],state=status['state'],cpu_s=count_cpu())
        print(json.dumps(v,separators=(',',':')),file=self.fp)
        need(v['soc']>=99 and v['ac']==1 and 0<v['battery_C']<41 and
             0<min(v['temp'],v['C'])<=max(v['temp'],v['C'])<75 and
             0<v['W']<130 and 0<v['input_W']<170 and abs(v['pack_W'])<10 and
             v['mode']=='H' and v['state'] not in ('external control','telemetry unavailable') and
             max(v['high'])<=3696 and v['request']<=3696 and v['panel']>0 and
             v['thermal_fans']==0 and not any(v['events'].get(k) for k in ('down','hard','sensor-lost')) and
             -.6<v['age']<2.8,'power or temperature guard')
        if self.samples:
            need(v['panel']==self.samples[0]['panel'] and 0<v['t']-self.samples[-1]['t']<.65,'display or sampling gap')
        self.samples.append(v)
        return v
    def cool(self,last):
        t0=time.monotonic()
        while True:
            v=self.get('settle')
            t=v['t']
            need(t-t0<185,'start temperature timeout')
            if t-t0>=6 and t-last>=31 and all(max(q['temp'],q['C'])<=52 and
              watch.b.settled(q) and q['state']=='ready' and q['busy']<1.75 and not any(q['rpm']+q['targets'])
              for q in self.samples[-24:]):
                return v
            time.sleep(.124)

def one(meter,tmp,mode,task,last):
    with tempfile.TemporaryDirectory(dir=tmp,prefix='out-') as lab:
        cmd=command(tmp/'task.json',Path(lab),mode,task['companion'])
        initial=meter.cool(last)
        t0=time.monotonic()
        before=resource.getrusage(resource.RUSAGE_CHILDREN)
        with (tmp/'stdout').open('wb') as out,(tmp/'stderr').open('wb') as err:
            proc=sp.Popen(cmd,env={'PATH':'/usr/bin'},stdin=sp.DEVNULL,stdout=out,stderr=err,start_new_session=True)
            try:
                while proc.poll() is None:
                    meter.get('work')
                    need(time.monotonic()-t0<65,'job duration')
                    try:proc.wait(.12)
                    except sp.TimeoutExpired:pass
                end=time.monotonic()
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:proc.wait(5)
                    except sp.TimeoutExpired:proc.kill();proc.wait(6)
        after=resource.getrusage(resource.RUSAGE_CHILDREN)
        need(proc.returncode==0,(tmp/'stderr').read_text(errors='replace')[-600:])
        report=json.loads((tmp/'stdout').read_bytes())
        need(('foreground' in report)==task['companion'] and
             report['mask']==list(range(18 if mode=='A' else 12)) and
             report['operations']==task['passes']*16 and report['threads']==task['jobs'] and
             report['nice']==10 and len(report['outputs'])==16,'child identity')
        wrapper=after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime
        total=report['child_cpu']+sum(r['cpu'] for r in report.get('foreground',{}).get('checks',[]))
        while meter.get('tail')['t']<end+10:time.sleep(.124)
        return dict(mode=mode,start=t0,end=end,s=end-t0,initial=max(initial['C'],initial['temp']),
                    cpu=total,wrapper_cpu=wrapper,output=report)

@contextlib.contextmanager
def exclusive():
    # Keep the normal requester active in both arms. Only serialize the test.
    fd=os.open(session_lock.LOCK,os.O_RDWR|os.O_CREAT|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
    try:
        st_file=os.fstat(fd)
        need(st_file.st_uid==os.getuid() and st_file.st_nlink==1 and not st_file.st_mode&0o077,'lease type')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
    finally:os.close(fd)

def run(args):
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    for sig in (signal.SIGHUP,signal.SIGTERM):signal.signal(sig,signal.default_int_handler)
    valid_host()
    task={'passes':args.passes,'jobs':args.jobs,'inputs':inputs(),'companion':args.companion}
    need(not args.companion or (os.nice(0)==0 and args.passes>=2),'foreground trial requires normal nice and two passes or more')
    order=ORDER if args.action=='full' else 'AB'
    before=watch.b.settings()
    print('Ready',len(task['inputs']),'files',order,'×',task['passes'],'at',task['jobs'],'jobs',flush=True)
    if args.action=='check':return
    with exclusive(),tempfile.TemporaryDirectory(dir='/dev/shm',prefix='clang-') as t:
        root=Path(t)
        dump(root/'task.json',task)
        d=Path(tempfile.mkdtemp(dir=SUMMIT/'logs',prefix='place-'))
        print(d.name,flush=True)
        dump(d/'input.json',dict(order=order,task=task,settings=before,files={
            **{str(p):h for p,h in PIN.items()},'experiment':sha(Path(__file__))}))
        results=[]
        last=0
        with (d/'meter.jsonl').open('x',buffering=1) as trace,(d/'rows.jsonl').open('x',buffering=1) as rows:
            meter=Meter(trace)
            for mode in order:
                result=one(meter,root,mode,task,last)
                last=result['end']
                print(mode,round(result['s'],3),'seconds',round(result['cpu'],3),'CPU s',result['initial'],'C',flush=True)
                print(json.dumps(result),file=rows)
                if results:need(results[0]['output']['outputs']==result['output']['outputs'],'object bytes changed')
                results.append(result)
        need(before==watch.b.settings(),'settings changed')
        dump(d/'receipt.json',{p.name:sha(p) for p in d.iterdir() if p.is_file()})
        print('complete',d.name,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('check','pair','full'))
    p.add_argument('--passes',type=int,choices=range(1,9),default=2)
    p.add_argument('--jobs',type=int,choices=[4,8,12],default=8)
    p.add_argument('--companion',action='store_true',help='time six foreground syntax checks during each build')
    run(p.parse_args())
