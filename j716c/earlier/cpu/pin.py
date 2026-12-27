"""Review native thread placement without changing app priorities or any service."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import *
from analyze import records
CORE_ORDER=[15,14,16,13,17,12,10,3,8,5,9,1,7,4,11,2,6,0]
def run(tasks):
    with acquire():
        sanity()
        with Session('pin') as s:
            for nt,kind,pin in tasks:
                s.rest(.39,lambda q:q['C']<67)
                cpus=CORE_ORDER[:nt] if pin else []
                args=cpubench(nt,kind)
                if cpus:args+=['-c',','.join(map(str,cpus))]
                j=s.run(args,timeout=6)
                out=j['output']
                placement=[list(map(int,v.split('>'))) for v in out['cpus_last_rep'].split(',')]
                if cpus:need(placement==[[i,i]for i in cpus],'failed placement')
                s.record(job=j,cpus=cpus)
            s.rest(1,lambda q:q['C']<64)
            s.done()
def summary():
    groups={}
    for folder in sorted((D/'runs').glob('pin-*')):
        if not (folder/'complete').exists():continue
        rows,m=records(folder)
        for r in rows:
            j=r['job'];v=j['output']
            validate(j['argv'],v)
            k=(v['kernel'],v['threads'],'affinity' if r['cpus'] else 'normal')
            groups.setdefault(k,[]).append(v['aggregate_median'])
    for k,v in sorted(groups.items()):print(*k,len(v),'median %.2f, range %.2f-%.2f'%(statistics.median(v),min(v),max(v)))
if __name__=='__main__':
    signals()
    if len(sys.argv)>1:
        kind,nt=sys.argv[1:3]
        need(kind in ('fma','intmix','sgemm') and int(nt) in (1,6,12,18),'check kernel and workers')
        run([(int(nt),kind,c=='P')for c in sys.argv[3]])
    summary()
