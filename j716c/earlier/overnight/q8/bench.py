"""Small tests on generated data. No model reads, no network and no file output."""
import sys,time,json,statistics as stat,hashlib
from pathlib import Path
import numpy as np
import mlx.core as mx
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/'qwen'),str(HERE.parents[1]/'qwen')]
from verified import LAB,require
from ops import emit

def load():
    work=LAB/'q8'
    path=work/'eye_q8.so'
    record=(work/'candidate.sha256').read_text().splitlines()
    for line,f in zip(record,[path,HERE/'q8.cpp',HERE/'experts.comp',HERE/'compile.py'],strict=True):
        require(not f.is_symlink() and hashlib.sha256(f.read_bytes()).hexdigest()==line.split()[0],
                'extension checksum')
    sys.path.insert(0,str(work))
    import eye_q8
    return eye_q8

def exercise(mode):
    mx.set_default_device(mx.gpu)
    mx.set_cache_limit(512<<20)
    module=load()
    rng=np.random.default_rng(64891923)
    def rand(shape,factor):
        return mx.array(rng.standard_normal(shape,dtype=np.float32)*factor).astype(mx.bfloat16)
    paths=[(0,8),(1,2),(2,2),(2,4),(3,32),(4,32),(5,32)]
    for k,n in [(2048,512),(512,2048)]:
        w=mx.array(rng.integers(0,1<<32,size=(256,n,k//4),dtype=np.uint32))
        s=rand((256,n,k//64),.0002)
        b=rand(s.shape,.024)
        mx.eval(w,s,b)
        for length in ([1,9] if mode=='test' else [1,32,128]):
            data=[]
            for i in range(1 if mode=='test' else (32 if length==1 else 2)):
                x=rand((1,length,8 if k==512 else 1,1,k),.8)
                values=rng.integers(0,256,size=(1,length,8),dtype=np.uint32)
                values[0,0,:4]=[0,255,3,255]
                indices=mx.array(values)
                mx.eval(x,indices)
                data.append((x,indices))
            def run(route):
                start=time.monotonic_ns()
                if route<0:
                    result=[mx.gather_qmm(x,w,s,b,rhs_indices=idx,group_size=64,bits=8) for x,idx in data]
                else:
                    result=[module.gather(x,w,s,b,idx,*paths[route]) for x,idx in data]
                mx.eval(result)
                us=(time.monotonic_ns()-start)/len(data)/1e3
                require(all(t.shape==(1,length,8,1,n) and t.dtype==mx.bfloat16 for t in result),'geometry')
                vector=np.stack([np.asarray(v.astype(mx.float32)) for v in result])
                require(np.isfinite(vector).all(),'invalid output')
                return us,vector
            _,ref=run(-1)
            if mode=='test':
                # Independent FP64 oracle. Read 13 spaced rows for every selected
                # input, including both physical ends and repeated expert indices.
                vector,choice=data[0]
                raw=np.asarray(w).view('<u1').reshape(256,n,k)
                scale=np.asarray(s.astype(mx.float32)).astype(np.float64)
                bias=np.asarray(b.astype(mx.float32)).astype(np.float64)
                samples=np.asarray(choice).flatten()
                features=np.asarray(vector.astype(mx.float32)).reshape(-1,k).astype(np.float64)
                if k==2048:features=np.repeat(features,8,axis=0)
                targets=np.linspace(0,n-1,13,dtype=int)
                gold=[]
                for act,idx in zip(features,samples):
                    weights=(raw[idx,targets].reshape(13,-1,64)*scale[idx,targets,:,None]+
                             bias[idx,targets,:,None]).reshape(13,k)
                    gold.append((weights*act).sum(axis=-1))
                gold=np.stack(gold)
                def error(y):
                    row=y.reshape(-1,n)[:,targets]
                    e=float(np.linalg.norm(row-gold)/np.linalg.norm(gold))
                    require(e<.0025,'invalid output against independently unpacked weights')
                    return e
                emit(direction=k,steps=length,oracle_values=int(gold.size),stock_error=error(ref))
                del raw,scale,bias
            paths_checked={}
            for j,path in enumerate(paths):
                _,y=run(j)
                relative=float(np.linalg.norm(y-ref)/np.linalg.norm(ref))
                match=float(np.mean(y==ref))
                emit(direction=k,steps=length,route=path,rows=len(data),relative=relative,agree=match,
                     oracle_error=error(y) if mode=='test' else None)
                require(relative<.005,'unsafe error against backend')
                paths_checked[j]=y
            if mode=='test':
                # Invalid projection shapes are rejected before any dispatch.
                x,ids=data[0]
                for a,c in [(x[...,:-1],ids),(x,ids[...,:7])]:
                    try:module.gather(a,w,s,b,c,0,8)
                    except (RuntimeError,TypeError,ValueError):pass
                    else:raise ValueError('invalid layout accepted')
                if length==9:
                    # Non-zero byte offsets. Change both the feature view and the
                    # selected experts, then require an exact match to the full call.
                    for j,path in enumerate(paths):
                        sub=module.gather(x[:,1:],w,s,b,ids[:,1:],*path)
                        require(np.array_equal(np.asarray(sub.astype(mx.float32)),paths_checked[j][0,:,1:]),
                                'offset error')
                continue
            if mode=='speed':
                order=[-1,0,1,2,3,4,5,6]
                us={r:[] for r in order}
                for block in range(len(order)):
                    walk=order[block:]+order[:block]
                    for route in walk:
                        t,v=run(route)
                        require(np.array_equal(v,ref if route<0 else paths_checked[route]),'unstable')
                        us[route].append(t)
                emit(direction=k,steps=length,times_us=us,
                     med_us={r:round(stat.median(v),2) for r,v in us.items()})
            del paths_checked,ref,data
        del w,s,b
    emit(done=True,peak_MiB=mx.get_peak_memory()>>20)

if __name__=='__main__':exercise(sys.argv[1])
