"""Exercise the optional placement without changing the dedicated caller mask."""
import functools,os,sys,time
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import test_team
from test_team import np,must_fail
from eyelinux_sgemm import MatmulPool,matmul

def run():
    assert __debug__
    allowed=os.sched_getaffinity(0)
    lanes=[2,8,15,4,9,16,3,11,14,0,10,17,5,6,13,1,7,12]
    assert allowed==set(lanes)
    tasks=Path('/proc/self/task')
    fixture=np.ones((3,128,128),dtype='f')
    expected=matmul(fixture,fixture,workers=1)
    for bad in [0,1,None,'true',b'no']:
        must_fail(ValueError,functools.partial(MatmulPool,3,spread=bad))
    for n in [3,6,9,12,18]:
        before={int(k.name)for k in tasks.iterdir()}
        with MatmulPool(n,spread=True) as p:
            assert np.array_equal(p(fixture,fixture),expected)
            ids={int(k.name)for k in tasks.iterdir()}-before
            masks=[os.sched_getaffinity(i)for i in ids]
            assert len(ids)==n and all(len(x)==1 for x in masks)
            assert set.union(*masks)==set(lanes[:n])
            assert os.sched_getaffinity(0)==allowed
            # Refuse if a later caller cannot access all of these workers.
            try:
                reduced=allowed-{lanes[0]}
                os.sched_setaffinity(0,reduced)
                must_fail(RuntimeError,functools.partial(MatmulPool,n,spread=True))
                must_fail(RuntimeError,p,fixture,fixture)
                assert os.sched_getaffinity(0)==reduced
            finally:os.sched_setaffinity(0,allowed)
            assert np.array_equal(p(fixture,fixture),expected)
        time.sleep(.03)
        assert not ({int(k.name)for k in tasks.iterdir()}&ids)
    test_team.MatmulPool=functools.partial(MatmulPool,spread=True)
    test_team.suite()
    assert os.sched_getaffinity(0)==allowed
    print('Verified worker placement, sleeping, rejected restrictions, and caller preservation.')
if __name__=='__main__':run()
