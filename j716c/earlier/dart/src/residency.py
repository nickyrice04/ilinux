#!/usr/bin/python3 -IB
"""Compare two same-boot DART snapshots, limiting conclusions to runtime PM counters."""
from pathlib import Path
import argparse
import datetime as dt
import json
import math
import re
import sys

BOARD='apple,j716c'
SUPPLIER='2309020000.iommu'
AVD='2309080000.avd'
STOCK='7.3.0-1-58-ARCH'
CANDIDATE='7.3.0-1-58-dart1-ARCH'

def need(ok,msg):
    if not ok:raise ValueError(msg)

def select(info):
    need(info['compatible'][:2]==[BOARD,'apple,t6050'],'wrong board')
    index={r['name']:r for r in info['darts']}
    need(len(index)==len(info['darts']) and len(index)>2,'duplicate or incomplete supplier set')
    row=index[SUPPLIER]
    need(row['driver']=='apple-dart' and row['control']=='auto' and
         {'apple,t6050-dart','apple,t8110-dart'}<=set(row['compatible']),'unexpected supplier')
    need(len(row['consumers'])==1,'not an isolated decoder')
    c=row['consumers'][0]
    need(c['name']==AVD and {'apple,t6050-avd','apple,t8142-avd'}<=set(c['compatible']),'wrong client')
    link=c['link']
    need(link['runtime_pm']=='1' and link['sync_state_only']=='0' and
         link['auto_remove_on']=='supplier unbind','consumer no longer has a runtime dependency')
    need(c['driver'] is None and c['runtime_status']=='unsupported' and
         link['status']=='available','only compare an unbound decoder')
    need(row['runtime_status'] in ('active','suspended'),'transition in progress')
    for key in ('runtime_active_time','runtime_suspended_time'):
        need(type(row[key]) is int and row[key]>=0,'invalid runtime counter')
    domain=None
    if 'power_domains' in info:
        rows=[r.split()[1] for r in info['power_domains'] if re.match(r'^avd_sys\s+\S+',r)]
        need(len(rows)==1,'missing or ambiguous avd_sys state')
        domain=rows[0]
    return index,row,domain

def compare(before,after):
    kernel=before['kernel']
    need(kernel==after['kernel'] and kernel in (STOCK,CANDIDATE),'different or unqualified kernels')
    index,a,p=select(before)
    index2,b,q=select(after)
    need(set(index)==set(index2),'supplier inventory changed')
    for name,d in index.items():
        need(all(index2[name][key]==d[key] for key in ('compatible','driver')),'supplier identity changed')
    t=after['boot_seconds']-before['boot_seconds']
    wall=(dt.datetime.fromisoformat(after['sampled'])-dt.datetime.fromisoformat(before['sampled'])).total_seconds()
    need(math.isfinite(t) and t>=5.0 and abs(wall-t)<1.,'need at least 5 seconds on the same boot')
    active=b['runtime_active_time']-a['runtime_active_time']
    idle=b['runtime_suspended_time']-a['runtime_suspended_time']
    need(min(active,idle)>=0 and abs((active+idle)-t*1000)<=max(100.,t*3),'counter reset or incomplete accounting')
    need((p is None)==(q is None),'compare with matching genpd options')
    status={a['runtime_status'],b['runtime_status']}
    observed=('stayed suspended' if status=={'suspended'} and active==0 else
              'stayed active' if status=={'active'} and idle==0 else 'transition or mixed interval')
    return dict(kernel=kernel,suppliers=len(index),elapsed_s=round(t,3),
                active_ms=active,suspended_ms=idle,active_percent=round(active/(active+idle)*100,4),
                endpoints=[p,q],observation=observed,domain_sampled_off=bool(p and
                    all(v=='off' or re.fullmatch(r'off-\d+',v) for v in (p,q))))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('before',type=Path)
    ap.add_argument('after',type=Path)
    ap.add_argument('--require-dart1',action='store_true',
                    help='require the local kernel, a suspended interval and two off domain samples')
    args=ap.parse_args()
    r=compare(json.loads(args.before.read_text()),json.loads(args.after.read_text()))
    print(json.dumps(r,indent=2,allow_nan=False))
    if args.require_dart1:
        need(r['kernel']==CANDIDATE and r['observation']=='stayed suspended' and
             r['domain_sampled_off'],'target residency has not been demonstrated')

if __name__=='__main__':
    try:main()
    except (IndexError,KeyError,TypeError,OSError,ValueError) as exc:sys.exit(str(exc))
