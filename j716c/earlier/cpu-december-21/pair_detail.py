#!/usr/bin/python3 -IB
"""Compare every adjacent pair of the bounded CPU trial. Offline only."""
from pathlib import Path
import argparse
import json
import math
import sys
import statistics as st
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from profile_detail import exposure,energy
from report import check as need


def clusters(trace,begin,end):
    # Each activity sample is the change in /proc/stat since the previous
    # sample. The clock at the end of that interval is instantaneous. This
    # gives an estimate of active frequency, not a count of retired cycles.
    busy=[0.]*3
    weighted=[0.]*3
    for x,y in zip(trace,trace[1:]):
        dt=min(end,y['t'])-max(begin,x['t'])
        if dt<=0:continue
        need(len(y['groups'])==len(y['cur'])==3,'cluster readings')
        for i,(use,mhz) in enumerate(zip(y['groups'],y['cur'])):
            need(0<=use<8. and 0<mhz<=3696,'clock or activity')
            busy[i]+=dt*use
            weighted[i]+=dt*use*mhz
    need(sum(busy)>0,'no cluster activity')
    return dict(busy_s=busy,mean_MHz=[w/b if b else None for b,w in zip(busy,weighted)],
                large_cluster_share=100*busy[-1]/sum(busy))


def window(trace,j):
    begin,end=j['start'],j['end']
    goal=3696 if j['case']=='light' else 2964
    close=begin+j['horizon']
    need(begin<end and end+6<close,'recovery')
    during=[p for p in trace if begin<=p['t']<=end]
    after=[p for p in trace if end+1.5<=p['t']<close]
    need(during and after and len(during)>=6,'samples')
    def read(key,t0=begin,t1=close):return energy.integral(trace,key,t0,t1)
    def sumtime(fn):return exposure(trace,begin,end,fn).get(True,0.)
    n=dict(light=1,medium=6,wide=18,encode=16)[j['case']]
    # Busy is a sampled, aggregate estimate. Saturated workers may migrate
    # during any read. Excess is an indicator only, never a corrected time.
    background=read('busy',end+1.5,close)/(close-end-1.5)
    return dict(case=j['case'],trial=j['enabled'],s=end-begin,window=j['horizon'],
        system_J=read('W'),adapter_J=read('input_W'),through_J=read('W',begin,end+6),
        idle_W=read('W',begin-4,begin)/4,start_C=during[0]['C'],
        peak_C=max(t['C'] for t in trace if begin<=t['t']<=close),
        clusters=clusters(trace,begin,end),
        applied_s=sumtime(lambda p:p['applied']==goal),
        demand=read('busy',begin,end)/(end-begin),tail_busy=background,
        excess_s=sumtime(lambda p:p['busy']>n+.85),max_charge_A=max(
             abs(t['charge_A']) for t in trace if begin<=t['t']<=close))


def join(left,right):
    a,b=sorted((left,right),key=lambda t:t['trial'])
    need(a['trial'] is False and b['trial'] is True and a['case']==b['case'] and
         a['window']==b['window'],'unmatched pair')
    flags=[]
    if abs(a['start_C']-b['start_C'])>3:flags.append('initial temperature')
    if abs(a['idle_W']-b['idle_W'])>1.8:flags.append('initial power')
    if max(a['tail_busy'],b['tail_busy'])>.55:flags.append('busy tail')
    if any(p['excess_s']>.25*p['s'] for p in (a,b)):flags.append('parallel work')
    return dict(order='BA' if left['trial'] else 'AB',A=a,B=b,flags=flags)


def report(windows):
    need(len(windows)>0 and len(windows)%2==0,'pair count')
    pairs=[join(a,b) for a,b in zip(windows[::2],windows[1::2],strict=True)]
    result={}
    for kind in dict.fromkeys(w['case'] for w in windows):
        rows=[q for q in pairs if q['A']['case']==kind]
        totals={k:{name:math.fsum(x[k][name] for x in rows)
                   for name in ('s','system_J','through_J','adapter_J','applied_s')} for k in 'AB'}
        pct={k:100*(totals['B'][k]/totals['A'][k]-1)
             for k in ('s','system_J','through_J','adapter_J')}
        need(all(math.isfinite(z) for z in pct.values()),'bad comparison')
        result[kind]=dict(pairs=rows,faster=sum(x['B']['s']<x['A']['s'] for x in rows),
            mean_applied={k:totals[k]['applied_s']/len(rows) for k in 'AB'},
            median_s={k:st.median(x[k]['s'] for x in rows) for k in 'AB'},
            pct=pct,balanced_order=sum(q['order']=='AB' for q in rows)*2==len(rows),
            flags=sum(bool(q['flags']) for q in rows))
    return result


def read(name):
    import check as proof
    original=proof.data(name)
    path=HERE.parent/'logs'/name
    def lines(f):
        return list(map(json.loads,(path/(f+'.jsonl')).read_bytes().splitlines()))
    samples=lines('meter')
    jobs=lines('jobs')
    wins=[window(samples,j) for j in jobs]
    for m,w in zip(original['measurements'],wins,strict=True):
        need(m['case']==w['case'] and m['switch']==w['trial'] and
             math.isclose(m['fixed_J'],w['system_J'],rel_tol=.01),'energy agreement')
    return report(wins)


def show(x):
    for name,item in x.items():
        print(name,f"{item['faster']}/{len(item['pairs'])} quicker, {item['flags']} flagged",
              *(k+' %+.2f%%'%v for k,v in item['pct'].items()))
        for p in item['pairs']:
            print(' ',p['order'],*(f"{k} {p['A'][k]:.2f}→{p['B'][k]:.2f}"
              for k in ('s','system_J','applied_s','peak_C','demand','tail_busy')),*p['flags'])


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('trial')
    ap.add_argument('--json',action='store_true')
    args=ap.parse_args()
    detail=read(args.trial)
    if args.json:print(json.dumps(detail,indent=2,allow_nan=False))
    else:show(detail)
