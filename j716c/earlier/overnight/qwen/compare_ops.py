"""Compare diagnostic summaries. A finite sample check alone does not validate output quality."""
import json,sys,math
from pathlib import Path
from statistics import mean
root=Path.home()/'eyelinux/build/match/raw'
def read(case):
    a=[json.loads(x) for x in (root/case/'check.out').read_text().splitlines() if x.startswith('{')]
    assert a[-1]['done']
    return [v for v in a if 'samples' in v]
def compare(control,test):
    rows=read(control);other=read(test)
    worst={}
    for a,b in zip(rows,other,strict=True):
        assert all(a[k]==b[k] for k in ('name','index','B','T','shape'))
        x=a['samples'];y=b['samples'];assert len(x)==len(y)==128 or len(x)==len(y) and len(x)>0
        diff=mean((u-v)**2 for u,v in zip(x,y))**.5/a['rms']
        assert math.isfinite(diff)
        err=abs(a['rms']-b['rms'])/a['rms']
        print(a['name'],a['T'],a['index'],'%.3f / %.3f ms'%(a['ms'],b['ms']),'sample rel RMS %.5g'%diff,'full norm delta %.5g'%err)
        worst[a['name']]=max(worst.get(a['name'],0),err,diff)
    print(worst)
if __name__=='__main__':compare(*sys.argv[1:])
