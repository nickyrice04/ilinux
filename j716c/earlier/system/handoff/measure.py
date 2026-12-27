import argparse
from pathlib import Path
import json
import statistics as st
import sys
import time
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from test import run

def summarize(rows):
    for v in ('original','watch','fallback'):
        items=[r for r in rows if r['mode']==v]
        if not items:continue
        print(items[0]['name'],v,len(items),round(st.mean(r['elapsed_ms'] for r in items),3),
              round(st.mean(r['extra_ms'] for r in items),3),
              round(st.mean(r['cpu_us'] for r in items),3),sum(r['rose_after'] for r in items))

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('scenario',choices=['stock','cold','racing','raised'])
    a.add_argument('--run',action='store_true')
    args=a.parse_args()
    if not args.run:raise SystemExit('Use --run to start a private CPU comparison')
    rec=run('measure_guest.py',scenario=args.scenario)
    dest=HERE/'evidence'
    dest.mkdir(exist_ok=True)
    out=dest/(time.strftime('%Y%m%d-%H%M%S')+'-'+args.scenario+'.json')
    with out.open('x') as f:json.dump(rec,f,indent=1)
    print(out.name)
    summarize(rec['job']['result']['rows'])
