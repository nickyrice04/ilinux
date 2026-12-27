"""Offline verification of timing, power, and output consistency."""
import json, math, statistics
from pathlib import Path

def check(ok):
    if not ok: raise ValueError("invalid benchmark or integration mismatch")
def verify(folder):
    summary=json.loads((folder/'summary.json').read_text())
    runs=summary['runs']
    check([r['mode'] for r in runs]==['ordinary','nice','nice12','nice12','nice','ordinary'])
    check(len(set(r['digest'] for r in runs))==1)
    for i,r in enumerate(runs):
        raw=json.loads((folder/f"{i}-{r['mode']}.json").read_text())
        check(raw['row']==r and r['frames']==864 and 0<r['start_c']<65 and r['peak_c']<85)
        probes=raw['probes_ns']
        late=[]
        check(len(probes)==r['probes'] and len(probes)>100)
        for ix, (due,start,finish,k) in enumerate(probes):
            check(0<due<=start<=finish and k==(finish-due)//8333333)
            if ix+1<len(probes):check(probes[ix+1][0]==due+(k+1)*8333333)
            late.append(k)
        check(sum(late)==r['skipped_ticks'])
        for tag,pos in [('response_ms',2),('wake_ms',1)]:
            ys=sorted(v[pos]-v[0] for v in probes)
            for name,f in [('median',.5),('p95',.95),('p99',.99),('max',1)]:
                check(r[tag][name]==round(ys[math.ceil(f*len(ys))-1]/1e6,4))
        rows=raw['thermal_power']
        target=rows[0][0]+r['elapsed']+summary['tail']
        check(rows[-2][0]<=target<=rows[-1][0] and summary['tail']==4)
        t,p,_=rows[-2]
        t1,p1,_=rows[-1]
        rows[-1]=(target,p+(p1-p)*(target-t)/(t1-t),0)
        joules=sum((b[0]-a[0])*(a[1]+b[1])/2 for a,b in zip(rows,rows[1:]))
        check(math.isclose(r['joules'],joules,rel_tol=1e-8))
    print('PASS',folder.name)
    for i in [1,2]:
        for base,other in [(runs[0],runs[i]),(runs[5],runs[5-i])]:
            def delta(v,w):return round((w/v-1)*100,2)
            print(other['mode'],'% changes vs ordinary',dict(
                response_p95=delta(base['response_ms']['p95'],other['response_ms']['p95']),
                response_p99=delta(base['response_ms']['p99'],other['response_ms']['p99']),
                job_s=delta(base['elapsed'],other['elapsed']),joules=delta(base['joules'],other['joules'])))

if __name__=='__main__':
    files=sorted(Path(__file__).parent.glob('run.*/summary.json'))
    if not files: raise SystemExit('No completed jobs')
    for f in files:verify(f.parent)
