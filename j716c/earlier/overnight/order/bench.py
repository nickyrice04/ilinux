"""Direct differential tests against the scalar-order kernel with generated data."""
import sys,time,statistics as st,json
from pathlib import Path
import numpy as np
import mlx.core as mx
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here.parent),str(here.parents[1]/'qwen')]
from verified import require
from q8 import adapt as direct
from order import adapt as ordered

def emit(**row):print(json.dumps(row,allow_nan=False),flush=True)
def test():
    mx.set_default_device(mx.gpu)
    mx.set_cache_limit(512<<20)
    base,path,_=direct.get('x')
    sorted_op,sha=ordered.load()
    rng=np.random.default_rng(78209)
    def rand(shape,a):return mx.array(rng.standard_normal(shape,dtype=np.float32)*a).astype(mx.bfloat16)
    for k,n in [(2048,512),(512,2048)]:
        w=mx.array(rng.integers(0,1<<32,size=(256,n,k//4),dtype=np.uint32))
        s=rand((256,n,k//64),.0002)
        z=rand(s.shape,.024)
        mx.eval(w,s,z)
        for length in (1,9,40,127,128,512,513):
            x=rand((1,length+1,8 if k==512 else 1,1,k),.8)[:,1:]
            ids=rng.integers(0,256,size=(1,length+1,8),dtype=np.uint32)
            ids[0,1,:]=[0,255,0,0,255,0,5,1]
            if length>200:ids[0,51:61,:]=17
            indices=mx.array(ids)[:,1:]
            schedule=ordered.prepare(indices)
            mx.eval(x,indices,schedule)
            for a,permutation in schedule:
                v=np.asarray(permutation).flatten()
                require(np.array_equal(np.sort(v),np.arange(len(v))) and
                        np.array_equal(np.asarray(a).flatten()[v],np.sort(np.asarray(a).flatten())),'bad sort')
            def run(tile):
                u=time.perf_counter_ns()
                if tile==0:
                    items=[base(x[:,i:i+512],w,s,z,indices[:,i:i+512],*path) for i in range(0,length,512)]
                    y=items[0] if len(items)==1 else mx.concatenate(items,axis=1)
                else:
                    # Charge the full permutation here. It is reused in the model.
                    y=ordered.apply(sorted_op,tile,w,s,z,x,ordered.prepare(indices))
                mx.eval(y)
                elapsed=(time.perf_counter_ns()-u)*.001
                return np.asarray(y.astype(mx.float32)).copy(),elapsed
            ref,_=run(0)
            require(ref.shape==(1,length,8,1,n) and np.isfinite(ref).all(),'invalid reference')
            times={i:[] for i in (0,1,2,4)}
            for index in range(5 if length in (40,127,128,512) else 1):
                order=list(times)
                for tile in order[index%4:]+order[:index%4]:
                    y,t=run(tile)
                    agree=np.array_equal(ref,y)
                    if not agree:emit(direction=k,length=length,tile=tile,match=float(np.mean(y==ref)))
                    require(agree,'output changed')
                    if index>0:times[tile].append(t)
            emit(direction=k,length=length,match=True,values=int(ref.size),
                 median_us={m:round(st.median(r),1) for m,r in times.items() if r})
        del w,s,z
    emit(done=True,sha=sha,peak=mx.get_peak_memory()>>20)
if __name__=='__main__':test()
