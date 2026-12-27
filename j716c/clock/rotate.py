"""rotate.py: one busy thread for 25 s left alone, pinned to a core, or moved round the fast cluster. Heat, power, rate."""
import json,os,statistics as st,subprocess as sp,sys,time
from burst_lib import PWR,HOT,H
from quiet import settle
B='/home/omarchy/eyelinux/build/match/bin/cpubench'; CORES=list(range(12,18))
def one(name,gap,secs=25):
    q=settle(hot=56,wait=60); p=sp.Popen([B,'fma','-t','1','-r','1','-s',str(secs)],stdout=sp.PIPE,text=True); a=time.monotonic(); s=[]; k=0; nxt=a; seen=set()
    if gap is not None:
        time.sleep(.02)
        for tid in os.listdir(f'/proc/{p.pid}/task'): os.sched_setaffinity(int(tid),{CORES[0]})
    while p.poll() is None:
        t=time.monotonic()
        if gap and t>=nxt:
            k+=1; nxt=t+gap
            for tid in os.listdir(f'/proc/{p.pid}/task'):
                try: os.sched_setaffinity(int(tid),{CORES[k%6]})
                except OSError: pass
        s.append((t-a,int(PWR.read_text())/1e6,int(HOT.read_text())/1000))
        try:
            for tid in os.listdir(f'/proc/{p.pid}/task'):
                x=open(f'/proc/{p.pid}/task/{tid}/stat').read().rsplit(')',1)[1].split()
                if x[0]=='R': seen.add(int(x[36]))
        except (OSError,IndexError): pass
        time.sleep(min(gap or .1,.1))
    o=[json.loads(l) for l in p.stdout.read().splitlines() if l.startswith('{')]; end=s[-1][0]; late=[x for x in s if x[0]>end-8]
    r=dict(name=name,quiet=q,gflops=o[-1]['aggregate_median'],W=round(st.median(x[1] for x in late),1),late_C=round(st.mean(x[2] for x in late),1),peak_C=round(max(x[2] for x in s),1),cpus=sorted(seen),secs=round(end,1))
    with open(H/'runs/rotate.jsonl','a') as f: f.write(json.dumps(r)+'\n')
    print(json.dumps(r),flush=True)
for a in sys.argv[1:]: one(a,{'free':None,'pinned':0,'rot200':.2,'rot50':.05,'rot1000':1.}[a])
