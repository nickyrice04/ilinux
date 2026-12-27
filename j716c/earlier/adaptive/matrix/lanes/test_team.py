import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import sys,time,contextlib,multiprocessing,copy,pickle,threading,gc,weakref
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parent))
from eyelinux_sgemm import matmul,MatmulPool
import numpy as np

def must_fail(error,call,*args):
    try:call(*args)
    except error:return
    raise AssertionError('unexpectedly accepted')
def suite():
    rng=np.random.default_rng(450)
    count=0
    a=np.ones((64,64),dtype='f')
    for w in [0,-1,19,2.5,True,'2']:must_fail(ValueError,MatmulPool,w)
    for n in (1,2,5,12,18):
        with MatmulPool(n) as pool:
            for m,k,width in [(32,16,32),(64,512,192),(96,80,64),(320,144,352),
                              (512,96,96),(224,160,320),(256,256,256),(800,576,640)]:
                x,y=[rng.normal(size=v).astype('f')for v in ((3,m,k),(3,k,width))]
                x.flags.writeable=y.flags.writeable=False
                for l,r in ((x,y),(x[0],y),(x,y[0]),(x[0],y[0])):
                    z=pool(l,r)
                    assert z.flags['OWNDATA'] and z.dtype==np.dtype('float32')
                    assert np.array_equal(z,matmul(l,r,workers=n))
                    np.testing.assert_allclose(z,l.astype('d')@r.astype('d'),atol=.00021,rtol=0)
                    count+=1
            for p,q in [(a.T,a),(a[:,::2],a),(a.astype('d'),a),(a[:31],a),(a,a[:32]),
                        (a[None],np.stack((a,a))),(a[:0],a),(a,False)]:
                must_fail((TypeError,ValueError),pool,p,q)
            for f in (pickle.dumps,copy.copy,copy.deepcopy):
                must_fail(TypeError,f,pool)
        pool.close()
        must_fail(RuntimeError,pool,a,a)
    # A short-lived pool shared by callers must not leak a thread or an array.
    u=Path('/proc/self/task')
    baseline=len(list(u.iterdir()))
    with MatmulPool(6) as p,MatmulPool(4) as q:
        x=rng.normal(size=(11,96,128)).astype('f')
        y=rng.normal(size=(128,160)).astype('f')
        expected=matmul(x,y,workers=1)
        def work(k):
            return all(np.array_equal((p if (k+i)%3 else q)(x,y),expected)for i in range(84))
        with ThreadPoolExecutor(max_workers=6)as t:assert all(t.map(work,range(6)))
        first=time.process_time()
        time.sleep(.24)
        idle=time.process_time()-first
        assert idle<.025
        # The child must reject inherited handles before taking an inherited lock.
        def child():
            must_fail(RuntimeError,p,x,y)
            must_fail(RuntimeError,p.close)
        proc=multiprocessing.get_context('fork').Process(target=child)
        proc.start();proc.join(8)
        if proc.is_alive():
            proc.kill();proc.join()
            raise AssertionError('inherited lock wait')
        assert proc.exitcode==0
    for _ in range(25):
        pool=MatmulPool(4)
        assert np.array_equal(pool(a,a),a*64)
        ref=weakref.ref(pool)
        del pool
        assert ref() is None
    gc.collect()
    time.sleep(.08)
    assert len(list(u.iterdir()))<=baseline
    print(count,'direct comparisons and 504 concurrent products passed, idle CPU seconds',round(idle,6))
if __name__=='__main__':suite()
