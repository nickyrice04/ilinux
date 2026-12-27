"""Differences of read-only CPUFreq and CPUIdle statistics on J716c.

Frequency requests and kernel idle accounting have different denominators.
Do not subtract one from the other, infer residency in hardware power states,
or reset the kernel statistics.
"""
from pathlib import Path
import os,time

CPU=Path('/sys/devices/system/cpu')
START=(0,6,12)
STOCK=(1992,1992,1980)
def need(value,why):
    if not value:raise ValueError(why)
def read():
    start=time.monotonic()
    need((CPU/'online').read_text().strip()=='0-17' and
         (CPU/'cpuidle/current_driver').read_text().strip()=='apple_idle','CPU layout or idle driver changed')
    steps=[]
    idle=[]
    for i in START:
        area=CPU/'cpufreq'/f'policy{i}'
        need((area/'scaling_driver').read_text().strip()=='apple-cpufreq','CPU frequency driver changed')
        rows=[[int(k)//1000,int(t)]for k,t in (line.split()for line in
              (area/'stats/time_in_state').read_text().splitlines())]
        steps.append(rows)
    for i in range(18):
        base=CPU/f'cpu{i}/cpuidle'
        idle.append(sum(int((base/f'state{n}/time').read_bytes())for n in (0,1)))
    stop=time.monotonic()
    return dict(t=(start+stop)/2,span_s=stop-start,hz=os.sysconf('SC_CLK_TCK'),freq=steps,idle_us=idle)

def compare(a,b):
    dt=b['t']-a['t']
    need(dt>1 and a['hz']==b['hz']==100 and max(a['span_s'],b['span_s'])<.2,'counter bounds')
    result={}
    for i,stock,start,end in zip(START,STOCK,a['freq'],b['freq'],strict=True):
        before=dict(start)
        after=dict(end)
        need(len(start)==len(before)==len(end)==len(after) and
             before.keys()==after.keys() and min(before)==300 and stock in before,'frequency table')
        ticks={k:after[k]-v for k,v in before.items()}
        total=sum(ticks.values())
        # Each state's total is rounded to centiseconds independently.
        need(min(ticks.values())>=0 and total>0 and
             abs(dt-total/a['hz'])<=.3,'counter reset or timing gap')
        def pct(threshold):
            return sum(v for k,v in ticks.items()if k>threshold)*100/total
        result[f'group{i}']=dict(minimum_pct=ticks[300]*100/total,
            above_stock_pct=pct(stock),above_2964_pct=pct(2964),
            top_MHz=max(k for k,v in ticks.items()if v))
    need(len(a['idle_us'])==len(b['idle_us'])==18,'idle accounting length')
    idle=[y-x for x,y in zip(a['idle_us'],b['idle_us'],strict=True)]
    need(min(idle)>=0,'idle counter reset')
    return dict(elapsed_s=dt,idle_cpu_pct=100*sum(idle)/(18*dt*1e6),**result)

def stages(data):
    a,b,c=data
    return dict(work=compare(a,b),rest=compare(b,c))
