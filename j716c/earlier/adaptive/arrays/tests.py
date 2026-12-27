"""No GPU, desktop control, external files or network."""
import concurrent.futures as futures, os, sys, unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import eyelinux_arrays as m

class Arrays(unittest.TestCase):
    def test_exact(self):
        rng=np.random.default_rng(514)
        total=0
        caller=os.sched_getaffinity(0)
        # Lower the dispatch threshold only in this test process for many unusual lengths.
        with patch.object(m,'CUTOFF',0):
            for count in (3,6):
                for spread in (True,False):
                    with m.ArrayPool(count,spread=spread)as group:
                        if spread:
                            self.assertEqual({v[0] for v in group.placement},set(m.CPUS[:count]))
                        else:self.assertTrue(all(set(v)==caller for v in group.placement))
                        for n in [*range(35),103,1029,65539]:
                            a=rng.standard_normal((n,3))
                            b=rng.standard_normal((n,3))
                            b.flags.writeable=False
                            raw=np.full(a.size+4,43.)
                            out=raw[2:-2].reshape(a.shape)
                            for expected,fn,args in [(a,group.copyto,(a,)),
                                      (a*(-.2),group.scale,(a,-.2)),(a+b,group.add,(a,b))]:
                                self.assertIs(fn(out,*args),out)
                                self.assertEqual(out.tobytes(),expected.tobytes())
                                np.testing.assert_array_equal(raw[[0,1,-2,-1]],43.)
                                total+=1
                    self.assertEqual(os.sched_getaffinity(0),caller)
        self.assertEqual(total,456)
    def test_threshold(self):
        n=m.CUTOFF//8
        with m.ArrayPool() as group:
            for size in (n-1,n,n+7):
                x=np.arange(size,dtype=np.float64)
                y=np.empty_like(x)
                group.scale(y,x,-.5)
                self.assertTrue(np.array_equal(y,x*(-.5)))
    def test_rejected_before_writing(self):
        a=np.arange(64,dtype=np.float64)
        y=np.zeros_like(a)
        with m.ArrayPool(3)as g:
            for a1,b1 in [(a,a),(a[1:],a[:-1]),(a[1:],y),(a,y[::-1]),(a,y.astype(np.float32)),
                          (a,y.reshape(2,32)),(a,np.zeros(64,dtype='>f8'))]:
                with self.assertRaises((ValueError,TypeError)):g.copyto(a1,b1)
            with self.assertRaises(TypeError):g.scale(a,y,1)
            with self.assertRaises(ValueError):g.add(a,y,a)
            a.flags.writeable=False
            with self.assertRaises(ValueError):g.copyto(a,y)
        np.testing.assert_array_equal(a,np.arange(64))
    def test_exception_recovery(self):
        with patch.object(m,'CUTOFF',0),m.ArrayPool()as g:
            a=np.full(61,1.e305)
            y=np.zeros(61)
            with np.errstate(over='raise'):
                with self.assertRaises(FloatingPointError):g.scale(y,a,1.e5)
            self.assertTrue(np.array_equal(g.scale(y,a,1.),a))
    def test_lifetime(self):
        for n in (-1,0,1,2,4,18,None,True):
            with self.assertRaises(ValueError):m.ArrayPool(n)
        g=m.ArrayPool()
        with patch.object(m.os,'getpid',return_value=-1):
            with self.assertRaises(RuntimeError):g.copyto(None,None)
            with self.assertRaises(RuntimeError):g.close()
        g.close()
        g.close()
        with self.assertRaises(RuntimeError):g.copyto(None,None)
        with self.assertRaises(RuntimeError):g.__enter__()
    def test_concurrent(self):
        with patch.object(m,'CUTOFF',0),m.ArrayPool()as group:
            def calc(i):
                x=np.arange(12151,dtype=np.float64)*i
                return np.array_equal(x+x,group.add(np.empty_like(x),x,x))
            with futures.ThreadPoolExecutor(4)as exec_:
                self.assertTrue(all(exec_.map(calc,range(48))))
    def test_mask(self):
        with patch.object(m.os,'sched_getaffinity',return_value=set(range(12))):
            with self.assertRaises(ValueError):m.ArrayPool()
        with patch.object(m.os,'sched_getaffinity',return_value={2,8}):
            with self.assertRaises(ValueError):m.ArrayPool(3,spread=False)
if __name__=='__main__':unittest.main()
