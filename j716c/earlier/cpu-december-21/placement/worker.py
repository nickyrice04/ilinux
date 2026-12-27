"""Run a fixed build in an isolated namespace. Only /output is writable on the host."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess as sp
import time

def do(task):
    i,argv=task
    dest=Path(f'/output/file-{i}.o')
    if dest.exists():raise ValueError("foreign output")
    # Popen uses an argument vector. No makefile evaluation here.
    args=[*argv[:-4],'-c','-o',str(dest),argv[-1]]
    sp.run(args,check=True,stdin=sp.DEVNULL,timeout=30)
    if not dest.is_file() or dest.stat().st_size<4096:raise ValueError("invalid object")
    with dest.open('rb') as f:
        if f.read(4)!=b'\x7fELF':raise ValueError('unrecognized output')
        f.seek(0)
        key=hashlib.file_digest(f,'sha256').hexdigest()
    return key

def main():
    config=json.loads(Path('/task.json').read_bytes())
    inputs=config['inputs']
    passes=config['passes']
    jobs=config['jobs']
    if len(inputs)!=16 or not 1<=passes<=8 or jobs not in (4,8,12):raise ValueError('geometry')
    if len(os.sched_getaffinity(0)) not in (12,18):raise ValueError('invalid mask')
    start=time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        ids=list(pool.map(do,enumerate(inputs*passes)))
    if ids!=ids[:len(inputs)]*passes:raise ValueError('non-repeating compiler output')
    r=resource.getrusage(resource.RUSAGE_CHILDREN)
    print(json.dumps(dict(threads=jobs,mask=sorted(os.sched_getaffinity(0)),
                       nice=os.nice(0),outputs=ids[:len(inputs)],passes=passes,
                       seconds=time.monotonic()-start,child_cpu=r.ru_utime+r.ru_stime,
                       host_writes=r.ru_oublock,operations=len(ids))))
if __name__=='__main__':main()
