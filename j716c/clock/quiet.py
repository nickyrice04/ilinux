"""Wait for a quiet, cool machine before a measurement. Prints cores in use and exits 1 if it never settles."""
import sys,time
from pathlib import Path
from burst_lib import HOT
def cores(secs=1.5):
    r=lambda:list(map(int,Path('/proc/stat').read_text().split('\n')[0].split()[1:9])); a=r(); time.sleep(secs); d=[y-x for x,y in zip(a,r())]
    return 18*(1-(d[3]+d[4])/sum(d))
def settle(limit=.55,hot=62,wait=40):
    end=time.monotonic()+wait
    while True:
        c=cores(); t=int(HOT.read_text())/1000
        if c<=limit and t<=hot: return round(c,2),round(t,1),True
        if time.monotonic()>end: return round(c,2),round(t,1),False
if __name__=='__main__':
    c,t,ok=settle(); print(f'quiet={ok} cores={c} hotspot={t}',flush=True); sys.exit(not ok)
