"""Combine two compatible affine projections in memory on generated data."""
from pathlib import Path
import sys,time
import mlx.core as mx
import mlx.nn as nn
sys.path.insert(0,str(Path(__file__).resolve().parent))
from ops import generate,emit
from tune import test

def join(layer,stem,remove=False):
    keys=('up_proj','gate_proj')
    groups=[layer.quant_groups[stem+k] for k in keys]
    if groups[0]!=groups[1] or groups[0] not in (64,128):
        raise ValueError('incompatible group sizes')
    name=stem+'up_gate'
    if name in layer.quant_groups:raise ValueError('already packed')
    packed={}
    for suffix in ('.weight','.scales','.biases'):
        arrays=[layer.w[stem+k+suffix] for k in keys]
        dtype=mx.uint32 if suffix=='.weight' else mx.bfloat16
        cols=512 if suffix=='.weight' else 2048//groups[0]
        shape=((256,) if stem.endswith('switch_mlp.') else ())+(512,cols)
        if not all(x.dtype==dtype and x.shape==shape for x in arrays):
            raise ValueError('other projection layout')
        packed[name+suffix]=mx.concatenate(arrays,axis=-2)
    mx.eval(packed)
    layer.w.update(packed)
    layer.quant_groups[name]=groups[0]
    if remove:
        for key in keys:
            for suffix in ('.weight','.scales','.biases'):del layer.w[stem+key+suffix]
            del layer.quant_groups[stem+key]

def pair(layer,stem,a,indices=None):
    up,gate=mx.split(layer.project(stem+'up_gate',a,indices),2,axis=-1)
    return layer.project(stem+'down_proj',up*nn.silu(gate),indices)

def merged(layer,p,x):
    scores=layer.project(p+'gate',x.astype(mx.float32))
    ids=mx.argpartition(-scores,kth=7,axis=-1)[...,:8]
    weights=mx.softmax(mx.take_along_axis(scores,ids,axis=-1),axis=-1)
    shared=pair(layer,p+'shared_expert.',x)*mx.sigmoid(layer.project(p+'shared_expert_gate',x))
    routed=pair(layer,p+'switch_mlp.',x[...,None,None,:],ids).squeeze(-2)
    return shared+(routed*weights[...,None]).sum(-2).astype(x.dtype)

def bench():
    mx.set_default_device(mx.gpu)
    mx.set_cache_limit(768<<20)
    d,norm=generate()
    start=time.perf_counter()
    join(d,'shared_expert.')
    join(d,'switch_mlp.')
    emit(init_ms=(time.perf_counter()-start)*1000,active_MiB=mx.get_active_memory()>>20)
    for b,n,c in ((1,1,12),(4,1,8),(1,39,2),(1,128,1)):
        inputs=[norm((b,n,2048),.68) for _ in range(c)]
        mx.eval(inputs)
        test('join-'+str(c),b,n,lambda:mx.stack([d.experts('',x) for x in inputs]),
             lambda:mx.stack([merged(d,'',x) for x in inputs]))
    emit(done=True)
if __name__=='__main__':bench()
