"""Measure CPU matrix products through Python, including dispatch and allocation costs."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from lab import *
from analyze import records,medians
PYTHON=Path.home()/'eyelinux/build/night/qvk/bin/python'
def verify(argv,o):
    need(tuple(map(str,(o['method'],o['threads'],o['shape'],o['cycles'])))==tuple(argv[-4:]),'command')
    count=o['cycles']*(2**31 if o['shape']=='large' else 2**30)
    need(o['numpy']=='2.5.5' and o['s']>0 and o['end']-o['begin']==o['s'] and
         math.isclose(o['gflops']*o['s'],count*1e-9),'measurement')
    need(all(len(o[k])==64 for k in ('digest','init')) and math.isfinite(o['check']),'output')
    return o['init'],o['digest'],o['check']
def run(shape,cycles,threads=None,second=None):
    modes=[('numpy',t) for t in (0,1,3,6,12)]+[('local',t) for t in (0,1,3,6,12,18)]
    if threads is not None:
        modes=[('numpy',threads) if x=='A'else ('local',second)for x in 'ABBABAAB']
    tag='pythonmm' if threads is not None else 'numpy'
    with acquire():
        sanity()
        answers=set()
        with Session(tag)as s:
            for kind,nt in modes:
                s.rest(.2 if tag=='numpy'else 3,lambda q:q['C']<64)
                args=list(map(str,(PYTHON,'-I','-B',HERE/'numpy_case.py',kind,nt,shape,cycles)))
                j=s.run(args,timeout=17,validator=verify)
                v=j['output']
                answers.add(verify(args,v));need(len(answers)==1,'different FP32 output')
                energy=None
                if tag=='pythonmm':
                    s.rest(6.2)
                    energy=window(s.rows,j['begin'],j['end']+6)
                s.record(job=j,system=energy)
                print(kind,nt,round(v['s'],4),round(v['gflops'],2),'GFLOP/s',round(energy['J'],2)if energy else '',flush=True)
            s.rest(.1,lambda q:q['C']<64)
            s.done()
    summary(s.folder)
def summary(folder):
    rows,meter=records(folder)
    ref=set();stats={};labels=[]
    for r in rows:
        j=r['job'];v=j['output']
        ref.add((verify(j['argv'],v),v['shape'],v['cycles']))
        need(j['begin']<=v['begin']<v['end']<=j['end'] and len(ref)==1,'timing or result mismatch')
        row=dict(s=v['s'],gflops=v['gflops'],wall=j['end']-j['begin'])
        labels.append(v['method'][0])
        if r['system']:
            w=window(meter,j['begin'],j['end']+6)
            need(w==r['system'] and w['updates']>=6,'bad integration')
            row.update(J=w['J'],peak=w['peak'],pre_W=window(meter,j['begin']-2.5,j['begin'])['W'])
        k=v['method']+str(v['threads'])
        stats.setdefault(k,[]).append(row)
    if folder.name.startswith('pythonmm-'):need(''.join(labels)=='nllnlnnl','unexpected order')
    result=dict(identity=ref.pop(),medians={k:medians(v)for k,v in stats.items()},all_runs=stats)
    (folder/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
if __name__=='__main__':
    signals()
    if sys.argv[1]=='--report':print(summary(Path(sys.argv[2]))['medians'])
    else:run(sys.argv[1],*map(int,sys.argv[2:]))
