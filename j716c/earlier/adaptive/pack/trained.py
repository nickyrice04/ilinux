"""Use one projection's worth of scratch. Never copy an entire loaded network."""
from pathlib import Path
import sys,resource,json,time,statistics as st
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D),str(D.parents[1]/'qwen'),str(D.parent)]
import kernels,service,verified
from verified import Q,MODEL,require
sys.path[:0]=[str(Q),str(Q.parent)]
from run import decode
from engine import prompts
from decoder import Local,mx
from dense.trained import verify,cool
from gpu.fixture import accepted
from pack.build import GEOM
from pack.interleave import layout,apply
REFERENCE=D.parent/'runs/dense-trained-z0w1_smq/report.json'
PIN='d9fd812d6cadfb90c453aab0a58598e144155a09743c87e748f53893357174d6'
def used():
    p,=Path('/sys/class/drm').glob('render*/device/gpu_memory')
    d={k:int(v)for k,v in (x.split()for x in p.read_text().splitlines())}
    require(d['held_limit']-d['user_committed']>9<<30,'low scratch headroom')
    return d['user_committed']
class Packed(Local):
    def project(self,path,x,experts=None):
        if experts is not None:return apply(self,path,x,experts)
        return super().project(path,x)
    def transform(self,config,fun):
        names=sorted(p for p in self.quant_groups if '.switch_mlp.' in p)
        require(len(names)==120,'changed network shape')
        self.packed=fun
        self.layout=config
        load=used()
        mark=load
        elapsed=0
        for i,path in enumerate(names):
            if i%4==0:
                service.pace('gpu')
                mark=max(mark,used())
            keys=[path+'.'+ext for ext in ('weight','scales','biases')]
            k=self.w[keys[0]].shape[-1]*4
            require(self.quant_groups[path]==64 and k in config,'unexpected layout')
            p,m,u=config[k]
            if not p:continue
            start=time.monotonic()
            packed=layout([self.w[key]for key in keys],p,m)
            mx.eval(*packed)
            for key,value in zip(keys,packed,strict=True):
                require(value.shape==self.w[key].shape and value.dtype==self.w[key].dtype,'converted shape')
                self.w[key]=value
            elapsed+=time.monotonic()-start
        mx.clear_cache()
        return dict(base=load,peak=max(mark,used()),end=used(),packed_s=elapsed)
def main(dest,pin,up,down,*options):
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    ref={}
    kernels.validate(REFERENCE,PIN)
    for item in json.loads(REFERENCE.read_bytes()):ref[item['batch']]=(item['logits'],item['output'])
    verify_only=options==['verify']
    require(verify_only or not options,'unrecognized trial option')
    config={2048:tuple(map(int,up.split(','))),512:tuple(map(int,down.split(',')))}
    require(all(layout in GEOM for layout in config.values()),'unknown kernel layout')
    verified.check()
    kernels.check()
    service.resources('gpu',True)
    mx.set_default_device(mx.gpu)
    mx.set_cache_limit(640<<20)
    op=kernels.module_at(D/'eye_pack.so',pin).gather
    start=time.monotonic()
    net=Packed(MODEL)
    try:
        took=time.monotonic()-start
        print('Loaded in',round(took,3),'s',flush=True)
        report=dict(load_s=took,config=config)
        report['scratch']=net.transform(config,op)
        report['ready_s']=time.monotonic()-start
        print(report,flush=True)
        for batch in (1,4):
            rows=prompts(128,batch,248320)
            cool()
            scores=verify(net,rows)
            require(scores==ref[batch],'logit or token mismatch')
            print('Identical',batch*64*248320,'scores',flush=True)
            times=[]
            if not verify_only:
                for i in range(3):
                    t=cool()
                    first=time.monotonic()
                    output,data=decode(net,rows,64,split=True)
                    end=time.monotonic()
                    accepted(data)
                    times.append(dict(begin=first,end=end,first_C=t,end_C=service.resources('gpu'),**data))
                    print(batch,i,data['decode_aggregate_tps'],'tok/s',data['first_token_ms'],'ms',times[-1]['end_C'],'C',flush=True)
            report[str(batch)]=dict(output=scores[1],logits=scores[0],results=times)
            (dest/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    finally:
        net.reset()
        net.lex.close()
if __name__=='__main__':main(Path(sys.argv[1]),*sys.argv[2:])
