"""Opt-in, synchronous bulk operations on disjoint, C-contiguous float64 arrays."""
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
import os, threading
import numpy as np

CPUS=(2,8,15,4,9,16)
CUTOFF=32*1024**2

def _pin(chosen):
    if chosen:
        cpu=next(chosen)
        if cpu not in os.sched_getaffinity(0):
            raise RuntimeError('Cannot expand inherited CPU set')
        os.sched_setaffinity(0,{cpu})
        if os.sched_getaffinity(0)!={cpu}:
            raise RuntimeError('CPU assignment failed')

def _ready(barrier):
    barrier.wait(timeout=5)
    return tuple(sorted(os.sched_getaffinity(0)))

def _run(op,out,a,b):
    if op=='copy':np.copyto(out,a,casting='no')
    elif op=='scale':np.multiply(a,b,out=out)
    else:np.add(a,b,out=out)

def _part(op,out,a,b,lo,hi,policy):
    with np.errstate(**policy):
        _run(op,out[lo:hi],a[lo:hi],b[lo:hi] if op=='add' else b)

class ArrayPool:
    """Own a few sleeping workers. Never change the caller's CPU assignment.

    Construct this after forking and use as a context manager. Keep the arrays
    alive and do not resize, read the output or change inputs during a call.
    """
    def __init__(self, workers=6, *, spread=True):
        if type(workers) is not int or workers not in (3,6) or type(spread) is not bool:
            raise ValueError('Use 3 or 6 workers and an explicit boolean for spread')
        self._pid=os.getpid()
        self._mutex=threading.Lock()
        self._workers=workers
        self._pool=None
        inherited=os.sched_getaffinity(0)
        target=CPUS[:workers]
        if workers>len(inherited):
            raise ValueError('Not enough CPUs available')
        if spread and (not set(target)<=inherited or
            b'apple,j716c' not in Path('/proc/device-tree/compatible').read_bytes().split(b'\0')):
            raise ValueError('Spread requires an unrestricted J716c CPU set for the requested workers')
        pool=ThreadPoolExecutor(workers,initializer=_pin,initargs=(iter(target) if spread else None,),
                                thread_name_prefix='eyelinux_array')
        try:
            gate=threading.Barrier(workers)
            futures=[pool.submit(_ready,gate) for _ in range(workers)]
            actual=tuple(sorted(job.result(timeout=7) for job in futures))
            wanted=(tuple((x,)for x in sorted(target)) if spread else
                    (tuple(sorted(inherited)),)*workers)
            if actual!=wanted or os.sched_getaffinity(0)!=inherited:
                raise RuntimeError('Unexpected CPU assignment')
        except BaseException:
            pool.shutdown(wait=True,cancel_futures=True)
            raise
        self.placement=actual
        self._pool=pool
    def _owner(self):
        if os.getpid()!=self._pid:
            raise RuntimeError('Create a new pool after fork')
    def _call(self,op,out,a,b=None):
        self._owner()
        with self._mutex:
            if self._pool is None:raise RuntimeError('Closed array pool')
            if op=='scale' and type(b) is not float:raise TypeError('Use a Python float factor')
            arrays=(out,a,b) if op=='add' else (out,a)
            if any(type(z) is not np.ndarray or z.dtype!=np.dtype('float64') or
                   not z.flags.c_contiguous or not z.flags.aligned for z in arrays):
                raise TypeError('Use aligned C-contiguous native float64 NumPy arrays')
            if any(z.shape!=out.shape for z in arrays[1:]) or not out.flags.writeable:
                raise ValueError('Arrays must have equal shapes and the destination must be writable')
            if any(np.shares_memory(out,z) for z in arrays[1:]):
                raise ValueError('Use a separate output array')
            policy=np.geterr()
            if out.nbytes<CUTOFF or not set(policy.values())<={'ignore','warn','raise'}:
                _run(op,out,a,b)
                return out
            n=out.size
            flat=out.reshape(-1),a.reshape(-1),b.reshape(-1) if op=='add' else b
            jobs=[]
            try:
                for j in range(self._workers):
                    lo=n*j//self._workers
                    hi=n*(j+1)//self._workers
                    jobs.append(self._pool.submit(_part,op,*flat,lo,hi,policy))
            finally:
                # Never let any queued slice continue writing after returning an error.
                wait(jobs)
            for job in jobs:job.result()
            return out
    def copyto(self,out,src):
        return self._call('copy',out,src)
    def scale(self,out,src,factor):
        return self._call('scale',out,src,factor)
    def add(self,out,x,y):
        return self._call('add',out,x,y)
    def close(self):
        self._owner()
        with self._mutex:
            if self._pool is not None:
                self._pool.shutdown(wait=True)
                self._pool=None
    def __enter__(self):
        self._owner()
        if self._pool is None:raise RuntimeError('Closed array pool')
        return self
    def __exit__(self,*_):
        self.close()
