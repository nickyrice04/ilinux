#!/usr/bin/env python3
"""Run the real controller, both the installed one and the adapted one, inside a made-up machine.

/sys, /run, /var and the kernel release are plain files in our own folder, shown to the program with bwrap.
Nothing of the real machine is reachable: no real sysfs, no network, no privileges. About 20 s."""
import json,os,shutil,subprocess,sys,time
from pathlib import Path
H=Path(__file__).resolve().parent; N=H.parent; W=H/'work-clock'
NEW=N/'clock/work/clockd-test'; OLD=N.parent/'clock/clockd'
M=Path('/sys/devices/system/cpu/cpufreq/policy0/scaling_available_frequencies').read_text().split()
P=Path('/sys/devices/system/cpu/cpufreq/policy12/scaling_available_frequencies').read_text().split()
def w(p,s): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(str(s)+'\n')
def machine(name,release='7.3.0-1-58-ARCH',labels=('TCMa','TCMb','TVD0'),trip=None,fans=2,policies=(0,6,12),driver='apple-cpufreq',profile='performance',temp=45000,top=None,request=None):
    r=W/name; shutil.rmtree(r,ignore_errors=True); s=r/'sys'
    for n in policies:
        f=P if n==12 else M; d=s/f'devices/system/cpu/cpufreq/policy{n}'
        w(d/'scaling_available_frequencies',' '.join(f)); w(d/'cpuinfo_max_freq',top or max(map(int,f))); w(d/'scaling_driver',driver); w(d/'scaling_max_freq',1344000)
    h=s/'class/hwmon/hwmon3'
    for i,l in enumerate(labels,1): w(h/f'temp{i}_label',l); w(h/f'temp{i}_input',temp if 'TCMb' in l else 30000)
    for i in range(1,fans+1):
        for k,v in dict(target=0,min=1350,max=5349,input=0).items(): w(h/f'fan{i}_{k}',v)
    if trip is not None:
        z=s/'class/thermal/thermal_zone2'; w(z/'type','soc-die-thermal'); w(z/'trip_point_0_temp',trip); w(z/'trip_point_0_type','passive')
        for i,c in enumerate((0,6,12)): w(s/f'class/thermal/cooling_device{i}/type',f'cpufreq-cpu{c}'); (z/f'cdev{i}').symlink_to(f'../cooling_device{i}'); w(z/f'cdev{i}_trip_point',0)
        w(s/'class/thermal/thermal_zone1/type','macsmc_soc_die'); w(s/'class/thermal/thermal_zone1/trip_point_0_temp',100000)
    w(s/'class/platform-profile/platform-profile-0/profile',profile); w(s/'class/power_supply/macsmc-ac/online',1); w(s/'class/backlight/apple-panel-bl/actual_brightness',200)
    w(s/'fs/cgroup/user.slice/cpu.uclamp.min','0.00')
    w(r/'var/lib/eyelinux-cpu/mode','H'); w(r/'var/lib/eyelinux-cpu/inhibit',''); (r/'run/eyelinux-cpu').mkdir(parents=True)
    if request: w(r/'run/ilinux-cpu/request',request)
    w(r/'osrelease',release); return r
def start(r,prog):
    c=['bwrap','--unshare-all','--uid','0','--gid','0','--die-with-parent','--ro-bind','/usr','/usr','--symlink','usr/lib','/lib','--symlink','usr/lib','/lib64','--dev','/dev','--proc','/proc',
       '--ro-bind',r/'osrelease','/proc/sys/kernel/osrelease','--bind',r/'sys','/sys','--bind',r/'run','/run','--bind',r/'var','/var','--ro-bind',prog,'/clockd','/clockd']
    return subprocess.Popen(list(map(str,c)),stdout=open(r/'out.txt','w'),stderr=subprocess.STDOUT)
def look(r):
    d=r/'sys/devices/system/cpu/cpufreq'
    try: st=json.loads((r/'run/eyelinux-cpu/status').read_text())
    except (OSError,ValueError): st={}
    try: th=json.loads((r/'run/ilinux-cpu/thermal.json').read_text())
    except (OSError,ValueError): th={}
    return dict(caps=[int((p/'scaling_max_freq').read_text()) for p in sorted(d.glob('policy*'))],status=st,heat=th.get('config',{}).get('die_high_c'),fan=[int(f.read_text()) for f in sorted((r/'sys/class/hwmon/hwmon3').glob('fan*_target'))],out=(r/'out.txt').read_text() if (r/'out.txt').exists() else '')
