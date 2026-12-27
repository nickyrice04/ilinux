#!/usr/bin/python3 -IB
"""Read-only J716c battery experiment. Never changes brightness, radios, power settings or boot state."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import statistics
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[2]/'toolchain')]
REL,STOCK='7.3.0-1-100-ARCH','7.3.0-1-58-ARCH'   # the new kernel and today's. Copy of summit/clk79/idle.py
from smc import Controller

SCHEMA='clk79-idle/2'
SYS=Path('/sys')
STEP=5
DURATION=600
FIXED=('panel','max_panel','blank','keyboard','radio','usb','profile','policy','sd')
BASELINE='7.3.0-1-58-ARCH'
DRIVERS={'wifi':'apple_centauri_t6050','bluetooth':'btcentauri_t6050','reader':'sdhci-pci'}
STATES=('clkpm','l1_aspm','l1_1_aspm','l1_2_aspm')


def require(test,message):
    if not test:raise ValueError(message)


def counter(t):
    return time.clock_gettime(t)


def read(path):
    return path.read_text().strip()


def links():
    # Linux exports cached policy bits here. Never read endpoint config
    # space. Missing attributes are distinct from exposed, disabled ones.
    snapshot={}
    for kind,driver in DRIVERS.items():
        devices=[p for p in (SYS/'bus/pci/drivers'/driver).glob('*:*')
                 if re.fullmatch(r'[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]',p.name)]
        require(len(devices)==1,kind+' PCIe binding missing or ambiguous')
        folder=devices[0]/'link'
        values={}
        for state in STATES:
            try:v=read(folder/state)
            except FileNotFoundError:v=None
            require(v in ('1','0',None),'unrecognized link policy')
            values[state]=None if v is None else v=='1'
        require(any(x is not None for x in values.values()),kind+' link attributes unavailable')
        snapshot[kind]=values
    return snapshot


def valid_links(policy):
    return (isinstance(policy,dict) and policy.keys()==DRIVERS.keys() and
            all(isinstance(v,dict) and set(v)==set(STATES) and
                all(type(x) is bool or x is None for x in v.values()) and
                any(x is not None for x in v.values()) for v in policy.values()))


def dependencies():
    require(b'apple,j716c' in Path('/proc/device-tree/compatible').read_bytes().split(b'\0'),'board')
    require(os.getuid()==os.geteuid()!=0,'use the desktop account')
    require(os.uname().release in (STOCK,REL,BASELINE),'unrecognized kernel')
    ctr=Controller()
    profiles=[p for p in (SYS/'class/platform-profile').glob('platform-profile-*')
              if read(p/'name')=='apple-clpc']
    require(len(profiles)==1,'CLPC profile')
    radios=[p for p in (SYS/'class/net').iterdir() if (p/'phy80211').exists()]
    require(len(radios)==1,'one Wi-Fi radio needed')
    return ctr,profiles[0]/'profile',radios[0]


def sample(deps):
    ctr,profile,net=deps
    panel=SYS/'class/backlight/apple-panel-bl'
    bat=SYS/'class/power_supply/macsmc-battery'
    policy=re.findall(r'\[([a-z]+)\]',read(SYS/'module/pcie_aspm/parameters/policy'))
    require(len(policy)==1,'ASPM policy')
    ticks=[int(x) for x in read(Path('/proc/stat')).splitlines()[0].split()[1:9]]
    die,pstr=ctr.read()
    ts=time.monotonic()
    # All aggregate telemetry. Never read PCI config, debugfs, wireless
    # names, kernel command lines, user activity, battery or board serials.
    return dict(t=ts,since_boot=counter(time.CLOCK_BOOTTIME),ac=int(read(bat.parent/'macsmc-ac/online')),
        status=read(bat/'status'),percent=int(read(bat/'capacity')),battery_C=int(read(bat/'temp'))/10,
        charge_uAh=int(read(bat/'charge_counter')),voltage_uV=int(read(bat/'voltage_now')),
        power_uW=int(read(bat/'power_now')),die_C=die,system_W=pstr,
        panel=int(read(panel/'actual_brightness')),max_panel=int(read(panel/'max_brightness')),
        blank=int(read(panel/'bl_power')),keyboard=int(read(SYS/'class/leds/kbd_backlight/brightness')),
        radio=read(net/'operstate'),traffic=sum(int(read(net/'statistics'/f)) for f in ('tx_bytes','rx_bytes')),
        usb=sum(bool(re.fullmatch(r'\d+-\d+(\.\d+)*',p.name)) for p in (SYS/'bus/usb/devices').iterdir()),
        sd=any((SYS/'block').glob('mmcblk*')),profile=read(profile),policy=policy[0],links=links(),
        cpu_total=sum(ticks),cpu_busy=sum(ticks[:3]+ticks[5:]))


def conditions(s):
    return (s['ac']==0 and s['status']=='Discharging' and 20<=s['percent']<=100 and
            0<s['battery_C']<40 and 0<s['die_C']<67 and 0<s['system_W']<85 and
            7_000_000<s['voltage_uV']<16_000_000 and abs(s['power_uW'])<100_000_000 and
            -(2**31)<s['charge_uAh']<2**31-1 and 0<=s['panel']<=s['max_panel']==600 and
            s['blank']==0 and s['profile']=='balanced' and s['radio']=='up' and
            type(s['keyboard']) is int and 0<=s['keyboard']<=65535 and
            s['policy'] in ('performance','powersave','powersupersave','default') and
            s['since_boot']>=300 and s['usb']==0 and s['sd'] is False and valid_links(s['links']))


def run(deps):
    result=dict(schema=SCHEMA,kernel=os.uname().release,cores=os.cpu_count(),samples=[])
    require(result['cores']==18,'CPU count')
    start=time.monotonic()
    for i in range(DURATION//STEP+1):
        due=start+i*STEP
        if due>time.monotonic():time.sleep(max(0,due-time.monotonic()))
        s=sample(deps)
        require(conditions(s),'need a settled, unplugged, undocked J716c with Wi-Fi up and no SD card')
        result['samples'].append(s)
    return result


def analyze(data):
    require(data['schema']==SCHEMA and data['cores']==18 and
            data['kernel'] in (STOCK,REL,BASELINE),'unexpected board or format')
    rows=data['samples']
    require(len(rows)==DURATION//STEP+1,'incomplete session')
    require(all(conditions(s) for s in rows),'a sampling condition changed')
    require(all(all(s[k]==rows[0][k] for k in FIXED) for s in rows),'setting or device changed')
    require(all(s['links']==rows[0]['links'] for s in rows),'link policy changed')
    elapsed=rows[-1]['t']-rows[0]['t']
    require(abs(elapsed-DURATION)<=1,'window length')
    joules=[]
    observed=[]
    system=[]
    charge=[]
    traffic=cpu=total=0
    for a,b in zip(rows,rows[1:]):
        dt=b['t']-a['t']
        require(abs(dt-STEP)<1 and abs(b['since_boot']-a['since_boot']-dt)<.2,'delay or sleep')
        delta=a['charge_uAh']-b['charge_uAh']
        mean_v=(a['voltage_uV']+b['voltage_uV'])*.5e-6
        energy=delta*.0036*mean_v
        require(math.isfinite(energy) and abs(energy)<85*dt,'counter reset or jump')
        joules.append(energy)
        charge.append(delta)
        observed.append((a['power_uW']+b['power_uW'])*.5e-6*dt)
        system.append((a['system_W']+b['system_W'])*.5*dt)
        inc=b['traffic']-a['traffic']
        active=b['cpu_busy']-a['cpu_busy']
        span=b['cpu_total']-a['cpu_total']
        require(0<=active<=span and span>0 and inc>=0,'counter discontinuity')
        cpu+=active
        total+=span
        traffic+=inc
    # Counter origin is arbitrary. Preserve the observed direction and
    # reject a change of direction instead of summing absolute steps.
    require(abs(sum(charge))>1000 and sum(map(abs,charge))<=abs(sum(charge))*1.01,
            'no reliable sustained discharge')
    require(abs(sum(observed))>1 and sum(map(abs,observed))<=abs(sum(observed))*1.01,
            'inconsistent power readings')
    hz=DURATION//STEP//5
    parts=[]
    for i in range(0,len(joules),hz):
        dt=rows[i+hz]['t']-rows[i]['t']
        parts.append(abs(sum(joules[i:i+hz]))/dt)
    power=abs(sum(joules))/elapsed
    pstr=sum(system)/elapsed
    pack=abs(sum(observed))/elapsed
    busy=cpu/total*data['cores']
    flags=[]
    if busy>.25:flags.append('foreground activity')
    if traffic/elapsed>32768:flags.append('network traffic')
    if abs(pack-power)>max(.18,.05*power):flags.append('battery readings disagree')
    if abs(pstr-power)>max(.38,.12*power):flags.append('system and pack readings disagree')
    if max(parts)-min(parts)>.45:flags.append('within-run drift')
    return dict(kernel=data['kernel'],duration_s=elapsed,fixed={k:rows[0][k] for k in FIXED},
                links=rows[0]['links'],
                battery_W=power,gauge_W=pack,system_W=pstr,blocks_W=parts,
                counter_dropped=sum(charge)>0,draw_negative=sum(observed)<0,
                CPU_cores=busy,network_Bps=traffic/elapsed,
                start_C=rows[0]['die_C'],start_pack_C=rows[0]['battery_C'],
                voltage_V=statistics.mean(s['voltage_uV'] for s in rows)*1e-6,flags=flags)


def compare(docs):
    require(len(docs)==3,'A B A or B A B required')
    a,b,c=rows=[analyze(x) for x in docs]
    order=[r['kernel'] for r in rows]
    require(order in ([STOCK,REL,STOCK],[REL,STOCK,REL]),'alternate 58 and 100')
    require(docs[0]['samples']!=docs[2]['samples'],'duplicate run')
    require(a['links']==c['links'],'repeated kernel changed link policy')
    require(all(r[k]==a[k] for r in rows for k in ('fixed','counter_dropped','draw_negative')),
            'changed conditions')
    issues=sorted(set(issue for row in rows for issue in row['flags']))
    base,trial=(a,b) if a['kernel']==STOCK else (b,a)
    changed=[k for k in DRIVERS if trial['links'][k]['l1_aspm'] is True and
             base['links'][k]['l1_aspm'] is not True]
    if not changed:issues.append('no new L1 policy on candidate')
    for k,tol in [('start_C',3),('start_pack_C',2),('voltage_V',.55),('CPU_cores',.08)]:
        values=[row[k] for row in rows]
        if max(values)-min(values)>tol:issues.append(k+' mismatch')
    if abs(a['battery_W']-c['battery_W'])>.25:issues.append('repeated kernel drift')
    def contrasts(k):
        sign=1 if a['kernel']==STOCK else -1
        return [(r[k]-b[k])*1000*sign for r in (a,c)]
    d=contrasts('battery_W')
    g=contrasts('gauge_W')
    if max(abs(x-y) for x,y in zip(d,g))>180:issues.append('savings depend on meter')
    if any(abs(x)<100 or x*d[0]<=0 for x in d+g):issues.append('direction or size unresolved')
    return dict(arms=rows,new_L1_policy=changed,controls_minus_trial_mW=d,gauge_differences_mW=g,
                usable=not issues,issues=issues,estimated_saving_mW=statistics.mean(d) if not issues else None)


def load(path):
    require(path.is_file() and path.stat().st_size<1024**2,'invalid record')
    return json.loads(path.read_bytes())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='op',required=True)
    sub.add_parser('check')
    sub.add_parser('sample').add_argument('output',type=Path)
    sub.add_parser('analyze').add_argument('record',type=Path)
    sub.add_parser('compare').add_argument('records',type=Path,nargs=3)
    opt=p.parse_args()
    if opt.op=='check':
        s=sample(dependencies())
        result=dict(kernel=os.uname().release,source=s['status'],ready=conditions(s),
                    fixed={k:s[k] for k in FIXED},links=s['links'])
    elif opt.op=='sample':
        require(not os.path.lexists(opt.output),'choose a new output file')
        data=run(dependencies())
        os.umask(0o077)
        with opt.output.open('xb') as f:f.write((json.dumps(data,allow_nan=False)+'\n').encode())
        result=analyze(data)
    elif opt.op=='analyze':result=analyze(load(opt.record))
    else:result=compare([load(x) for x in opt.records])
    print(json.dumps(result,indent=2,allow_nan=False))
    if opt.op=='check' and not result['ready']:return 3
    return int(result.get('usable',not result.get('flags')) is False)


if __name__=='__main__':sys.exit(main())
