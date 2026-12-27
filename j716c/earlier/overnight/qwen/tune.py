"""Compare repeated operations with the same synthetic one-layer weights, not a trained model."""
from pathlib import Path
import sys,statistics as st,time,json
import numpy as np
import mlx.core as mx
sys.path.insert(0,str(Path(__file__).resolve().parent))
from ops import generate,emit
from preflight import ordered_experts

def test(name,b,n,aa,bb):
    control=None
    times={'A':[],'B':[]}
    errors=[]
    for index,k in enumerate('ABABBABAAB'):
        t=time.perf_counter()
        result=(aa if k=='A' else bb)()
        mx.eval(result)
        ms=(time.perf_counter()-t)*1e3
        array=np.asarray(result.astype(mx.float32)).copy()
        assert np.isfinite(array).all() and np.any(array)
        if control is None:control=array
        assert array.shape==control.shape
        err=float(np.linalg.norm(array-control)/np.linalg.norm(control))
        if k=='A' and err:raise ValueError(name+' nonrepeatable control')
        if k=='B':errors.append(err)
        if index>1:times[k].append(ms)
    emit(test=name,batch=b,length=n,raw_ms=times,medians={k:st.median(x) for k,x in times.items()},
         relative=max(errors),agree=all(e==0 for e in errors))

def main(mode,kind='compare'):
    mx.set_default_device(mx.gpu if mode=='gpu' else mx.cpu)
    mx.set_cache_limit(512<<20)
    d,norm=generate()
    if kind=='compare':
        for b,n in ((1,1),(1,8),(1,32),(1,128),(1,256),(4,32)):
            x=norm((b,n,2048),.5)
            mx.eval(x)
            test('experts',b,n,lambda:d.experts('',x),lambda:ordered_experts(d,'',x))
        stem='block_inject_weight'
        for suffix in ('.weight','.scales','.biases'):
            d.w[stem+'.wide'+suffix]=mx.tile(d.w[stem+suffix],(2,1))
        d.quant_groups[stem+'.wide']=d.quant_groups[stem]
        mx.eval(d.w)
        x=norm((1,1,8192),1.)
        mx.eval(x)
        def gates(p):
            return mx.stack([d.project(p,x)[...,:4] for i in range(80)])
        test('gates-80',1,1,lambda:gates(stem),lambda:gates(stem+'.wide'))
    else:raise ValueError('test')
    emit(done=True)
if __name__=='__main__':main(*sys.argv[1:])
