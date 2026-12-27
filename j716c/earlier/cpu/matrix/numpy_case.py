"""Compare the opt-in matrix function with NumPy's own @ on changing dense inputs."""
from pathlib import Path
import sys,os,time,json,statistics as st,hashlib
method,nthreads,shape,cycles=sys.argv[1:]
nthreads=int(nthreads)
cycles=int(cycles)
if method not in ('numpy','local') or not 0<=nthreads<=18 or not 1<=cycles<=1200:raise ValueError()
if nthreads:os.environ['OPENBLAS_NUM_THREADS']=str(nthreads) if method=='numpy' else '1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from eyelinux_sgemm import matmul
rng=np.random.default_rng(124)
if shape=='batched':sizes=[(32,256,256),(32,256,256)]
elif shape=='large':sizes=[(1024,1024)]*2
elif shape=='shared':sizes=[(32,256,256),(256,256)]
else:raise ValueError()
a,b=[rng.integers(-31,32,size=d,dtype=np.int16).astype(np.float32)*(1/32)for d in sizes]
# Small dyadic inputs are exactly representable all the way through each dot
# product, even for distinct BLAS summation orders. Also check non-dyadic in test_api.py.
mul=(lambda a,b:a@b) if method=='numpy' else (lambda a,b:matmul(a,b,workers=nthreads))
y=mul(a,b)
expected=hashlib.sha256(memoryview(y)).hexdigest()
y=None
starts=time.monotonic()
check=0.
for i in range(cycles):
    # Change one column of A in place by an exactly reversible sign flip.
    a[...,i%a.shape[-1]]*=-1
    y=mul(a,b)
    check+=float(y.reshape(-1)[(i*50021)%y.size])
    a[...,i%a.shape[-1]]*=-1
ends=time.monotonic()
print(json.dumps(dict(method=method,threads=nthreads,shape=shape,cycles=cycles,init=expected,
   check=check,digest=hashlib.sha256(memoryview(y)).hexdigest(),begin=starts,end=ends,s=ends-starts,
   gflops=2.*cycles*a.size*b.shape[-1]*1e-9/(ends-starts),numpy=np.__version__)))
