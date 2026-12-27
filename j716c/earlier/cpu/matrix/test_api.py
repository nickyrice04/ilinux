import sys,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np
import eyelinux_sgemm as api
from concurrent.futures import ThreadPoolExecutor
def go(seed):
    g=np.random.default_rng(seed)
    f=lambda *s:g.normal(size=s).astype('f')
    tests=0
    for m,k,n in [(32,16,32),(96,80,64),(512,96,96),(64,512,192),(224,160,320),(320,144,352),(256,256,256),(800,576,640)]:
        a=f(3,m,k);b=f(3,k,n)
        a.flags.writeable=False;b.flags.writeable=False
        for x,y in [(a,b),(a[0],b),(a,b[0]),(a[0],b[0])]:
            u=x.astype('d')@y.astype('d')
            for w in (0,1,5,12,18):
                r=api.matmul(x,y,workers=w)
                assert r.dtype==np.dtype('f') and u.shape==r.shape
                np.testing.assert_allclose(r,u,rtol=0,atol=.00021)
                if w==0:t=r
                else:assert np.array_equal(t,r)
                tests+=1
    return tests
if __name__=='__main__':
    a=np.ones((256,256),'f')
    assert np.array_equal(api.matmul(a,a),256*a)
    for x,y,w in [(a[:,::2],a,0),(a,a.T,0),(a.astype('d'),a,0),(a,a,-1),(a,a,19),(a[:0],a,0),
                  (a[:255],a,0),(a,a[:16],0),(a,a,True),(np.stack((a,a)),a[None],1),
                  (a.byteswap().view(a.dtype.newbyteorder()),a,1)]:
        try:api.matmul(x,y,workers=w)
        except (TypeError, ValueError):pass
        else:raise AssertionError('invalid input accepted')
    with ThreadPoolExecutor(2) as pool:
        print(sum(pool.map(go,[9,78])),'valid calls agree across worker counts and float64 reference within tolerance')
