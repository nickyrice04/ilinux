"""Fresh NumPy process for an ordinary copy, multiply and add sequence."""
from pathlib import Path
import contextlib,json,os,sys,time
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import numpy as np
from eyelinux_arrays import ArrayPool

def run(tag,mib,cycles):
    if tag not in ('B','U','P','T') or (mib,cycles)not in [(512,80),(128,320),(256,8)]:
        raise ValueError('unknown case')
    caller=os.sched_getaffinity(0)
    if caller!=set(range(18)):
        raise ValueError('expected the full CPU set')
    n=mib*1024**2//8
    x=np.arange(n,dtype=np.float64)
    x-=n//2
    x*=1./1024
    y=np.empty_like(x)
    z=np.empty_like(x)
    def check(off,factor):
        # Check every lane in the original and both dependent arrays, in chunks.
        for start in range(0,n,1024**2):
            end=min(n,start+1024**2)
            q=np.arange(start,end,dtype=np.float64)
            q-=n//2
            q*=1./1024
            if not start:q[0]=off
            v=q*factor
            if not (np.array_equal(q,x[start:end]) and np.array_equal(v,z[start:end])
                    and np.array_equal(q+v,y[start:end])):
                raise ValueError('array differs')
    begin=time.monotonic()
    with (contextlib.nullcontext() if tag=='B' else ArrayPool(3 if tag=='T'else 6,spread=tag!='U'))as pool:
        masks=pool.placement if pool else ()
        def cycle(i):
            factor=1.+(i%8)*.125
            x[0]=float(i)
            if pool:
                pool.copyto(y,x)
                pool.scale(z,y,factor)
                pool.add(y,x,z)
            else:
                np.copyto(y,x,casting='no')
                np.multiply(y,factor,out=z)
                np.add(x,z,out=y)
            return factor
        factor=cycle(0)
        check(0,factor)
        ticks=time.process_time()
        a=time.monotonic()
        for i in range(1,cycles+1):
            factor=cycle(i)
            if y[0]!=i*(1+factor):
                raise RuntimeError('incomplete work')
        b=time.monotonic()
        cpu=time.process_time()-ticks
        check(cycles,factor)
    if os.sched_getaffinity(0)!=caller:raise RuntimeError('caller changed')
    print(json.dumps(dict(tag=tag,mib=mib,cycles=cycles,first_and_last=6*n,placement=masks,
        numpy=np.__version__,kernel=b-a,cpu=cpu,setup=a-begin,final=float(y[0]))))
if __name__=='__main__':run(sys.argv[1],int(sys.argv[2]),int(sys.argv[3]))
