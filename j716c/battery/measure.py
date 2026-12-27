"""Battery use on real battery power: 10 min idle, then everyday tasks in Balanced and Power Saver (order B S S B).
Waits for the charger to be unplugged. Only changes the power mode, and puts it back. TEST=1: 2-minute rehearsal while plugged in."""
import json,os,signal,statistics as st,subprocess as sp,sys,time
from pathlib import Path
H=Path(__file__).resolve().parent; C=H.parent/'clock'; sys.path.insert(0,str(C))
TEST=os.environ.get('TEST')=='1'; IDLE,SETTLE,ROUNDS=(20,3,1) if TEST else (600,120,8)
PS=Path('/sys/class/power_supply'); B=PS/'macsmc-battery'; rd=lambda p:Path(p).read_text().strip(); num=lambda n:int(rd(B/n))
HW=next(p for p in Path('/sys/class/hwmon').glob('hwmon*') if (p/'name').read_text().strip()=='macsmc_hwmon')
SYS=next(p for p in HW.glob('power*_label') if rd(p)=='Total System Power'); SYS=SYS.with_name(SYS.name.replace('_label','_input'))
plugged=lambda:any(rd(p/'online')=='1' for p in PS.iterdir() if (p/'online').exists() and rd(p/'type') in('Mains','USB'))
bright=lambda:'/'.join(rd(f'/sys/class/backlight/apple-panel-bl/{n}') for n in('brightness','max_brightness'))
def mode(m=None): return sp.run(['powerprofilesctl',*(['set',m] if m else ['get'])],check=True,capture_output=True,text=True,timeout=20).stdout.strip()
def policy():
    x=json.loads(rd('/run/eyelinux-cpu/status')); return f"{x['policy']}/{x['state']}"
class Stop(Exception): pass
def ok():
    if not TEST and plugged(): raise Stop('the charger was connected')
    if num('capacity')<20: raise Stop('the battery is below 20%')
OUT=H/'runs'/time.strftime('%Y%m%d-%H%M%S'+('-test' if TEST else '')+'.json'); R=dict(test=TEST,parts=[])
def save(): OUT.write_text(json.dumps(R,indent=1)+'\n')
def say(*a): print(*a,flush=True)
def part(name,run):
    ok(); c,t=num('charge_now'),time.monotonic(); r=dict(name=name,mode=mode(),brightness=bright(),charge_start=c); r.update(run())
    s=time.monotonic()-t; v=num('voltage_now')/1e6; r.update(seconds=round(s,1),controller=policy(),charge_end=num('charge_now'),W_charge=round((c-num('charge_now'))/1e6*v*3600/s,2)); R['parts'].append(r); save(); ok(); return r
def idle():
    w,b=[],[]; end=time.monotonic()+IDLE
    while time.monotonic()<end:
        w.append(int(rd(SYS))/1e6); b.append(abs(num('current_now'))/1e6*num('voltage_now')/1e6); time.sleep(1)
        if len(w)%5==0: ok()
    return dict(W_system=round(st.mean(w),2),W_median=round(st.median(w),2),W_battery=round(st.mean(b),2))
def tasks():
    log=C/'runs/burst.jsonl'; n=len(log.read_text().splitlines()); sp.run([sys.executable,str(C/'burst.py'),'battery-'+mode(),str(ROUNDS)],check=True)
    x=json.loads(log.read_text().splitlines()[n]); return dict(W_system=round(x['J']/x['seconds'],2),ms={k:round(st.median(v),1) for k,v in x['ms'].items()},quiet=x['quiet'],peak_C=round(x['peak_C'],1))
def main():
    full=num('energy_full')/1e6; R.update(kernel=os.uname().release,full_Wh=full,design_Wh=num('energy_full_design')/1e6,at=time.time())
    if not TEST and plugged():
        say('\nUnplug the charger and any USB-C cable or dock now. Then leave the Mac alone for about 20 minutes.'); end=time.monotonic()+3600
        while plugged():
            if time.monotonic()>end: raise Stop('nobody unplugged it within an hour')
            time.sleep(1)
    say('Running on battery.' if not TEST else 'Rehearsal.','Do not touch the keyboard or trackpad.'); old=mode(); why=None
    try:
        time.sleep(SETTLE); say('1 of 5: idle'); part('idle',idle)
        for i,m in enumerate(('balanced','power-saver','power-saver','balanced')):
            say(f'{i+2} of 5: everyday tasks, {m}'); mode(m); time.sleep(3); part('tasks',tasks)
    except Stop as e: why=str(e)
    finally: mode(old); R['stopped']=why; R['mode_after']=mode(); save()
    say('\n--- Result ---' if not why else f'\n--- Stopped early: {why} ---')
    for p in R['parts']:
        w=p['W_system']; say(f"{p['name']:6} {p['mode']:12} {w:6.2f} W  = {full/w:4.1f} h on a full battery"+('' if TEST else f"   (from the charge counter: {p['W_charge']:.2f} W)"))
    say(f'Saved in {OUT}\nYou can plug in again.')
signal.signal(signal.SIGTERM,lambda *_:sys.exit(1))
try: main()
except Stop as e: say(f'Not measured: {e}')
except KeyboardInterrupt: say('Stopped. The power mode is back as it was.')
