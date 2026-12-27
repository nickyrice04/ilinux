#!/usr/bin/python3 -IB
"""Passive, finite observation of laptop power and thermal settling. No process information."""
from pathlib import Path
import sys,os,json,time,argparse,tempfile,hashlib,statistics
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'parity/src'))
import watch
def observe(seconds):
    if not 10<=seconds<=1800 or os.getuid()!=1000:raise ValueError('duration or user')
    os.umask(0o077)
    d=Path(tempfile.mkdtemp(dir=HERE.parent/'logs',prefix='system-'))
    print(d,flush=True)
    s=watch.Sensors()
    rows=[]
    start=time.monotonic()
    with (d/'meter.jsonl').open('x',buffering=1) as fp:
        while time.monotonic()-start<seconds:
            v=s.take()
            v.update(soc=int((watch.battery/'capacity').read_bytes()),
                pack_W=int((watch.battery/'power_now').read_bytes())/1e6,
                charging=(watch.battery/'status').read_text().strip(),
                state=json.loads(Path('/run/eyelinux-cpu/status').read_bytes())['state'])
            v.update({k:int(n.split(' ')[0]) for k,n in
                (line.split(None,1) for line in Path('/proc/stat').read_text().splitlines() if
                 line.startswith(('ctxt ','intr ','procs_running ')))})
            print(json.dumps(v,separators=(',',':')),file=fp)
            rows.append(v)
            time.sleep(.83)
    proof={'meter':hashlib.sha256((d/'meter.jsonl').read_bytes()).hexdigest(),'observed':seconds}
    (d/'ok.json').write_text(json.dumps(proof,indent=2))
    show(rows)
def show(rows):
    for i in range(0,len(rows),36):
        q=rows[i:i+36]
        if len(q)<4:break
        metrics=watch.peaks(q)
        print('%5.0f s  %4.1f W mean   %.2f busy  %.1f C   %.2f A pack   %s  %d%%   %.1f%% GPU busy'%(
            q[0]['t']-rows[0]['t'],metrics['W'],metrics['busy'],metrics['die_median_C'],
            statistics.median(v['charge_A'] for v in q),q[-1]['charging'],q[-1]['soc'],
            100*metrics['gpu_busy_fraction']))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('seconds',type=int)
    observe(p.parse_args().seconds)
