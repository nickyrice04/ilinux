"""Exercise actual job placement in the CPU-only lab. No installed files are altered."""
from pathlib import Path
import hashlib
import json
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT.parent/'lab')]
import create_launcher as maker
from runner import Monitor, Job, execute, init, lease

if __name__ == '__main__':
    if sys.argv[1:] != ['--test-child-only']:
        sys.exit('Use --test-child-only')
    init()
    tool=ROOT/'eyelinux-build'
    text=maker.generate()[tool]
    if tool.read_text()!=text:
        sys.exit("launcher changed")
    pins={'old':maker.PIN,'new':hashlib.sha256(text.encode()).hexdigest()}
    job=Job(ROOT/'guest_launcher.py',pins,mem_mib=256,tasks=16,
            mounts=((maker.SRC,'/opt/original'),(tool,'/opt/candidate')))
    with lease():
        m=Monitor()
        r=execute(m,[job],work=14,tail=0)
    print(json.dumps(dict(job=r['jobs'][0],pins=pins,epoch=time.time(),profile=m.profile,
                          peak_mC=max(max(x['soc'],x['die']) for x in m.rows)),indent=2))
