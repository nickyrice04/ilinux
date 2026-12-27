"""Does software decoding cost less when its threads are not pushed to full clocks? Changes only this test's own process group.
ffmpeg, real-time pace, no picture. hint = as any app today; free = no push; lowN = also capped at N% of the fastest core."""
import json,os,statistics as st,subprocess as sp,sys,time
from pathlib import Path
H=Path(__file__).resolve().parent; sys.argv=[sys.argv[0],'--rehearse']+sys.argv[1:]; import live_decode as L
L.panel=L.PANEL.read_text(); L.BUDGET=235
U=os.getuid(); BASE=Path(f'/sys/fs/cgroup/user.slice/user-{U}.slice/user@{U}.service/app.slice'); secs=7
clips=[c for c in L.MAIN if c[0] in ('h264-1080p60','vp9-2160p60','av1-1080p60')]; modes={'hint':('max','max'),'free':('0','max'),'low50':('0','50'),'low30':('0','30')}
def one(name,f,mode,i):
    unit=f'claude-soft-{os.getpid()}-{i}'; cmd,env=L.ffmpeg(f,False,'',(['-readrate','1','-stream_loop','-1'],['-frames:v',str(secs*60),'-f','null']),['-'])
    env.update(XDG_RUNTIME_DIR=os.environ['XDG_RUNTIME_DIR'],DBUS_SESSION_BUS_ADDRESS=os.environ.get('DBUS_SESSION_BUS_ADDRESS',''))
    m=modes[mode]; g=BASE/(unit+'.scope'); pre='' if not m else f'echo {m[0]} > {g}/cpu.uclamp.min; echo {m[1]} > {g}/cpu.uclamp.max; '
    x=L.watch(['systemd-run','--user','--scope','-q','--slice=app.slice','--unit='+unit,'-p','CPUWeight=100','-p','MemoryMax=2G','-p','MemorySwapMax=0','bash','-c',pre+'exec "$@"','b',*cmd],env,secs+6,True)
    w=[b for a,b in x['rows'] if a>=2.5]; r=dict(clip=name,mode=mode,ok=x['ok'],W=round(st.mean(w),2),cores=round(x['cpu_s']/x['wall'],3),late_s=round(x['wall']-secs,2),other=round(x['other_cpu_s']/x['wall'],2),why=x['why'],raw=x['rows']); L.note(**r); return r
order=['hint','free','low50','low30','low30','low50','free','hint']
e=time.monotonic()+30
while time.monotonic()<e and L.therm()['die_c']>60: time.sleep(1)
L.T0=time.monotonic(); L.idle('before',5); i=0
for m in order:
    for c in clips: i+=1; one(c[0],c[1],m,i)
L.idle('after',5)
S={}
for x in L.R['steps']:
    if 'mode' in x: S.setdefault((x['clip'],x['mode']),[]).append(x)
for (c,m),v in sorted(S.items()): print(f"{c:14}{m:6} W {[x['W'] for x in v]} cores {[x['cores'] for x in v]} late {[x['late_s'] for x in v]} other {[x['other'] for x in v]}")
