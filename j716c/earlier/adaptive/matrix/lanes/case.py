"""The changing-input matrix fixture, with pool startup and teardown in the timer."""
import os,sys,hashlib,json,time,contextlib
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
def trial(method,shape,loops,workers):
    assert method in ('plain','pool','numpy') and 1<=workers<=18 and 1<=loops<=8192
    os.environ['OPENBLAS_NUM_THREADS']=str(workers if method=='numpy' else 1)
    import numpy as np
    from eyelinux_sgemm import matmul,MatmulPool
    dims={'batched':[(32,256,256)]*2,'shared':[(32,256,256),(256,256)],
          'large':[(1024,1024)]*2,'middle':[(512,512)]*2,
          'wide':[(512,1024),(1024,2048)],'small':[(256,256)]*2}
    rng=np.random.default_rng(124)
    a,b=[rng.integers(-31,32,size=dim,dtype=np.int16).astype(np.float32)*(1/32) for dim in dims[shape]]
    # All partial sums are multiples of 1/1024 and their absolute values are bounded by K.
    # The ordinary control does exactly the same amount of work and changes the same columns.
    def simple(u,v):
        return u@v if method=='numpy' else matmul(u,v,workers=workers)
    def get():
        return MatmulPool(workers,spread=True) if method=='pool' else contextlib.nullcontext(simple)
    def digest(x):
        return hashlib.sha256(memoryview(x)).hexdigest()
    with get() as multiply:
        initial=digest(multiply(a,b))
    before=time.monotonic()
    cpu0=time.process_time()
    check=0.
    with get() as multiply:
        for i in range(loops):
            idx=i%a.shape[-1]
            a[...,idx]*=-1
            y=multiply(a,b)
            check+=float(y.reshape(-1)[(i*50021)%y.size])
            a[...,idx]*=-1
    cpu=time.process_time()-cpu0
    elapsed=time.monotonic()-before
    ops=2*loops*a.size*b.shape[-1]
    return dict(method=method,shape=shape,loops=loops,workers=workers,init=initial,digest=digest(y),
                check=check,begin=before,s=elapsed,ops=ops,gflops=ops*1.e-9/elapsed,cpu=cpu,numpy=np.__version__)
if __name__=='__main__':
    print(json.dumps(trial(sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4])),allow_nan=False))
