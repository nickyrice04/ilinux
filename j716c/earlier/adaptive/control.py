#!/usr/bin/python3 -IB
"""Read or choose an installed policy. Unprivileged. No frequency writes or sudo."""
import argparse, json, os, stat, sys, time
from pathlib import Path

MODES = {'stock':b'S','auto':b'A','economy':b'E','desktop':b'D','quiet':b'Q',
         'work':b'F','responsive':b'R','low':b'I','idle':b'L',
         'adaptive':b'H','efficient':b'J'}
NAMES = {c.decode(): name for name,c in MODES.items()}
SUMMARY = Path('/run/eyelinux-cpu/status')
MODE = Path('/var/lib/eyelinux-cpu/mode')
SYSTEM = Path('/run/ilinux-cpu')
POL = Path('/sys/devices/system/cpu/cpufreq')
AC = Path('/sys/class/power_supply/macsmc-ac/online')
WAKE = Path('/var/lib/eyelinux-response/active')
SINGLE = Path('/var/lib/eyelinux-light/level')
TIMING = Path('/var/lib/eyelinux-cadence/active')
TIMINGS = ('standard','early','short')
BURSTS = (0,3240,3696,4044,4308,4608)

def timing():
    if not TIMING.exists():return 'standard'
    raw=TIMING.read_bytes()
    if raw in (b'a',b'b'):
        age=time.time()-TIMING.stat().st_mtime
        if not 0<=age<100 or age>time.clock_gettime(time.CLOCK_BOOTTIME):return 'standard'
        raw=b'1' if raw==b'a' else b'2'
    if raw not in (b'0',b'1',b'2'):raise RuntimeError('unknown timing setting')
    return TIMINGS[int(raw)]

