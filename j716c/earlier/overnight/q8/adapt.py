"""A/B only. Enable a specialized 8-bit expert projection for the pinned wheel."""
from pathlib import Path
import sys,hashlib
import mlx.core as mx
from verified import LAB,require
HERE=Path(__file__).resolve().parent

def get(route):
    dll=LAB/'q8/eye_q8.so'
    wanted=(LAB/'q8/candidate.sha256').read_text().splitlines()
    for raw,p in zip(wanted,[dll,HERE/'q8.cpp',HERE/'experts.comp',HERE/'compile.py'],strict=True):
        require(not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==raw.split()[0],
                'extension checksum')
    sys.path.insert(0,str(dll.parent))
    import eye_q8
    require(Path(eye_q8.__file__).resolve()==dll,'wrong extension')
    schemes={'v':(0,8),'x':(3,32),'y':(2,4),'u':(4,32),'t':(5,32)}
    return eye_q8.gather,schemes[route],wanted[0].split()[0]

def expert(net,path,x,ids):
    require(net.quant_groups[path]==64 and path.endswith(('.up_proj','.gate_proj','.down_proj')),
            'expected routed affine expert')
    b,n,k=ids.shape
    require(k==8 and 1<=b<=4 and 1<=n<=2048,'unexpected batch')
    # Preserve each lane's expert order. A chunk boundary changes no accumulation.
    f=mx.contiguous(x.reshape(1,b*n,*x.shape[2:]))
    routes=mx.contiguous(ids.reshape(1,b*n,8))
    w=net.w[path+'.weight']
    sx=net.w[path+'.scales']
    z=net.w[path+'.biases']
    def call(a,c):return net.special(a,w,sx,z,c,*net.path_q8)
    if b*n<=512:
        y=call(f,routes)
    else:
        y=mx.concatenate([call(f[:,i:i+512],routes[:,i:i+512]) for i in range(0,b*n,512)],axis=1)
    return y.reshape(b,n,k,1,w.shape[1])
