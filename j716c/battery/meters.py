"""Do the battery's charge counter, battery current and the system power sensor agree? Runs on battery through forced discharge
(charger stays connected), 70 s light use then 70 s of short tasks. A systemd timer restores charging even if this dies."""
import json,os,statistics as st,subprocess as sp,sys,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'clock'))
sys.argv=[sys.argv[0]]; B=Path('/sys/class/power_supply/macsmc-battery'); rd=lambda p:Path(p).read_text().strip()
HW=next(p for p in Path('/sys/class/hwmon').glob('hwmon*') if (p/'name').read_text().strip()=='macsmc_hwmon')
def ch(l): p=next(p for p in HW.glob('power*_label') if rd(p)==l); return p.with_name(p.name.replace('_label','_input'))
SYS,AC=ch('Total System Power'),ch('AC Input Power'); C=B/'charge_behaviour'
def put(v): sp.run(['sudo','-n','tee',str(C)],input=v,text=True,stdout=sp.DEVNULL,check=True)
W=Path(__file__).resolve().parent.parent/'clock/work'
TASKS=[['bash','-lic','true'],['python3','-c','import json,asyncio,sqlite3,email,http.client,decimal'],['gcc','-O2','-c',str(W/'unit.c'),'-o','/dev/null'],
       ['node','-e','let m={};for(let i=0;i<4e5;i++)m["k"+i%5000]=(m["k"+i%5000]||0)+i']]
def phase(name,secs,busy):
    rows=[]; end=time.monotonic()+secs; n=0; stop=threading.Event()
    def log():
        while not stop.is_set(): rows.append((time.monotonic(),int(rd(SYS))/1e6,int(rd(B/'current_now'))/1e6,int(rd(B/'voltage_now'))/1e6,int(rd(B/'charge_now'))/1e6,int(rd(AC))/1e6)); stop.wait(.2)
    t=threading.Thread(target=log); t.start()
    while time.monotonic()<end:
        if busy: sp.run(TASKS[n%4],stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL); n+=1; time.sleep(.55)
        else: time.sleep(.5)
    stop.set(); t.join(); a,b=rows[0],rows[-1]; T=b[0]-a[0]; v=st.mean(r[3] for r in rows)
    r=dict(name=name,secs=round(T,1),W_system=round(st.mean(r[1] for r in rows),2),W_current=round(-st.mean(r[2]*r[3] for r in rows),2),W_counter=round((a[4]-b[4])*v*3600/T,2),
           mAh=round((a[4]-b[4])*1e3),W_ac=round(st.mean(r[5] for r in rows),2),sys_minmax=[round(min(r[1] for r in rows),1),round(max(r[1] for r in rows),1)],amp_minmax=[round(min(r[2] for r in rows),2),round(max(r[2] for r in rows),2)],tasks=n)
    print(json.dumps(r),flush=True); return r
before=rd(C); assert '[auto]' in before,before
sp.run(['sudo','-n','systemd-run','--quiet','--collect','--unit=eyelinux-charge-restore','--on-active=200','/bin/sh','-c',f'echo auto > {C}'],check=True)
try:
    put('force-discharge'); time.sleep(6); print('behaviour',rd(C),'| status',rd(B/'status'),'| mains online',rd('/sys/class/power_supply/macsmc-ac/online'),'| policy',json.loads(rd('/run/eyelinux-cpu/status'))['policy'])
    R=[phase('light',65,False),phase('tasks',65,True)]
finally:
    put('auto'); sp.run(['sudo','-n','systemctl','stop','eyelinux-charge-restore.timer'],stderr=sp.DEVNULL)
time.sleep(4); print('restored:',rd(C),rd(B/'status'),'policy',json.loads(rd('/run/eyelinux-cpu/status'))['policy'])
(Path(__file__).resolve().parent/'runs'/time.strftime('meters-%H%M%S.json')).write_text(json.dumps(R)+'\n')
