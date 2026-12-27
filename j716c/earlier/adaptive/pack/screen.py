"""Synthetic interleaving screen. No model data or questions enter the shader tests."""
from pathlib import Path
import json,sys,os,time,statistics as st,random,resource
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D),str(D.parents[1]/'qwen'),str(D.parent)]
import numpy as np
import mlx.core as mx
from verified import require
import kernels,service
from build import GEOM
from interleave import layout,unpack

def main(dest,pin,*args):
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    mx.set_default_device(mx.gpu)
    mx.set_cache_limit(512<<20)
    op=kernels.module_at(D/'eye_pack.so',pin).gather
    base,ordered=kernels.load()
    rng=np.random.default_rng(12378311)
    sh=random.Random(19427678)
    lengths=tuple(map(int,args or (1,4,96)))
    require(set(lengths)<={1,4,32,96,128,512},'unsupported test')
    def bf(shape,m=1.):return mx.array(rng.normal(size=shape).astype(np.float32)*m).astype(mx.bfloat16)
    def freeze(array):
        mx.eval(array)
        data=np.asarray(array.astype(mx.float32)).copy()
        require(np.isfinite(data).all(),'invalid projection')
        return data.view('uint32')
    log=[]
    for k,n in ((2048,512),(512,2048)):
        w=mx.array(rng.integers(0,1<<32,size=(256,n,k//4),dtype=np.uint32))
        s=bf((256,n,k//64),.0002)
        b=bf(s.shape,.024)
        mx.eval(w,s,b)
        def inputs(length):
            count=max(1,28//length)
            rows=[]
            for _ in range(count):
                # Deliberately create non-zero activation and index offsets.
                x=bf((1,length+1,8 if k==512 else 1,1,k))[:,1:]
                a=rng.integers(0,256,size=(1,length+1,8),dtype=np.uint32)
                a[0,1,:4]=[0,255,3,255]
                ids=mx.array(a)[:,1:]
                order=mx.contiguous(mx.argsort(ids.flatten()).reshape(ids.shape))
                mx.eval(x,ids,order)
                rows.append((x,ids,order))
            return rows
        jobs={n0:inputs(n0) for n0 in lengths}
        def bench(length,weights,config):
            seq=jobs[length]
            def one(x,ids,idx):
                if config is None:
                    if length>=32:return ordered(x,w,s,b,ids,idx,1,32)
                    return base(x,w,s,b,ids,3,32)
                return op(x,*weights,ids,idx if length>=32 else ids,*config,length>=32)
            before=time.monotonic_ns()
            y=[one(*r) for r in seq]
            mx.eval(y)
            us=(time.monotonic_ns()-before)/len(y)/1000
            return us,freeze(mx.stack(y))
        controls={length:bench(length,None,None)[1] for length in lengths}
        configs=GEOM[:]
        sh.shuffle(configs)
        for p,m,u in configs:
            service.pace('gpu')
            a=time.monotonic_ns()
            packed=layout((w,s,b),p,m)
            mx.eval(packed)
            ms=(time.monotonic_ns()-a)/1e6
            original=[unpack(t,e) for t,e in zip(packed,(p,m,m),strict=True)]
            eq=mx.all(mx.stack([mx.array_equal(x,y)for x,y in zip((w,s,b),original,strict=True)]))
            require(eq.item(),'lossy layout')
            del original
            ratios=[]
            for length in lengths:
                service.pace('gpu')
                config=(p,m,u)
                _,sample=bench(length,packed,config)
                mismatch=int(np.count_nonzero(sample!=controls[length]))
                times={'A':[],'B':[]}
                if mismatch==0:
                    for code in 'ABBAABBA':
                        dt,y=bench(length,packed,config if code=='B' else None)
                        require(np.array_equal(y,controls[length]),'varied across repetitions')
                        times[code].append(dt)
                    ratio=st.median(times['A'])/st.median(times['B'])
                else:ratio=0.
                ratios.append(round(ratio,3))
                log.append(dict(k=k,n=n,pack=p,meta=m,unroll=u,positions=length,setup_ms=ms,
                                compared=int(sample.size),mismatch=mismatch,raw_us=times,speedup=ratio))
                with (dest/'cases.jsonl').open('a')as f:print(json.dumps(log[-1]),file=f)
            print(k,p,m,u,'x',*ratios,'pack ms',round(ms,2),flush=True)
            del packed
        del jobs,w,s,b
        mx.clear_cache()
    (dest/'report.json').write_text(json.dumps(log,indent=2,allow_nan=False)+'\n')
if __name__=='__main__':main(Path(sys.argv[1]),*sys.argv[2:])
