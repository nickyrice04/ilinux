"""Concurrent editor-like syntax checks during the same reproducible build. Guest side only."""
from pathlib import Path
import json
import os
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
                check=[*flags[:-4],'-fsyntax-only',flags[-1]]
                t=time.monotonic()
                result=sp.run(check,check=True,timeout=8,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE)
                e=time.monotonic()
                if child.poll() is not None:raise ValueError('syntax check ended after build')
                if result.stdout or result.stderr:raise ValueError('unexpected diagnostics')
                rows.append(dict(file=index,at=t-start,seconds=e-t))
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
