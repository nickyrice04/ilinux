"""Complete-output comparisons on deterministic, generated Qwen dense layer shapes."""
from pathlib import Path
import json,os,sys,time,statistics as st,random
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D),str(D.parents[1]/'qwen')]
import kernels,service
from verified import require
from build import GEOM
def main(dest,sha,batches):
    import mlx.core as mx
    import numpy as np
    mx.set_default_device(mx.gpu)
    mx.set_cache_limit(384<<20)
    call=kernels.module_at(D/'eye_dense.so',sha).dense
    rng=np.random.default_rng(124632)
    shuffle=random.Random(8313411)
    shapes=[(2048,8192,64),(4096,2048,128),(8192,256,64),(256,8192,64),(2048,512,128),
            (4096,2048,64),(2048,4096,128),(2048,16384,128)]
    def freeze(a):
        mx.eval(a)
        return np.asarray(a.astype(mx.float32)).copy()
    results=[]
    for dim,n,group in shapes:
        w=mx.array(rng.integers(0,2**32,size=(n,dim//4),dtype=np.uint32))
        scales=mx.array(rng.uniform(-.002,.002,size=(n,dim//group)).astype(np.float32)).astype(mx.bfloat16)
        bias=mx.array(rng.uniform(-.2,.2,size=(n,dim//group)).astype(np.float32)).astype(mx.bfloat16)
        mx.eval(w,scales,bias)
        for b in batches:
            service.pace('gpu')
            steps=min(60,max(10,(280<<20)//(dim*n)))
            xs=[mx.array(rng.normal(size=(b,1,dim)).astype(np.float32)).astype(mx.bfloat16) for _ in range(steps)]
            mx.eval(xs)
            def one(x,mode):
                if mode is None:return mx.quantized_matmul(x,w,scales,bias,group_size=group,bits=8)
                return call(x,w,scales,bias,group,*mode)
            cases=[None,*GEOM]
            def trial(mode):
                t=time.monotonic_ns()
                val=[one(a,mode) for a in xs]
                mx.eval(val)
                elapsed=(time.monotonic_ns()-t)/steps/1000
                return elapsed,freeze(mx.stack(val))
            def label(mode):return 'wheel' if mode is None else f'{mode[0]}/{mode[1]}'
            _,control=trial(None)
            require(np.isfinite(control).all(),'invalid control')
            mismatch={}
            for mode in cases[1:]:
                _,value=trial(mode)
                diff=int(np.count_nonzero(control.view('uint32')!=value.view('uint32')))
                if diff:mismatch[label(mode)]=diff
            cases=[mode for mode in cases if label(mode) not in mismatch]
            raw={label(k):[] for k in cases}
            for repeat in range(5):
                shuffle.shuffle(cases)
                for mode in cases:
                    us,value=trial(mode)
                    require(np.array_equal(control.view('uint32'),value.view('uint32')),'changing projection')
                    raw[label(mode)].append(us)
            med={k:st.median(v)for k,v in raw.items()}
            best=min(med,key=med.get)
            row=dict(k=dim,n=n,g=group,b=b,draws=steps,elements=int(control.size),
                     mismatch=mismatch,best=best,us=med,raw=raw)
            results.append(row)
            print(b,dim,n,group,'wheel',round(med['wheel'],2),'best',best,round(med[best],2),
                  'speedup',round(med['wheel']/med[best],3),'rejected',len(mismatch),flush=True)
            with (dest/'cases.jsonl').open('a')as log:print(json.dumps(row),file=log)
            del xs
        del w,scales,bias
    (dest/'report.json').write_text(json.dumps(results,indent=2)+'\n')
if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2],list(map(int,sys.argv[3:] or ['1','4'])))
