"""energy.py LABEL command... : run it, report mean and median watts over its middle."""
import statistics as st,subprocess as sp,sys,threading,time,json
from burst_lib import PWR,HOT,H
s=[];stop=threading.Event()
def f():
    while not stop.is_set(): s.append((time.monotonic(),int(PWR.read_text())/1e6,int(HOT.read_text())/1000)); stop.wait(.1)
threading.Thread(target=f,daemon=True).start(); a=time.monotonic(); p=sp.run(sys.argv[2:]); b=time.monotonic(); stop.set()
w=[x[1] for x in s if a+4<x[0]<b-1]; r=dict(label=sys.argv[1],W_mean=round(st.mean(w),2),W_med=round(st.median(w),2),peak=max(x[2] for x in s),secs=round(b-a,1))
open(H/'runs/energy.jsonl','a').write(json.dumps(r)+'\n'); print('  energy',json.dumps(r),flush=True); sys.exit(p.returncode)
