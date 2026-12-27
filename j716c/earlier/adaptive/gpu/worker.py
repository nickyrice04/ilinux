"""Offline fixed-input Qwen4 worker. No external prompt or user files."""
import resource,os,json,time,sys
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D),str(D.parents[1]/'qwen')]
from verified import check,MODEL,require,Q
import kernels,service
sys.path[:0]=[str(Q),str(Q.parent)]
from engine import digest,prompts
from run import decode
from decoder import Local, mx

def say(**data):
    print(json.dumps(data,allow_nan=False),flush=True)

def main():
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    require(os.getuid()==1000 and os.geteuid()==1000,'ordinary user')
    check()
    kernels.check()
    service.resources('gpu',True)
    mx.set_default_device(mx.gpu)
    mx.set_cache_limit(768<<20)
    start=time.monotonic()
    net=Local(MODEL)
    try:
        say(event='ready',seconds=time.monotonic()-start)
        for msg in sys.stdin:
            msg=msg.strip()
            if msg=='end':break
            require(msg in ('1x128','4x128','1x512'),'unsupported case')
            lanes,length=map(int,msg.split('x'))
            rows=prompts(length,lanes,248320)
            t=service.resources('gpu')
            require(t<65,'recover before decode')
            begin=time.monotonic()
            result,metrics=decode(net,rows,64,split=True)
            end=time.monotonic()
            require(all(len(v)==64 for v in result),'wrong generation length')
            say(event='decoded',begin=begin,end=end,start_C=t,end_C=service.resources('gpu'),**metrics)
    finally:
        net.reset()
        net.lex.close()
if __name__=='__main__':main()
