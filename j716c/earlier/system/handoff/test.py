"""Run the handoff fixtures only in the CPU lab's private filesystem."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/'lab')]
import build
from runner import Monitor, Job, execute, init, lease
def inputs():
    d=build.make()
    return dict(zip(('old','new'),d[build.LEASE]),engine=d[build.ENGINE][1])
def run(script,**kwargs):
    init()
    p=inputs()
    tweaks={}
    mounts=()
    if script!='guest_test.py':
        mounts=((HERE/'guest_test.py','/opt/guest_test.py'),)
    with lease():
        m=Monitor()
        rec=execute(m,[Job(HERE/script,{**p,**kwargs},mem_mib=256,tasks=16,mounts=mounts)],
                    work=15,tail=0)
        job=rec['jobs'][0]
        return dict(source=hashlib.sha256(build.patch().encode()).hexdigest(),epoch=time.time(),
                    role=script,profile=m.profile,peak_die=max(x['soc'] for x in m.rows),
                    peak_mib=job['finished']['usage']['memory.peak']/2**20,job=job)
if __name__=='__main__':
    if sys.argv[1:]!=['--cpu-test']:raise SystemExit('Use --cpu-test')
    receipt=run('guest_test.py')
    print(json.dumps(receipt,indent=2))
    suite=receipt['job']['result']['suite']
    if suite['errors'] or suite['ran']<21:raise SystemExit(1)
