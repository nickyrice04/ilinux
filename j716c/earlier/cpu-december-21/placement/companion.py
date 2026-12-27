"""Concurrent editor-like syntax checks during the same reproducible build. Guest side only."""
from pathlib import Path
import json
import os
import resource
import subprocess as sp
import sys
import time


def main():
    task=json.loads(Path('/task.json').read_bytes())
    if not task['companion'] or os.nice(0)!=0 or os.sched_getaffinity(0)!=set(range(18)):
        raise ValueError('foreground environment')
    mask,=sys.argv[1:]
    if mask not in ('0-17','0-11'):
        raise ValueError('background mask')
    args=['/usr/bin/taskset','--cpu-list',mask,'/usr/bin/nice','-n','10',
          '/usr/bin/python3','-ISB','/worker.py']
    start=time.monotonic()
    rows=[]
    with sp.Popen(args,stdout=sp.PIPE,stdin=sp.DEVNULL) as child:
        try:
            time.sleep(.16)
            for index in (12,14,12,14,12,14):
                if child.poll() is not None:raise ValueError('background build ended before syntax checks')
                flags=task['inputs'][index]
                # An editor skips the assembler and code generator. Keep all
                # source diagnostics and omit unused assembler-flag diagnostics.
                check=[*flags[:-4],'-fsyntax-only','-Wno-unused-command-line-argument',flags[-1]]
                before=resource.getrusage(resource.RUSAGE_CHILDREN)
                t=time.monotonic()
                result=sp.run(check,timeout=8,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE)
                e=time.monotonic()
                after=resource.getrusage(resource.RUSAGE_CHILDREN)
                # The background process is still running at both reads.
                cpu=after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime
                if child.poll() is not None:raise ValueError('syntax check ended after build')
                if result.returncode or result.stdout or result.stderr:
                    raise ValueError('syntax check diagnostics '+result.stderr.decode(errors='replace')[-350:])
                if not 0<cpu<=e-t+.05:raise ValueError('syntax CPU time')
                rows.append(dict(file=index,at=t-start,seconds=e-t,cpu=cpu))
                time.sleep(.08)
            output,_=child.communicate(timeout=45)
            if child.returncode:raise ValueError('compiler status')
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=3)
    data=json.loads(output)
    data['foreground']=dict(mask=sorted(os.sched_getaffinity(0)),nice=os.nice(0),checks=rows)
    print(json.dumps(data))


if __name__=='__main__':main()
