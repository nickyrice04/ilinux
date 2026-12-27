"""Sensor refresh rate, and CPU floor/power during an offscreen GPU load. probe.py sensor | gpu LABEL"""
import sys,time,subprocess as sp,statistics as st,json
sys.path.insert(0,'.')
from burst_lib import PWR,HOT,POL,H
B='/home/omarchy/eyelinux/build/match/bin/'
if sys.argv[1]=='sensor':
    p=sp.Popen([B+'cpubench','fma','-t','6','-r','1','-s','4'],stdout=sp.DEVNULL);a=time.monotonic();T=[];P=[]
    while time.monotonic()-a<7:
        t=time.monotonic()-a;T.append((t,HOT.read_text()));P.append((t,PWR.read_text()));time.sleep(.01)
    p.wait()
    for n,s in (('hotspot',T),('power',P)):
        c=[b[0] for x,b in zip(s,s[1:]) if x[1]!=b[1]];d=[b-x for x,b in zip(c,c[1:])]
        print(n,'changes',len(c),'median gap ms',round(st.median(d)*1e3),'max',round(max(d)*1e3))
    print([(round(t,1),int(v)//1000) for t,v in T[::60]])
else:
    p=sp.Popen([B+'glbench']+sys.argv[3:],stdout=sp.PIPE,stderr=sp.STDOUT,text=True);s=[]
    a=time.monotonic()
    while p.poll() is None and time.monotonic()-a<40:
        s.append((int(PWR.read_text())/1e6,int(HOT.read_text())/1e3,[int((q/'scaling_min_freq').read_text())//1000 for q in POL],[int((q/'scaling_cur_freq').read_text())//1000 for q in POL]));time.sleep(.1)
    if p.poll() is None:p.kill()
    print(sys.argv[2],'W',round(st.mean(x[0] for x in s),1),'peak C',max(x[1] for x in s),'floor raised in',sum(x[2][0]>300 for x in s),'of',len(s),'floors',sorted({tuple(x[2]) for x in s}))
    print(p.stdout.read()[-900:])
