"""Evaluate the selected Vulkan wheel's decode-only GDN helpers before using real weights."""
from pathlib import Path
import sys,time,statistics as st
import mlx.core as mx

def single(model,p,x,mode):
    if x.shape[1]!=1 or p not in model.cache:raise ValueError('requires a prior prefill')
    conv,state=model.cache[p]
    qkv=model.project(p+'in_proj_qkv',x)
    w=model.w[p+'conv1d.weight']
    a=model.project(p+'in_proj_a',x)
    b=model.project(p+'in_proj_b',x)
    log,bias=model.w[p+'A_log'],model.w[p+'dt_bias']
    if mode=='raw':
        from network import causal
        y,conv=causal(qkv,w,conv)
    elif mode=='conv':
        y,conv=mx.fast.gdn_conv_update(conv,qkv,w,True)
    elif mode=='norm':
        y,conv=mx.fast.gdn_conv_update(conv,qkv,w,True,2048,1/128,128**-.5,1e-6/128)
    elif mode=='delta':
        y,state,conv=mx.fast.gdn_conv_delta_update(conv,qkv,w,a,b,log,bias,state,
                                                  2048,1/128,128**-.5,1e-6/128)
    else:raise ValueError('GDN route')
    if mode!='delta':
        q,k,v=(t.reshape(x.shape[0],1,-1,128) for t in mx.split(y,[2048,4096],axis=-1))
        if mode!='norm':
            q=mx.fast.rms_norm(q,None,1e-6/128)/128
            k=mx.fast.rms_norm(k,None,1e-6/128)*(128**-.5)
        y,state=mx.fast.gated_delta_update_raw(q,k,v,a,b,log,bias,state)
    model.cache[p]=conv,state
    y=mx.fast.rms_norm(y,model.w[p+'norm.weight'],1e-6).flatten(-2)
    gate=mx.sigmoid(model.project(p+'in_proj_z',x).astype(mx.float32))
    return model.project(p+'out_proj',(y*gate).astype(x.dtype))

def bench():
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'qwen'))
    from fastpath import delta
    from ops import generate,emit
    import numpy as np
    mx.set_default_device(mx.gpu)
    mx.set_cache_limit(512<<20)
    m,norm=generate()
    stem='lin.'
    for batch,count in ((1,12),(4,6)):
        m.reset()
        prefix=m.gdn(stem,norm((batch,16,2048),.7))
        inputs=[norm((batch,1,2048),.42) for _ in range(count)]
        initial=m.cache[stem]
        mx.eval(prefix,initial,inputs)
        funcs=['baseline','raw','conv','norm','delta','scoped']
        times={k:[] for k in funcs}
        records={}
        for r in range(7):
            for k in funcs[r:]+funcs[:r]:
                m.cache[stem]=initial
                if not r:emit(route=k,batch=batch)
                start=time.perf_counter()
                out=[m.gdn(stem,x) if k=='baseline' else delta(m,stem,x) if k=="scoped" else single(m,stem,x,k) for x in inputs]
                ended=m.cache[stem]
                mx.eval(out,ended)
                if r:times[k].append(1e6*(time.perf_counter()-start)/count)
                fields=[np.asarray(mx.stack(out).astype(mx.float32)).copy()]
                fields.extend(np.asarray(t.astype(mx.float32)).copy() for t in ended)
                if any(not np.isfinite(x).all() for x in fields):raise ValueError('nonfinite')
                if any(not np.array_equal(x,y) for x,y in zip(records.setdefault(k,fields),fields)):
                    raise ValueError('inconsistent GDN output '+k)
        for k in funcs:
            ref=records['baseline']
            rel=[float(np.linalg.norm(x-y)/np.linalg.norm(y)) for x,y in zip(records[k],ref)]
            emit(name=k,batch=batch,steps=count,median_us=st.median(times[k]),relative=rel,
                 equal=all(np.array_equal(x,y) for x,y in zip(records[k],ref)),raw=times[k])
    emit(done=True)
if __name__=='__main__':bench()
