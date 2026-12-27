"""Recompute the preregistered B/R/S/T decision from raw measurements."""
import argparse
from pathlib import Path
import hashlib
import json
import math
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from analyze import analyze, load, need, mean

ORDERS = ('BRTS','RSBT','STRB','TBSR')
ARMS = {'B':[12,1024,100,12], 'R':[18,754,100,12],
        'S':[15,754,100,12], 'T':[16,754,100,13]}
NAMES = ["20261222-025524-BRTS-5f88d5","20261222-025823-RSBT-3ce6fd","20261222-030120-STRB-4509e3","20261222-030405-TBSR-2c6d94"]

def change(candidate, baseline):
    need(math.isfinite(baseline) and baseline > 0 and math.isfinite(candidate)
         and candidate > 0, "bad metric")
    return 100 * (candidate / baseline - 1)

def select(q, ref, paired):
    need(len(paired)==4 and all(len(v)==2 for v in paired), 'incomplete pairs')
    need(q['n']==ref['n']==4 and
         abs(q['seconds'] - mean(p[0] for p in paired))<1e-8 and
         abs(ref['seconds'] - mean(p[1] for p in paired))<1e-8,'wrong pairs')
    saving = [-change(a,b) for a,b in paired]
    gain = -change(q['seconds'],ref['seconds'])
    costs = {k:change(q[k],ref[k]) for k in ('syntax_s','p95_all','p95_open','p95_mutex')}
    checks = dict(faster_all=min(saving)>0,
                  gain=gain>=5-1e-9,
                  foreground_mean=costs['syntax_s']<=2+1e-9,
                  pooled_p95=costs['p95_all']<=2+1e-9,
                  wake=0<=q['wake_p99_us']<500,
                  missed=q['missed']==0)
    return dict(elapsed_reduction_pct=gain, paired_elapsed_reductions_pct=saving,
                mean_pair_reduction_pct=mean(saving), cost_pct=costs, checks=checks,
                meets_timing_criteria=all(checks.values()))

def controls(paths):
    need(len(paths)==4 and len({p.resolve() for p in paths})==4,'need four distinct blocks')
    pins = None
    state = set()
    prior_end = None
    files = {}
    for path, order in zip(paths, ORDERS):
        plan = load(path/'plan.json')
        need(plan['order']==order and plan['profile']=='build58' and plan['repeats']==3 and
             {k:plan['arms'][k] for k in order}==ARMS,'design')
        if pins is None:
            pins = (plan['sources'],plan['inputs'])
            need(set(pins[0])=={'experiment.py','guest_build.py','enter.py','guard.py',
                    'guest.py','runner.py'} and set(pins[1])=={'files.json','rows.jsonl','clang'},
                 'pins')
            for file,pin in pins[0].items():
                s = (HERE if file in ('experiment.py','guest_build.py') else HERE.parent/'lab') / file
                need(hashlib.sha256(s.read_bytes()).hexdigest()==pin,'changed source: '+file)
        need((plan['sources'],plan['inputs'])==pins,'different inputs')
        for i,k in enumerate(order):
            file=path/f'{i}-{k}.json'
            data=load(file)
            run=data['run']
            need(data['valid'] is True and data['arm']==ARMS[k],'arm validity')
            need(all(v['ac']==1 and v['capacity']>=98 and not v['thermal_alert']
                     for v in data['rows']),'guard')
            state.update((v['profile'],v['mode'],v['brightness']) for v in data['rows'])
            need(prior_end is None or run['start']-prior_end >= 31,'recovery')
            prior_end = run['observed_end']
            b,e,p=[j['result'] for j in run['jobs']]
            need(b['role']=='build' and e['role']=='edit' and p['role']=='pulse' and
                 [v[0] for v in b['calls']]==list(range(16))*3 and
                 abs(b['end']-b['start']-b['seconds'])<1e-8 and
                 all(v[2]>0 and v[3]>0 and v[1]>=0 and v[1]+v[2]<=b['seconds']+.001
                     for v in e['checks']+b['calls']) and
                 all(type(x) is int and x>=0 for x in p['late_us']),'execution')
            files[path.name+'/'+file.name]=hashlib.sha256(file.read_bytes()).hexdigest()
    need(len(state)==1,'profile or brightness changed')
    return {'profile_mode_brightness':list(state)[0],'raw_sha256':files}

def decision(paths):
    evidence=controls(paths)
    result=analyze(paths)
    by_block=[{q['arm']:q for q in block['arms']} for block in result['blocks']]
    a=result['aggregate']
    need(a['B']['missed']==0,'missed baseline')
    flags = sorted(set(tag for b in result['blocks'] for tag in b['flags']) |
                   set(tag for b in by_block for q in b.values() for tag in q['flags']))
    timing={}
    for k in 'RST':
        timing[k]=select(a[k],a['B'],[(b[k]['seconds'],b['B']['seconds']) for b in by_block])
        deltas = [[x-y for x,y in zip(b[k]['shift_j'],b['B']['shift_j'])] for b in by_block]
        timing[k]['shift_delta_j']=[mean(col) for col in zip(*deltas)]
        timing[k]['all_shifts_lower_in_every_block']=all(x<0 for v in deltas for x in v)
    return dict(controls=evidence,timing=timing,
                timing_pass=[k for k in timing if timing[k]['meets_timing_criteria']],
                energy_diagnostics=flags,energy_claim=None,
                # There is no automated energy or release decision.
                installed_default_changed=False)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('blocks',nargs='*',type=Path)
    args=p.parse_args()
    print(json.dumps(decision(args.blocks or [HERE/'evidence'/n for n in NAMES]),
                     indent=2,allow_nan=False))