def set_timing(choice,*,temporary=False):
    if choice not in TIMINGS or os.getuid()!=os.geteuid() or os.getuid()!=1000:
        raise RuntimeError('unknown timing control or account')
    if choice!='standard' and (single()>3696 or WAKE.read_bytes()!=b'1'):
        raise RuntimeError('early timing requires wakeups and a single-thread setting up to 3696')
    fd=os.open(TIMING,os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    try:
        m=os.fstat(fd)
        if not stat.S_ISREG(m.st_mode) or m.st_size!=1 or m.st_uid!=os.getuid() or m.st_nlink!=1 or m.st_mode&0o022:
            raise RuntimeError('unexpected timing control')
        digit=TIMINGS.index(choice)
        value=bytes([96+digit]) if temporary and digit else str(digit).encode('ascii')
        if os.pwrite(fd,value,0)!=1 or timing()!=choice:
            raise RuntimeError('unable to request timing')
        return os.fstat(fd).st_mtime_ns
    finally:
        os.close(fd)

def single():
    raw=SINGLE.read_bytes()
    if len(raw)==1 and raw in b'abcde':
        age=time.time()-SINGLE.stat().st_mtime
        if not 0<=age<110 or age>time.clock_gettime(time.CLOCK_BOOTTIME):return 0
        raw=bytes([raw[0]-48])
    if len(raw)!=1 or raw not in b'012345':raise RuntimeError('unknown light profile')
    return BURSTS[int(raw)]

def set_single(mhz,*,temporary=False):
    if type(mhz) is not int or mhz not in BURSTS or os.getuid()!=os.geteuid() or os.getuid()!=1000:
        raise RuntimeError('unknown light setting or account')
    if mhz>3696 and timing()!='standard':raise RuntimeError('select standard timing first')
    fd=os.open(SINGLE,os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    try:
        m=os.fstat(fd)
        if not stat.S_ISREG(m.st_mode) or m.st_size!=1 or m.st_uid!=os.getuid() or m.st_nlink!=1 or m.st_mode&0o022:
            raise RuntimeError('unexpected light control')
        digit=BURSTS.index(mhz)
        value=bytes([96+digit]) if temporary and digit else str(digit).encode('ascii')
        if os.pwrite(fd,value,0)!=1 or single()!=mhz:
            raise RuntimeError('unable to request light setting')
        return os.fstat(fd).st_mtime_ns
    finally:
        os.close(fd)

def wake(enable):
    if type(enable) is not bool or os.getuid()!=os.geteuid() or os.getuid()!=1000:
        raise RuntimeError('local account required')
    fd = os.open(WAKE,os.O_WRONLY|os.O_CLOEXEC|os.O_NONBLOCK|os.O_NOFOLLOW)
    try:
        m=os.fstat(fd)
        if (not stat.S_ISREG(m.st_mode) or m.st_size!=1 or m.st_nlink!=1 or
            m.st_uid!=os.getuid() or m.st_mode&0o022):
            raise RuntimeError('unexpected control')
        x=b'1' if enable else b'0'
        if os.pwrite(fd,x,0)!=1 or WAKE.read_bytes()!=x:raise RuntimeError('response control')
    finally:
        os.close(fd)

def status():
    return json.loads(SUMMARY.read_bytes())

def selection():
    return NAMES[MODE.read_bytes().decode('ascii')]

def select(name,wait=4):
    if name not in MODES or os.getuid()!=os.geteuid() or os.getuid()!=1000:
        raise RuntimeError('normal local account and installed profile required')
    status()
    if name in ('adaptive','efficient') and not WAKE.is_file():
        raise RuntimeError('the optional response component is absent')
    fd = os.open(MODE,os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    try:
        m = os.fstat(fd)
        if (not stat.S_ISREG(m.st_mode) or m.st_uid!=os.getuid() or m.st_nlink!=1 or
            m.st_size!=1 or m.st_mode&0o022):
            raise RuntimeError('unexpected profile file')
        if os.pwrite(fd,MODES[name],0)!=1: raise RuntimeError('profile write failed')
        stamp=os.fstat(fd).st_mtime_ns
    finally:
        os.close(fd)
    end = time.monotonic()+wait
    while time.monotonic()<end:
        s = status()
        if NAMES.get(s['profile'])==name and (name!='stock' or s['state']=='stock selected'):
            return stamp
        time.sleep(.05)
    raise RuntimeError('profile not acknowledged. Check systemctl status eyelinux-cpu')

def show():
    info = json.loads((SYSTEM/'thermal.json').read_bytes())
    maximums = [int((POL/f'policy{n}/scaling_max_freq').read_bytes())//1000 for n in (0,6,12)]
    minimums = [int((POL/f'policy{n}/scaling_min_freq').read_bytes())//1000 for n in (0,6,12)]
    actual = [int((POL/f'policy{n}/scaling_cur_freq').read_bytes())//1000 for n in (0,6,12)]
    if SUMMARY.is_file():
        s=status()
        selected=selection()
        print('Policy',selected,' · ',s['state'],' · ', 'AC' if int(AC.read_bytes()) else 'battery')
        if s.get('policy'):
            # eyelinux-clockd: the power profile sets the ceiling, and only heat lowers it.
            top=min(int(s['request_khz']),4608000)//1000
            print('Power profile',s['policy'],' · ',f'up to {top} MHz',' · ',f"heat limit {info['config']['die_high_c']:.0f} °C")
        elif selected in ('adaptive','efficient'):
            heavy = 2652 if selected=='adaptive' else 2304
            print(f'On AC when cool · 2964 MHz burst · {heavy} MHz for sustained parallel work')
        if SINGLE.is_file() and not s.get('policy'):
            limit=single()
            span=2.1 if timing()=='short' else 7
            print('Extra single-thread allowance in adaptive mode',f'{limit} MHz, up to {span} s' if limit else 'off')
        if TIMING.is_file() and not s.get('policy'):print('Adaptive response timing',timing())
        if WAKE.is_file() and not s.get('policy'):
            print('Cool request wakeups', 'on' if WAKE.read_bytes()==b'1' else 'off')
    else: print('Automatic service is inactive or not installed.')
    print('Request',int((SYSTEM/'request').read_bytes())//1000,'MHz · limits',*maximums,'MHz')
    print('Minimums',*minimums,'MHz · governor',(POL/'policy0/scaling_governor').read_text().strip())
    print('Current',*actual,'MHz · hotspot',info['die_c'],'°C · fans',*info['fans_rpm'],'RPM')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__,
        epilog='Run with no arguments for current readings. A selected profile persists across logins and boots.')
    p.add_argument('profile',nargs='?',default='status',choices=['status']+list(MODES),
        help='adaptive for automatic AC scaling, stock for the original limits. Other profiles are experimental.')
    p.add_argument('--wake',choices=['on','off'],help='enable or disable early checks by the installed response option')
    p.add_argument('--single',choices=['off']+[str(v)for v in BURSTS[1:]],help='optional guarded single-thread ceiling on AC')
    p.add_argument('--timing',choices=TIMINGS,help='optional earlier response on AC')
    args=p.parse_args()
    try:
        if args.timing is not None:
            if args.profile!='status' or args.wake or args.single:p.error('change one control at a time')
            status()
            if not TIMING.is_file():raise RuntimeError('timing option not installed')
            set_timing(args.timing)
        if args.single is not None:
            if args.profile!='status' or args.wake:p.error('change one control at a time')
            status()
            if not SINGLE.is_file():raise RuntimeError('extra single-thread option not installed')
            set_single(0 if args.single=='off' else int(args.single))
        if args.wake is not None:
            if args.profile!='status':p.error('change one control at a time')
            status()
            wake(args.wake=='on')
        if args.profile!='status': select(args.profile)
        show()
    except (KeyError,ValueError,RuntimeError,OSError) as exc:
        sys.exit('Cannot confirm the CPU profile. '+str(exc))
