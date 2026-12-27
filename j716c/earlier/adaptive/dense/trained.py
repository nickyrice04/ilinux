"""Validate every score on the deployed checkpoint before timing either graph."""
import collections,hashlib,json,resource,statistics as st,sys,time
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D),str(D.parents[1]/'qwen'),str(D.parent)]
import kernels,service,verified
from verified import Q,MODEL,require
sys.path[:0]=[str(Q),str(Q.parent)]
from run import decode
from engine import prompts
from decoder import Local,mx
from capture import bind
from gpu.fixture import accepted
import numpy as np

# Only sizes which showed a measured win on complete synthetic projections.
def select(batch,k,n,g):
    if g!=64 or batch not in (1,4):return
    if (k,n)==(256,8192):return (1,64) if batch==1 else (2,64)
    if (k,n) in ((2048,8192),(4096,2048)):return (4,128)

def cool():
    t=time.monotonic()
    while True:
        x=service.resources('gpu')
        if x<63:return x
        require(time.monotonic()-t<60,'cooldown')
        time.sleep(.25)

def verify(net,rows):
    # Compute all vocabulary logits at each token boundary. Compare the entire
    # float32 representation, including sign and low bits. Store digests only.
    scores=[]
    original=net.forward
    def audited(ids):
        v=original(ids)
        if len(ids[0])==1:
            mx.eval(v)
            a=np.asarray(v.astype(mx.float32))
            require(a.shape==(len(ids),248320) and np.isfinite(a).all(),'bad logits')
            scores.append(hashlib.sha256(a.tobytes()).hexdigest())
        return v
    net.forward=audited
    try:
        output,summary=decode(net,rows,64,split=True)
        accepted(summary)
        require(len(scores)==64 and all(len(a)==64 for a in output),'wrong length')
        return scores,summary['output_sha256']
    finally:net.forward=original

def main(dest,pin,sequence='ABBA',*sizes):
    require(2<=len(sequence)<=12 and set(sequence)==set('AB'),'test order')
    batches=list(map(int,sizes or (1,4)))
    require(0<len(batches)<=2 and set(batches)<={1,4},'test population')
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    verified.check()
    kernels.check()
    service.resources('gpu',True)
    mx.set_default_device(mx.gpu)
    mx.set_cache_limit(768<<20)
    call=kernels.module_at(D/'eye_dense.so',pin).dense
    started=time.monotonic()
    net=Local(MODEL)
    stock=net.project
    graphs={'A':(net.replay_one,net.traces),'B':bind(net)}
    counts=collections.Counter()
    def candidate(path,x,experts=None):
        if experts is None and x.ndim==3 and x.shape[1]==1 and x.dtype==mx.bfloat16:
            w=net.w[path+'.weight']
            g=net.quant_groups.get(path)
            key=x.shape[0],x.shape[2],w.shape[0],g
            cfg=select(*key)
            if cfg:
                counts[str(key)]+=1
                return call(x,w,net.w[path+'.scales'],net.w[path+'.biases'],g,*cfg)
        return stock(path,x,experts)
    def choose(code):
        net.reset()
        net.project=candidate if code=='B' else stock
        net.replay_one,net.traces=graphs[code]
    print('Loaded in',round(time.monotonic()-started,2),'s',flush=True)
    overall=[]
    try:
        for b in batches:
            rows=prompts(128,b,248320)
            counts.clear()
            proof={}
            for code in 'AB':
                cool()
                choose(code)
                proof[code]=verify(net,rows)
                print('scored',code,b,'x 64 x 248320',dict(counts),flush=True)
            require(counts and proof['A']==proof['B'],'logits or token digest changed')
            times=[]
            for code in sequence:
                temp=cool()
                choose(code)
                ids,metrics=decode(net,rows,64,split=True)
                accepted(metrics)
                record=dict(code=code,initial_C=temp,final_C=service.resources('gpu'),**metrics)
                times.append(record)
                print(code,b,metrics['decode_aggregate_tps'],'tok/s',metrics['first_token_ms'],'ms',
                      record['final_C'],'C',flush=True)
            med={mode:st.median(r['decode_aggregate_tps']for r in times if r['code']==mode)for mode in 'AB'}
            overall.append(dict(batch=b,logits=proof['A'][0],output=proof['A'][1],counts=dict(counts),results=times,
                                median=med,speedup=med['B']/med['A']))
            (dest/'report.json').write_text(json.dumps(overall,indent=2,allow_nan=False)+'\n')
            print(b,'x',round(med['B']/med['A'],4),flush=True)
    finally:
        net.reset()
        net.lex.close()

if __name__=='__main__':main(Path(sys.argv[1]),*sys.argv[2:])
