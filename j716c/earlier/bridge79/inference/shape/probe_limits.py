#!/usr/bin/python3 -IB
"""Small foreground Python-only scope proof. No device paths, builds, service changes or load generation."""
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from shape import limits as l


def invocation():
    # Retain the exact systemd arguments, interpreter, scope and expected parent.
    # Drop the render entrypoint and all of its arguments. It is never started.
    command = l.scope([l.BWRAP,'--','/lab/check'])
    i = command.index(str(HERE/'limits.py'))
    cmd=command[:i]+[str(HERE/'probe_limits.py'), *command[i+1:i+3]]
    l.need(l.BWRAP not in cmd and '/lab/check' not in cmd and
           '--scope' in cmd and '--collect' in cmd and cmd[-1]==str(os.getpid()))
    return cmd


def measure():
    start=time.monotonic()
    with tempfile.TemporaryFile(dir=HERE) as sink:
        p=subprocess.run(invocation(),env=l.MANAGER_ENV,cwd='/',stdin=subprocess.DEVNULL,
                         stdout=sink,timeout=5,start_new_session=True)
        l.need(p.returncode==0)
        sink.seek(0)
        payload=sink.read(4097)
        l.need(0<len(payload)<=4096)
    measured=json.loads(payload)
    l.need(measured['observed']==l.CONTROL and measured['core']==0 and
           0<measured['file']<=l.FILE and measured['parent_matched'] is True)
    return dict(measured,schema='eyelinux.packed.scope/1',seconds=round(time.monotonic()-start,4),
                devices_opened=False,limits_reached=False,models=0)


def proof(unit,parent):
    controls=l.prepare(unit,parent)
    l.files()
    return dict(observed=controls,parent_matched=os.getppid()==int(parent),
                core=resource.getrlimit(resource.RLIMIT_CORE)[1],
                file=resource.getrlimit(resource.RLIMIT_FSIZE)[1])


if __name__=='__main__':
    try:
        l.need(os.getuid()==os.geteuid()==1000 and sys.flags.isolated and sys.flags.dont_write_bytecode)
        l.need(len(sys.argv) in (1,3))
        data=measure() if len(sys.argv)==1 else proof(*sys.argv[1:])
        print(json.dumps(data,sort_keys=True))
    except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError):
        sys.exit('Packed test scope unavailable')
