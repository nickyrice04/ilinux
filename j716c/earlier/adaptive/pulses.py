"""Aggregate local display redraw timing against policy0's minimum.
No client identifiers, text or input are retained.
"""
import collections, time, os, sys, statistics as st, json
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import meter as m

def watch(seconds):
    allowed={b'ChatGPT':'desktop',b'Hyprland':'compositor',b'quickshell':'bar',b'foot':'terminal'}
    procs=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():continue
        try:
            group=allowed.get((p/'comm').read_bytes().rstrip())
            if group:procs.append((group,os.open(p/'schedstat',os.O_RDONLY)))
        except (FileNotFoundError,PermissionError,ProcessLookupError):
            continue
    start=time.monotonic()
    minimum=os.open(m.POL/'policy0/scaling_min_freq',os.O_RDONLY)
    trace=[]
    try:
        while time.monotonic()<start+seconds:
            when=time.time()
            mhz=int(os.pread(minimum,18,0))/1000
            cpu=collections.Counter()
            for group,fd in procs:
                try:cpu[group]+=int(os.pread(fd,256,0).split()[0])
                except ProcessLookupError:pass
            trace.append((when,mhz,cpu))
            time.sleep(.003)
    finally:
        for _,fd in procs:os.close(fd)
        os.close(minimum)
    marks=[i for i in range(9,len(trace)-14)if trace[i-1][1]==300 and trace[i][1]>300]
    print('Observed',seconds,'s',len(trace),'samples, pinned above 300',round(st.mean(v[1]>300 for v in trace)*100,2),'%')
    print('Observed',len(marks),'rises at these times after the second in ms')
    print([round(1000*(trace[i][0]%1)) for i in marks[:50]])
    def usage(rows,group):
        if not rows:return 0
        return round(st.mean((trace[k][2][group]-trace[k-1][2][group])/1000 for k in rows))
    for group in sorted(set(allowed.values())):
        print(group,usage(range(1,len(trace)),group),'mean us/sample, from -26 to +40 ms',
             [usage([i+j for i in marks],group)for j in range(-8,13)])
if __name__=='__main__':watch(18)
