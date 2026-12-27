#!/usr/bin/python3 -IB
"""Read only DART/consumer runtime PM counters. Report evidence, not watts.

Use --genpd to add matching lines from the kernel debug summary, read by
the noninteractive system cat. The recorder itself stays unprivileged.
"""
from pathlib import Path
import argparse, datetime, json, os, platform, re, subprocess, sys, time

DEV = Path('/sys/bus/platform/devices')
DT = Path('/sys/firmware/devicetree/base')
GENPD = '/sys/kernel/debug/pm_genpd/pm_genpd_summary'

def read(file):
    try:
        return file.read_text().strip()
    except FileNotFoundError:
        return None

def node(file):
    try:
        return file.read_bytes().decode('ascii').strip('\0').split('\0')
    except FileNotFoundError:
        return []

def device(path):
    driver = path/'driver'
    data = dict(name=path.resolve().name,
                driver=driver.resolve().name if driver.is_symlink() else None,
                compatible=node(path/'of_node/compatible'))
    for name in ['runtime_status', 'control','runtime_active_time','runtime_suspended_time']:
        value=read(path/'power'/name)
        data[name]=int(value) if name.endswith('_time') and value is not None else value
    return data

def link(path):
    return {**device(path/'consumer'), 'link':{f:read(path/f) for f in [
        'auto_remove_on','runtime_pm','status','sync_state_only']}}

def suspected(d):
    # Restrict classification to a single unbound consumer with an active,
    # managed RPM link. Active DARTs backing displays or storage are expected.
    if len(d['consumers']) != 1:
        return False
    c,=d['consumers']
    return (d['driver']=='apple-dart' and d['runtime_status']=='active'
            and d['control']=='auto' and c['driver'] is None
            and c['runtime_status']=='unsupported' and c['link']['runtime_pm']=='1'
            and c['link']['sync_state_only']=='0' and c['link']['status']=='available')

def snapshot(genpd=False):
    records=[]
    for path in sorted(DEV.glob('*.iommu')):
        d=device(path)
        if d['driver']!='apple-dart':
            continue
        d['consumers']=[link(p) for p in sorted(path.glob('consumer:*'))]
        d['check_unbound_consumer']=suspected(d)
        records.append(d)
    report=dict(kernel=platform.release(),compatible=node(DT/'compatible'),
                boot_seconds=round(time.clock_gettime(time.CLOCK_BOOTTIME),3),
                sampled=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                darts=records)
    if genpd:
        # Filter immediately, retaining no unrelated output.
        summary=subprocess.check_output(['/usr/bin/sudo','-n','--','/usr/bin/cat',GENPD],
                                         text=True,timeout=4)
        report['power_domains']=[s.rstrip() for s in summary.splitlines() if
            re.search(r'\b(avd_sys|2309020000\.iommu|2309080000\.avd|fab1_soc|'
                      r'msr[01](-ase-core)?|23a1260000\.iommu|2285260000\.iommu)\b',s)]
    return report

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--genpd',action='store_true')
    a.add_argument('--out',type=Path)
    args=a.parse_args()
    if os.getuid()==0 or os.getuid()!=os.geteuid():
        sys.exit('Use as your normal desktop user')
    data=snapshot(args.genpd)
    if args.out:
        os.umask(0o077)
        with args.out.open('x') as f:
            json.dump(data,f,indent=2)
            f.write('\n')
        print('Recorded',len(data['darts']),'DARTs')
        for d in data['darts']:
            if d['check_unbound_consumer']:
                print(d['name'],d['runtime_active_time'],'ms active,',
                      d['runtime_suspended_time'],'ms suspended, unbound',
                      d['consumers'][0]['name'])
    else:
        print(json.dumps(data,indent=2))
if __name__=='__main__':main()
