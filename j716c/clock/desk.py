"""desk.py LABEL SECS: whole-machine power and raised CPU floors on the desktop as it is. Changes nothing."""
import json,statistics as st,sys,time
from pathlib import Path
from burst_lib import PWR,HOT,POL,H
label,secs=sys.argv[1],float(sys.argv[2]); W=[];F=[];C=[];M=[]
mn=[p/'scaling_min_freq' for p in POL]; busy=lambda:list(map(int,Path('/proc/stat').read_text().split('\n')[0].split()[1:9]))
time.sleep(3); b0=busy(); a=time.monotonic()
while time.monotonic()-a<secs:
    W.append(int(PWR.read_text())/1e6); C.append(int(HOT.read_text())/1000)
    F.append([int(p.read_text())//1000 for p in mn]); M.append([int((p/'scaling_max_freq').read_text())//1000 for p in POL]); time.sleep(.05)
d=[y-x for x,y in zip(b0,busy())]; used=1-(d[3]+d[4])/sum(d)
r=dict(label=label,at=time.time(),secs=secs,W_mean=round(st.mean(W),2),W_med=round(st.median(W),2),hot=round(st.mean(C),1),cores=round(used*18,2),
       floor_share=[round(sum(f[i]>=.9*m[i] for f,m in zip(F,M))/len(F),3) for i in range(3)],floor_mhz=[round(st.mean(f[i] for f in F)) for i in range(3)])
with open(H/'runs/desk.jsonl','a') as fp: fp.write(json.dumps(r)+'\n')
print(json.dumps(r),flush=True)