FULL=[4380000,4608000,4380000]; SAFE=[1992000,1980000,1992000]   # policy0, policy12, policy6: the highest step at or below 2.1 GHz
R79='7.3.0-1-79-ARCH'; Z=dict(release=R79,trip=100000); R100='7.3.0-1-100-ARCH'; C=dict(release=R100,trip=100000)
# name: (made-up machine, expected ceilings, expected "unfamiliar", expected heat limit)
CASES={
 '100, performance':(C,FULL,None,101),
 '100, balanced':(dict(C,profile='balanced'),FULL,None,95),
 '100, power saver':(dict(C,profile='low-power'),SAFE,None,106),
 '100, kernel limit not visible':(dict(release=R100),FULL,None,101),
 '100, very hot':(dict(C,temp=112000),SAFE,None,101),
 '100, no fans':(dict(C,fans=0),SAFE,'unknown fans',106),
 '58, performance':(dict(),FULL,None,104),
 '58, balanced':(dict(profile='balanced'),FULL,None,95),
 '58, power saver':(dict(profile='low-power'),SAFE,None,106),
 '79, performance':(Z,FULL,None,101),
 '79, balanced':(dict(Z,profile='balanced'),FULL,None,95),
 '79, power saver':(dict(Z,profile='low-power'),SAFE,None,106),
 '79, kernel limit not visible':(dict(release=R79),FULL,None,101),
 '79 clk1, performance':(dict(Z,release='7.3.0-1-79-clk1-ARCH'),FULL,None,101),
 '79, very hot':(dict(Z,temp=112000),SAFE,None,101),
 'kernel 84':(dict(Z,release='7.3.0-1-84-ARCH'),SAFE,'unknown kernel',106),
 'kernel 84, 4608 MHz requested':(dict(Z,release='7.3.0-1-84-ARCH',request=4608000),SAFE,'unknown kernel',106),
 '79, sensor renamed':(dict(Z,labels=('TCMa','SoC Temperature')),SAFE,'no hot spot sensor',None),
 '79, second look-alike sensor':(dict(Z,labels=('TCMb','TCMb max')),SAFE,'more than one hot spot sensor',106),
 '79, no fans':(dict(Z,fans=0),SAFE,'unknown fans',106),
 '79, other CPU driver':(dict(Z,driver='apple-clpc-cpufreq'),SAFE,'unknown CPU clocks',106),
 '79, other top clock':(dict(Z,top=5000000),SAFE,'unknown CPU clocks',106),
 '79, one group of cores missing':(dict(Z,policies=(0,6)),SAFE[::2],'unknown CPU clocks',106),
 '79, kernel limit at 85 C':(dict(Z,trip=85000),SAFE,'unknown kernel heat limit',106),
}
def main():
    bad=0; run={}
    for i,(name,(m,*_)) in enumerate(CASES.items()): r=machine(f'new{i}',**m); run[name]=(r,start(r,NEW))
    # The installed program, on the same 58 and 79, to compare.
    for name in ('58, performance','58, balanced','58, power saver','79, performance'): r=machine('old-'+name.replace(', ','-').replace(' ','-'),**CASES[name][0]); run['old '+name]=(r,start(r,OLD))
    late=machine('late',**Z); hw=late/'sys/class/hwmon/hwmon3'; hw.rename(late/'kept'); pl=start(late,NEW)   # the sensor driver arrives late, as at every start
    time.sleep(7); early=look(late); (late/'kept').rename(hw); time.sleep(8)
    res={n:look(r) for n,(r,_) in run.items()}; res['late']=look(late)
    def say(ok,name,why=''):
        nonlocal bad; bad+=not ok; print('ok  ' if ok else 'FAIL',name,why)
    for name,(m,caps,odd,heat) in CASES.items():
        g=res[name]; ok=g['caps']==caps and g['status'].get('unfamiliar')==odd and (heat is None or g['heat']==heat) and (odd is None)==('unknown' not in g['out'] and 'sensor' not in g['out'])
        say(ok,name,'' if ok else g)
    for name in ('58, performance','58, balanced','58, power saver'):
        a,b=res[name],res['old '+name]; [x['status'].pop('since',0) for x in (a,b)]; say((a['caps'],a['status'],a['heat'],a['fan'])==(b['caps'],b['status'],b['heat'],b['fan']),name+': same as the installed program','')
    g=res['old 79, performance']; say(g['caps']==FULL and g['heat']==104,'the installed program does run at full clocks on 79, unchecked')
    say(res['79, very hot']['fan']==[5349,5349],'very hot: fans at full'); say(early['caps']==SAFE and res['late']['caps']==FULL and 'unfamiliar' not in res['late']['status'],'late sensor: safe until it is there, full after')
    for _,p in [*run.values(),(late,pl)]: p.terminate()   # bwrap forwards nothing: ends the sandbox
    for _,p in [*run.values(),(late,pl)]: p.wait(5)
    # The unit's own way back.
    r=machine('restore',**dict(Z,temp=50000)); [w(f,4380000) for f in (r/'sys/devices/system/cpu/cpufreq').glob('*/scaling_max_freq')]; [w(r/f'sys/class/hwmon/hwmon3/fan{i}_target',3000) for i in (1,2)]
    c=['bwrap','--unshare-all','--uid','0','--gid','0','--ro-bind','/usr','/usr','--symlink','usr/lib','/lib','--symlink','usr/lib','/lib64','--dev','/dev','--proc','/proc','--bind',r/'sys','/sys','--bind',r/'run','/run','--bind',r/'var','/var','--ro-bind',NEW,'/clockd','/clockd','--restore-safe']
    subprocess.run(list(map(str,c)),check=True,timeout=10); g=look(r); say(g['caps']==SAFE and g['fan']==[0,0],'--restore-safe on 79: safe clocks, fans back with the firmware')
    print('all good' if not bad else f'{bad} problem(s)'); return bad>0
if __name__=='__main__': sys.exit(main())
