"""Repeat the original back-to-back peak and fixed-work protocols with a cool daily ceiling."""
import argparse,sys
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import capture,need,fixed,peak,c
import decline

def run(kind,threads):
    need(threads in (1,18) and kind in ('fma','work'),'unsupported workload')
    with capture(kind+str(threads)) as r,decline.Observe(r):
        need(r.start=='adaptive' and r.burst in (3240,3696),'check daily profile')
        r.limit=73
        for code in 'SHHSHSSH':
            need(c.single()==r.burst,'level changed')
            if kind=='fma':peak(r,code,threads,kind,7)
            else:fixed(r,code,kind,threads)
            if r.obs[-1]['state'] in decline.REDUCED:
                r.wait(.2,lambda v:v['state']=='ready',timeout=7)
            need(c.single()==r.burst,'level changed')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('kind',choices=['fma','work'])
    p.add_argument('threads',type=int,choices=[1,18])
    a=p.parse_args()
    run(a.kind,a.threads)
