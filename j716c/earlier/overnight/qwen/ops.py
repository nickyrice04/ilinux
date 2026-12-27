"""Smoke-test production layer shapes with generated buffers (no trained tensors)."""
from pathlib import Path
import sys,time,json
import numpy as np
import mlx.core as mx
ROOT=Path.home() # HOME is deliberately isolated by the controller
SOURCE=Path(__file__).resolve().parents[4]/'eyelinux/benchmarks/eyelinux/qwen4'
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(SOURCE))
import network as net
from network import Decoder
def emit(**kw):
    print(json.dumps(kw,allow_nan=False),flush=True)
def generate():
    rng=np.random.default_rng(8169)
    bf=mx.bfloat16
    def norm(dims,factor):
        return mx.array(rng.standard_normal(dims,dtype=np.float32)*factor).astype(bf)
    d=object.__new__(Decoder)
    d.w={};d.quant_groups={};d.pad_decode=False;d.reset()
    def packed(name,rows,cols,experts=None):
        dims=(() if experts is None else (experts,))+(rows,)
        d.quant_groups[name]=64
        w=rng.integers(0,1<<32,size=dims+(cols//4,),dtype=np.uint32)
        d.w[name+'.weight']=mx.array(w)
        # Non-zero means and random data make missing/invalid rows apparent.
        scale=(cols**-.5)/94
        d.w[name+'.scales']=mx.full(dims+(cols//64,),scale,dtype=bf)
        d.w[name+'.biases']=mx.full(dims+(cols//64,),-127.5*scale,dtype=bf)
        mx.eval(d.w[name+'.weight'],d.w[name+'.scales'],d.w[name+'.biases'])
    def ones(n):return mx.ones((n,),bf)
    d.w['hc_norm.weight']=ones(8192)
    packed('input_mix_weight_down',256,8192);packed('input_mix_weight_up',8192,256)
    packed('block_inject_weight',4,8192)
    d.w['lin.conv1d.weight']=norm((8192,4,1),.35)
    d.w['lin.A_log']=norm((32,),.3);d.w['lin.dt_bias']=norm((32,),.2)
    d.w['lin.norm.weight']=ones(128)
    for k,m,n in [('in_proj_qkv',8192,2048),('in_proj_a',32,2048),('in_proj_b',32,2048),
                  ('in_proj_z',4096,2048),('out_proj',2048,4096)]:packed('lin.'+k,m,n)
    for k,m,n in [('q_proj',8192,2048),('k_proj',512,2048),('v_proj',512,2048),('o_proj',2048,4096)]:
        packed('att.'+k,m,n)
    d.w['att.q_norm.weight']=ones(256);d.w['att.k_norm.weight']=ones(256)
    d.w['ple.conv1d.weight']=norm((8192,4,1),.15)
    for k in ('query','key','conv'):d.w['ple.norm_'+k+'.weight']=ones(8192)
    packed('ple.key_proj',8192,2048);packed('ple.value_proj',2048,2048)
    d.w['gate.weight']=norm((256,2048),.02)
    packed('shared_expert_gate',1,2048)
    for prefix,e in [('shared_expert.',None),('switch_mlp.',256)]:
        for k,m,n in [('up_proj',512,2048),('gate_proj',512,2048),('down_proj',2048,512)]:
            packed(prefix+k,m,n,e)
    mx.eval(d.w)
    return d,norm

def bench(mode,shape='base'):
    mx.set_default_device(mx.gpu if mode=='gpu' else mx.cpu)
    if hasattr(mx,'set_cache_limit'):mx.set_cache_limit(512<<20)
    emit(mode=mode,route=bool(getattr(net.gated_delta_update,'_omarchy_route',False)),
         gdn=hasattr(mx.fast,'gated_delta_update'),shape=shape)
    d,norm=generate()
    if shape=='accurate':
        from cpu import prepare
        prepare(d)
        shape='base' 
    def check(name,call):
        print(json.dumps({'op':name,'B':batch,'T':n}),flush=True)
        start=time.perf_counter()
        ret=call()
        mx.eval(ret)
        latency=(time.perf_counter()-start)*1e3
        vals=ret if type(ret) is tuple else (ret,)
        for i,v in enumerate(vals):
            a=np.asarray(v.astype(mx.float32)).copy().reshape(-1)
            if not np.isfinite(a).all() or not np.any(a):raise ValueError('invalid '+name)
            emit(name=name,index=i,B=batch,T=n,dtype=str(v.dtype),shape=v.shape,
                 rms=float(np.mean(a*a)**.5),mean=float(np.mean(a)),ms=round(latency,3),
                 samples=[float(x) for x in a[::max(1,len(a)//128)][:128]])
        return ret
    sizes={'base':[(1,8),(1,1),(1,1)],'long':[(1,128),(1,1)],'batch':[(4,16),(4,1)]}[shape]
    pos=0
    for batch,n in sizes:
        x=norm((batch,n,8192),.75);y=norm((batch,n,2048),.5)
        mx.eval(x,y)
        check('streams',lambda:d.read_streams('',x))
        check('lexical',lambda:d.inject_lexical('ple.',x,y))
        check('gdn',lambda:d.gdn('lin.',y))
        check('attend',lambda:d.attend('att.',y,pos))
        check('experts',lambda:d.experts('',y))
        pos+=n
    emit(done=True)
if __name__=='__main__':bench(*sys.argv[1:])
