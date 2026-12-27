"""Synthetic PipeWire only. All sockets, nodes and sample files die with the namespace."""
from pathlib import Path
import sys
import hashlib
import os
from run import HERE,SYSTEM,SUMMIT,need

CASES=('capture-base','capture-pin','native-base','native-pin','pulse-base','pulse-pin',
       'pulse-hold','pulse-missing','pulse-start','pulse-rec','native-missing')+tuple('pulse-api-'+a+'-'+b for a in ('plain','hold','rules','bridge','quiet') for b in ('hot','start'))
def inputs(case):
    need(case in CASES,'unknown sound check')
    sound=SUMMIT/'sound'
    files={k:sound/'lab'/k for k in ('guest.py','sig.py','passwd','group','machine-id')}
    files.update({k:sound/'tool'/k for k in ('appaudio.py','test_appaudio.py')})
    if not case.endswith('-base'):
        files['launch.diff']=SYSTEM/'audiopath/patches/1-launch.diff'
    files['routes.py']=HERE/'routes.py'
    if case.startswith('pulse-api-'):
        files.update({'pa-ready.c':HERE/'pa-ready.c','block.py':HERE/'block.py',
                      'rules.py':SYSTEM/'audiopath/candidate/2-rules/rules.py'})
    return files

def graph_box(fn):
    def box(job,spec):
        need(job.script==HERE/'graph_guest.py','scope')
        args=fn(job,spec)
        i=args.index('--chdir')
        extra=[]
        for k in ('passwd','group','machine-id'):
            extra+=['--ro-bind',str(SUMMIT/'sound/lab'/k),'/etc/'+k]
        for k in ('guest.py','sig.py'):
            extra+=['--ro-bind',str(SUMMIT/'sound/lab'/k),'/lab/'+k]
        for k in ('pipewire','wireplumber'):
            p=Path('/etc')/k
            need(p.is_dir() and p==p.resolve() and p.stat().st_uid==0,'audio config')
            extra+=['--ro-bind',str(p),str(p)]
        for path,mb in (('/run',8),('/home',8),('/var',2),('/sys',1),('/dev/shm',8)):
            extra+=['--size',str(mb<<20),'--tmpfs',path]
        extra+=['--remount-ro','/sys','--dir','/home/test','--dir','/run/user',
                '--symlink','output/summit/sound/tool','/tool']
        return args[:i]+extra+args[i:]
    return box
