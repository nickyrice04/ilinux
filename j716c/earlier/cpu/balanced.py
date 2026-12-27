#!/usr/bin/python3 -IB
"""Request up to 2,652 MHz during sustained CPU work on AC. This is temporary and machine-wide."""
from pathlib import Path
import argparse,os,sys,signal,time,subprocess as sp
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from lab import acquire,signals,clock,display,need,BASE,POL
import ceiling as guard
from compare import temporary,payload,privilege

MODE='2652'
HZ=os.sysconf('SC_CLK_TCK')
POLL=.25
MAX_ON=16.
COOL=21.
def stamp():
    row=Path('/proc/stat').read_text().splitlines()[0].split()
    need(row[0]=='cpu' and len(row)>=9,'missing cpu counters')
    return clock(),sum(int(row[i])for i in (1,2,3,6,7))
def busy(a,b):
    dt=b[0]-a[0]
    need(.1<=dt<1.6 and b[1]>=a[1],'CPU counters or clock discontinuity')
    return (b[1]-a[1])/(dt*HZ)
def preflight():
    need(os.getuid()>0 and os.sched_getaffinity(0)==set(range(18)),'expected the normal desktop user with 18 CPUs')
    guard.baseline()
    need(all((POL/f'policy{i}/scaling_governor').read_text().strip()=='schedutil'for i in (0,6,12)),'governor changed')
    need(guard.PLAN[MODE]==(2652000,2652000,2580000),'guard profile mismatch')
    need(display()>0,'panel is off')
    need(len(payload())>1000,'missing guard')
    stamp()

class Rule:
    """Use two busy intervals to enter, three light intervals to leave."""
    def __init__(self):
        self.high=self.low=0
        self.until=0.
    def start(self,load,temp,now,end):
        hot=load>=6 and temp<63 and now>=self.until and end-now>=5.
        self.high=self.high+1 if hot else 0
        if self.high<2:return False
        self.high=self.low=0
        return True
    def stop(self,load,temp,elapsed,remaining):
        self.low=self.low+1 if load<3 else 0
        if temp>=73:return 'warm'
        if remaining<=0:return 'end'
        if elapsed>=MAX_ON:return 'time limit'
        if self.low>=3:return 'light work'
        return ''
    def cooldown(self,now):
        self.high=self.low=0
        self.until=now+COOL

class Live:
    """Only collect power state. No application names, window contents or logs."""
    def __init__(self,announce,mode=MODE):
        need(mode in ('2304','2652'),'unsupported session mode')
        self.mode=mode
        self.tick=self.check=None
        self.cancelled=None
        self.notice=announce
        self.rule=Rule()
    def sample(self):
        if self.cancelled and self.cancelled():raise RuntimeError('measurement stopped')
        if self.tick:self.tick()
        t=guard.sample()
        actual=guard.limits()
        temp=max(t['die_c'],int(Path('/sys/class/hwmon/hwmon10/temp7_input').read_text())/1000)
        need(0<temp<84,'sensor or temperature')
        x=dict(request=t['requested_khz'],maximum=actual,C=temp)
        if self.check:self.check(x)
        else:need(x['request']==2100000 and actual==BASE,'another controller is active')
        return x
    def rest(self,seconds,until,timeout):
        start=clock()
        while True:
            x=self.sample()
            if clock()-start>=seconds and until(x):return x
            need(clock()-start<timeout,'controller timed out')
            time.sleep(.09)
    def interval(self,deadline):
        need(self.mode in ('2304','2652'),'unsupported session mode')
        self.notice('request')
        reason='stop'
        with temporary(self,self.mode,prewarm=False) as (pulse,_):
            start=clock();prev=stamp();fast=False
            while True:
                time.sleep(POLL)
                t=self.sample()
                cur=stamp();load=busy(prev,cur);prev=cur
                if pulse.fast_at and not fast:
                    fast=True
                    self.notice('active')
                if display()<=0:reason='panel off'
                else:reason=self.rule.stop(load,t['C'],cur[0]-start,deadline-cur[0])
                if reason:break
            pulse.stop()
        self.rule.cooldown(clock())
        self.notice('stock '+reason)
        return reason
    def session(self,seconds):
        stop=clock()+seconds
        prev=stamp()
        while clock()<stop:
            time.sleep(POLL)
            t=self.sample()
            if display()<=0:break
            cur=stamp();load=busy(prev,cur);prev=cur
            if self.rule.start(load,t['C'],cur[0],stop):
                why=self.interval(stop)
                if why in ('end','panel off','warm'):break
                prev=stamp()
def announce(label):
    messages={
        'request':'Heavy CPU load detected. Requesting 2,652 MHz.',
        'active':'CPU limits now 2,652 / 2,652 / 2,580 MHz.',
        'stock light work':'Load fell. Stock limits verified.',
        'stock time limit':'Burst complete. Stock limits verified.',
        'stock end':'Session ended. Stock limits verified.',
        'stock panel off':'Panel off. Stock limits verified.',
        'stock warm':'Temperature stop. Stock limits verified.',
    }
    print(messages.get(label,label),flush=True)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    which=parser.add_mutually_exclusive_group(required=True)
    which.add_argument('--check',action='store_true',help='read-only readiness check')
    which.add_argument('--session',metavar='SECONDS',type=int,help='monitor AC workload for 15 to 1798 seconds')
    args=parser.parse_args()
    with acquire():
        preflight()
        if args.check:
            print('Ready. AC, stock limits, guard, panel, counters and sensors verified.');return
        need(15<=args.session<=1798,'use 15 to 1798 seconds')
        privilege()
        preflight()
        print('Watching for heavy CPU work on AC. Run jobs in a separate window. Ctrl+C stops monitoring.',flush=True)
        try:
            Live(announce).session(args.session)
        finally:
            need(guard.original(),'RESTORE UNCONFIRMED. Run sudo ilinux-cpu safe')
            print('Stock limits verified.',flush=True)
if __name__=='__main__':
    signals()
    try:main()
    except KeyboardInterrupt:sys.exit(130)
    except (OSError,RuntimeError,sp.SubprocessError)as exc:sys.exit('Stopped. '+str(exc))
