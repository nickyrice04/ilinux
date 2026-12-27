"""Read-only single-lane, exact local checkpoint replay. No user text or auto tools."""
from pathlib import Path
import json,sys,time,hashlib
import mlx.core as mx
ROOT=Path(__file__).resolve().parents[4]/'eyelinux'
Q=ROOT/'benchmarks/eyelinux/qwen4'
sys.path[:0]=[str(Q),str(Q.parent/'quality')]
from run import decode,Codec
from engine import version
from network import Decoder
from quality import CASES

def log(**data):print(json.dumps(data,allow_nan=False),flush=True)
def used():
    return dict(used_mib=mx.get_active_memory()>>20,peak_mib=mx.get_peak_memory()>>20,
                cache_mib=mx.get_cache_memory()>>20)
def main(mode,folder,variant='base'):
    mx.set_default_device(mx.gpu if mode=='gpu' else mx.cpu)
    mx.set_cache_limit(768<<20)
    t=time.perf_counter()
    codec=Codec(Path(folder))
    log(runtime=version('mlx-omarchy') or version('mlx'),variant=variant,mode=mode)
    opt={}
    if variant=='wide':opt['pad_decode']=True
    if variant=='native':opt.update(native=ROOT/'build/night/eye-native',prefill_readers=8,mode='random')
    if variant=='serial':opt['submit_every']=0
    model=Decoder(folder,**opt)
    log(load_s=round(time.perf_counter()-t,3),**used())
    try:
        for name,text,answer in [('arithmetic','What is 17 + 25? Reply only with the number.','42'),
                                 ('code/slice',*CASES['code/slice'])]:
            ids=codec.chat(text)
            for rep in range(2):
                out,meta=decode(model,[ids],16,stop=True,codec=codec)
                decoded=codec.decode(out[0]).strip()
                ok=decoded==answer and meta['stopped']
                log(case=name,rep=rep,exact=ok,text_sha256=hashlib.sha256(decoded.encode()).hexdigest(),
                    **meta,**used())
                if not ok:raise ValueError('answer or stop did not match')
                if not rep:initial=out
                elif out!=initial:raise ValueError('token mismatch on repeat')
    finally:
        model.reset()
        model.lex.close()
if __name__=='__main__':main(*sys.argv[1:])
