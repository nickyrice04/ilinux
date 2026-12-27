"""Independent FP64 CPU references for packed projections. Generated, never trained data."""
import sys,json
import numpy as np
import mlx.core as mx
def bf(a):
    raw=np.asarray(a,dtype=np.float32).view(np.uint32).copy()
    raw+=0x7fff+((raw>>16)&1)
    return (raw&np.uint32(0xffff0000)).view(np.float32)
def rand(rng,shape,scale):return bf(rng.standard_normal(shape,dtype=np.float32)*scale)
def packed(rng,rows,cols,group,experts=None):
    shape=(() if experts is None else (experts,))+(rows,)
    u=rng.integers(0,256,size=shape+(cols,),dtype=np.uint8)
    s=bf(rng.uniform(.0001,.0012,size=shape+(cols//group,)))
    b=bf(-rng.uniform(110,145,size=s.shape)*s)
    # Build float64 weights directly from each little-endian 8-bit element.
    weights=(u.astype(np.float64).reshape(*s.shape,group)*s[...,None]+b[...,None]).reshape(u.shape)
    return u.view('<u4'),s,b,weights
ACCURATE=False
def mlx(a):
    f=mx.array(a.astype(np.float32))
    return f if ACCURATE else f.astype(mx.bfloat16)
def error(name,got,exact,**meta):
    y=np.asarray(got.astype(mx.bfloat16).astype(mx.float32))
    assert exact.shape==y.shape and np.isfinite(y).all()
    denom=np.linalg.norm(exact)
    print(json.dumps(dict(name=name,**meta,rel=float(np.linalg.norm(y-exact)/denom),
                          rounded=float(np.linalg.norm(bf(exact)-exact)/denom),
                          maxabs=float(np.max(np.abs(y-exact)))),allow_nan=False),flush=True)
def main(mode,accurate=False):
    global ACCURATE
    ACCURATE=accurate
    mx.set_default_device(mx.gpu if mode=='gpu' else mx.cpu)
    rng=np.random.default_rng(23412)
    for m,k,t,group in [(4,8192,1,64),(8,8192,1,64),(128,2048,1,64),(256,512,32,64),
                         (128,512,1,32),(512,2048,1,64),(128,2048,16,64),(128,512,128,64)]:
        u,s,b,w=packed(rng,m,k,group)
        x=rand(rng,(t,k),.8)
        ref=x.astype(np.float64)@w.T
        got=mx.quantized_matmul(mlx(x),mx.array(u.copy()),mlx(s),mlx(b),group_size=group,bits=8)
        error('matmul',got,ref,m=m,k=k,t=t,group=group)
    for m,k,t in [(512,2048,1),(512,512,8),(64,512,64)]:
        u,s,b,w=packed(rng,m,k,64,experts=8)
        x=rand(rng,(t,k),.65)
        ix=rng.integers(0,8,size=(t,8),dtype=np.uint32)
        ref=np.empty((t,8,m),dtype=np.float64)
        for e in range(8):
            p,q=np.where(ix==e)
            ref[p,q]=x[p].astype(np.float64)@w[e].T
        xx=mlx(x.reshape(t,1,1,k))
        uu=mx.array(u.copy())
        ss=mlx(s);bb=mlx(b)
        got=mx.gather_qmm(xx,uu,ss,bb,rhs_indices=mx.array(ix),group_size=64,bits=8)
        error('unsorted',got.squeeze(-2),ref,m=m,k=k,t=t)
        order=np.argsort(ix.ravel(),kind='stable')
        sorted_ix=ix.ravel()[order].copy()
        got=mx.gather_qmm(mlx(x[order//8,None,:]),uu,ss,bb,rhs_indices=mx.array(sorted_ix),
                          sorted_indices=True,group_size=64,bits=8)
        error('sorted',got.squeeze(-2),ref.reshape(-1,m)[order],m=m,k=k,t=t)
    print(json.dumps(dict(done=True)),flush=True)
if __name__=='__main__':main(sys.argv[1],len(sys.argv)>2)
