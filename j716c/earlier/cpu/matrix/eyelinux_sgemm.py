"""Opt-in row-major FP32 matrix multiplication for the Linux J716c SME implementation.

Example: from eyelinux_sgemm import matmul
Output is always a fresh array, and batched operands may share a 2D matrix.
"""
from pathlib import Path
import ctypes as ct
from functools import lru_cache,partial
import os,threading,weakref
import numpy as np

@lru_cache(maxsize=1)
def _kernel():
    library=ct.CDLL(str(Path(__file__).resolve().with_name('batch.so')))
    fn=library.batch_product
    fn.argtypes=[ct.c_void_p]*3+[ct.c_uint]*4+[ct.c_int]*2+[ct.c_uint]
    fn.restype=ct.c_int
    return fn

def matmul(a,b,*,workers=0):
    """Compute A @ B for FP32 dense arrays without modifying the inputs.

    M and N must be multiples of 32 and K a multiple of 16. Dimensions
    up to 8192. One optional batch dimension. Use workers=0 for automatic.
    """
    return _compute(a,b,workers,_kernel())

def _compute(a,b,workers,fn):
    for x in (a,b):
        if type(x) is not np.ndarray or x.dtype!=np.dtype('float32') or x.ndim not in (2,3):
            raise TypeError('expected native FP32 NumPy arrays of rank 2 or 3')
        if not x.flags.c_contiguous or not x.flags.aligned:
            raise ValueError('use C-contiguous, naturally aligned input buffers')
    if type(workers) is not int or not 0<=workers<=18:raise ValueError('workers outside 0 through 18')
    m,k=a.shape[-2:]
    kb,n=b.shape[-2:]
    if k!=kb or not (0<min(m,k,n)<=max(m,k,n)<=8192) or m%32 or k%16 or n%32:
        raise ValueError('M and N must be multiples of 32, common K a multiple of 16, all in 1 through 8192')
    batches=[x.shape[0] for x in (a,b) if x.ndim==3]
    batch=batches[0] if batches else 1
    if not 1<=batch<=1048576 or any(t!=batch for t in batches):raise ValueError('invalid or different batch counts')
    if batch*m*n>2**30:raise ValueError('output larger than 4 GiB')
    y=np.empty(((batch,) if batches else ())+(m,n),dtype=np.float32)
    status=fn(a.ctypes.data,b.ctypes.data,y.ctypes.data,m,n,k,batch,a.ndim==2,b.ndim==2,workers)
    if status==-2:raise MemoryError('matrix workspace unavailable')
    if status:raise RuntimeError(f'unsupported SME operation or vector length ({status})')
    return y

@lru_cache(maxsize=1)
def _library():
    lib=ct.CDLL(str(Path(__file__).resolve().with_name('team.so')))
    lib.team_create.argtypes=[ct.c_uint,ct.c_int]
    lib.team_create.restype=ct.c_void_p
    lib.team_drop.argtypes=[ct.c_void_p]
    lib.team_drop.restype=None
    lib.team_product.argtypes=[ct.c_void_p]*4+[ct.c_uint]*4+[ct.c_int]*2+[ct.c_uint]
    lib.team_product.restype=ct.c_int
    return lib

class MatmulPool:
    """Reuse sleeping CPU workers for several FP32 products in a with block.

    The caller is one worker. Calls on one pool are serialized. Create a new
    pool in each child process. Close it before exiting a worker process.
    """
    def __init__(self,workers=6,*,spread=False):
        if type(workers) is not int or not 1<=workers<=18:
            raise ValueError('workers must be an integer between 1 and 18')
        if type(spread) is not bool:raise ValueError('spread must be a boolean')
        if spread:
            board=Path('/sys/firmware/devicetree/base/compatible').read_bytes().split(b'\0')
            groups=[Path('/sys/devices/system/cpu',f'cpu{i}/topology/cluster_cpus_list').read_text().strip()
                    for i in (0,6,12)]
            if b'apple,j716c' not in board or groups!=['0-5','6-11','12-17']:
                raise RuntimeError('spread requires the J716c cluster layout')
        self._workers=workers
        self._pid=os.getpid()
        self._lock=threading.Lock()
        lib=_library()
        handle=lib.team_create(workers,spread)
        if not handle:
            raise RuntimeError('could not start the SME workers')
        self._release=weakref.finalize(self,lib.team_drop,handle)
        self._release.atexit=False
        self._multiply=partial(lib.team_product,handle)

    def _own_process(self):
        if os.getpid()!=self._pid:
            raise RuntimeError('make a fresh matrix pool in the child')

    def __copy__(self):
        raise TypeError('matrix pools cannot be copied')

    def __deepcopy__(self,memo):
        raise TypeError('matrix pools cannot be copied')

    def __reduce__(self):
        raise TypeError('matrix pools cannot be serialized')

    def __call__(self,a,b):
        self._own_process()
        with self._lock:
            if not self._release.alive:raise RuntimeError('matrix pool is closed')
            return _compute(a,b,self._workers,self._multiply)

    def close(self):
        self._own_process()
        with self._lock:
            self._release()

    def __enter__(self):
        self._own_process()
        if not self._release.alive:raise RuntimeError('matrix pool is closed')
        return self

    def __exit__(self,*_):
        self.close()
