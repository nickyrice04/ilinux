"""Steady thread load for a few seconds under the current ceiling: rate, watts, hotspot, clocks. hold.py label threads seconds"""
import json, statistics as st, subprocess as sp, sys, threading, time
from burst_lib import PWR,HOT,POL,H
B='/home/omarchy/eyelinux/build/match/bin/cpubench'
def run(label,threads,secs,kernel='fma',cpus=None):
    s=[];stop=threading.Event()
    def sample():
        while not stop.is_set():
            s.append((time.monotonic(),int(PWR.read_text())/1e6,int(HOT.read_text())/1000,[int((p/'scaling_cur_freq').read_text())//1000 for p in POL]));stop.wait(.1)
    th=threading.Thread(target=sample,daemon=True);th.start();time.sleep(2)
    a=time.monotonic();cmd=[B,kernel,'-t',str(threads),'-r','1','-s',str(secs)]+(['-c',cpus] if cpus else [])
    o=sp.run(cmd,capture_output=True,text=True,timeout=secs*4+20);b=time.monotonic();time.sleep(3);stop.set();th.join()
    w=[x for x in s if a+min(2,secs/3)<=x[0]<=b]
    r=dict(label=label,threads=threads,out=[json.loads(l) for l in o.stdout.splitlines() if l.startswith('{')],err=o.stderr[-300:],secs=b-a,
      idle_W=st.median(x[1] for x in s if x[0]<a),W=st.median(x[1] for x in w if x[0]>=b-min(4,secs/2)),peak_C=max(x[2] for x in s),MHz=[st.median(x[3][i] for x in w) for i in range(3)],after_W=s[-1][1])
    with open(H/'runs/hold.jsonl','a') as f:f.write(json.dumps(r)+'\n')
    rate=[ {k:v for k,v in q.items() if isinstance(v,(int,float)) and k not in('t','threads')} for q in r['out']]
    print(label,f"{threads}t W={r['W']:.1f} (idle {r['idle_W']:.1f}) peak={r['peak_C']:.1f}C MHz={r['MHz']} {rate}")
if __name__=='__main__': run(sys.argv[1],int(sys.argv[2]),float(sys.argv[3]),*(sys.argv[4:]))
