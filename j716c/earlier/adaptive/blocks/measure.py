"""Measure unchanged blocks with explicit worker counts. No global settings changed."""
import argparse, json, os, statistics as stats, sys, time
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from trial import capture,need,lab,line,sha,recover
BINARY=D/'pool'
MACHINE=Path.home()/'eyelinux/benchmarks/results/macos-2026-12-12-match/fixed.json'
EXPECTED='14f54075666042dd2448d615b369cf89be596f594c6e2868fccef22237ba717a'

def validate(job):
    cmd=job['argv']
    need(len(cmd)==2 and cmd[0]==str(BINARY) and int(cmd[1]) in (1,2,3,4,6,8,12,18),'wrong command')
    n=int(cmd[1])
    out=json.loads(job['value'])
    need(out['checksum']==17465344 and n==out['threads']==len(out['counts']) and
         out['blocks']==sum(out['counts'])==131072 and min(out['counts'])>0,'wrong block split or result')
    ms=out['milestones_ns']
    need(len(ms)==6 and ms==sorted(set(ms)) and 0<ms[0]<ms[-1]<=out['elapsed_ns']
         <(job['end']-job['begin'])*1e9,'wrong timing')
    return out

def metrics(rows,job,code):
    out=validate(job)
    a,b=job['begin'],job['end']
    d=[x for x in rows if a<=x['t']<=b]
    need(d and all(x['mode']==code for x in d),'unexpected code')
    active=lab.window(rows,a,b+6)
    equal=lab.window(rows,a,a+15)
    need(active['updates']>=5 and equal['updates']>=8,'inactive power meter')
    return dict(s=b-a,work_s=out['milestones_ns'][-1]*1e-9,cpu_s=out['cpu_ns']*1e-9,
                J=active['J'],equal_J=equal['J'],base_W=lab.window(rows,a-3,a)['W'],
                C=max(active['peak'],equal['peak']),**recover(rows,a,b))

def run(sequence):
    need(sha(BINARY)==EXPECTED,'check worker build')
    with capture('blocks') as r:
        for key in sequence.split(','):
            code,n=key[0],int(key[1:])
            need(code in 'SHJA' and n in (1,2,3,4,6,8,12,18),'unknown policy or worker count')
            r.settle(code,3.6,61)
            start=max(0,len(r.obs)-43)
            job=r.run([str(BINARY),str(n)],16)
            validate(job)
            r.wait(max(job['end']+6,job['begin']+15)-time.monotonic()+.25)
            data=metrics(r.obs[start:],job,code)
            line(r.log,event='blocks',code=code,threads=n,job=job,metrics=data,digest=sha(BINARY))
            print(key,*(f'{k}={x:.3f}' for k,x in data.items() if x is not None),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('sequence',help='comma separated policy and workers, e.g. S1,H1,H6,S6')
    run(p.parse_args().sequence)
