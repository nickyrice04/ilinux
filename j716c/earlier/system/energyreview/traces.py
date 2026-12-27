"""Offline review of the saved build receipts. Exploratory, and it changes no earlier verdict.

Reads only the files pinned in inputs.json, one saved result file and one archived Mac log.
"""
import hashlib
import heapq
import itertools
import json
import math
from pathlib import Path
import random
import statistics as st
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import meter as m
from meter import need

QOS = HERE.parent/'qos'
BUDGET = 'ninja/project/budget/'
MAC = HERE.parents[4]/'eyelinux/benchmarks/results/macos-2026-12-11-eyelinux/power.jsonl'
PINS = {HERE/'inputs.json':'febf129f6f5b633f83766ea1e75e4299f2dfb5109040e551fef2788fb17a539a',
        QOS/BUDGET/'results.json':'e57858469024b48d1e3280a1082e9fbdf6bd0d05aaa2ab24e914c1ef1435f3fd',
        MAC:'10e00cfae42c17853ae59cd63e192e3a77a3253596e96ed88326dbd70434c163'}
CAP = 512<<10
SHIFTS = (0,.5,1,1.5,2)
T3 = 3.182446       # 97.5% point of Student t, 3 degrees of freedom
QUIET = .30         # proposed background limit, CPU seconds per second
STEP_W = 4.         # proposed limit on a change of resting power across a run


def read(path, digest):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size <= CAP, 'input file')
    raw = path.read_bytes()
    need(hashlib.sha256(raw).hexdigest() == digest, 'input changed: '+path.name)
    return raw


def load():
    names = json.loads(read(*list(PINS.items())[0]))
    need(len(names) == 133, 'input count')
    out = []
    for name,digest in names.items():
        d = json.loads(read(QOS/name,digest))
        run,rows = d['run'],d['rows']
        jobs = run['jobs']
        ups = m.updates(rows)
        out.append(dict(name=name, set=name.split('evidence/')[0], block=name.split('/')[-2], arm=d['letter'],
            rows=rows, ups=ups, busy=m.Busy(rows,d['hz']), links=m.linked(rows), epoch=d['epoch'],
            start=run['start']-d['origin'], end=run['observed_end']-d['origin'], build=jobs[0]['result'],
            build_end=jobs[0]['result']['end']-d['origin'],
            lab=sum(j['finished']['usage']['cpu.stat']['usage_usec'] for j in jobs)/1e6))
    return out


def spread(ds, t):
    mean,sd = st.fmean(ds),st.stdev(ds)
    half = t*sd/math.sqrt(len(ds))
    flips = [abs(sum(s*d for s,d in zip(signs,ds))) for signs in itertools.product((1,-1),repeat=len(ds))]
    return dict(blocks=ds, mean=mean, sd=sd, ci95=[mean-half,mean+half],
                sign_flip_p=sum(f >= abs(sum(ds))-1e-9 for f in flips)/len(flips))


def taken(r, count):
    """Energy, background CPU seconds and the updates themselves after release."""
    i = m.window(r['ups'],r['start'],count)
    ups = r['ups'][i:i+count]
    if ups[-1][0] > r['busy'].t[-1]:
        return None
    return sum(w for _,w in ups), r['busy'].between(ups[0][0]-1,ups[-1][0])-r['lab'], ups


def idle(r, count=7):
    """Readings wholly after the work, with the background CPU used while they were averaged."""
    ups = [u for u in r['ups'] if u[0]-1 > r['end']+.1][:count]
    need(len(ups) == count, 'idle coverage')
    return dict(r=r, w=[w for _,w in ups], j=sum(w for _,w in ups),
                cpu=r['busy'].between(ups[0][0]-1,ups[-1][0]), at=r['epoch']+ups[0][0])


def trapezoid(series, a, b):
    """The earlier protocol's integral, repeated here to show the same starting numbers."""
    total = 0.
    for (t,x),(u,y) in zip(series,series[1:]):
        lo,hi = max(t,a),min(u,b)
        if lo < hi:
            total += (hi-lo)*(x+(y-x)*((lo+hi)/2-t)/(u-t))
    return total


def timing(runs):
    """Which delay and averaging time ties each register to the machine's CPU use?"""
    found = {}
    for key in ('in_uw','uw'):
        rows = []
        traces = []
        for r in runs:
            ch = m.changes(r['rows'],key)
            traces.append((r['busy'],list(zip(m.clock(ch)[0],[v/1e6 for *_,v in ch]))))
        for width in (.2,.5,.8,.9,1.,1.1,1.5,2.):
            for shift in [i/20 for i in range(-4,31)]:
                pairs = [(b.between(t-shift-width,t-shift)/width,w) for b,ups in traces for t,w in ups
                         if b.t[0] <= t-shift-width and t-shift <= b.t[-1]]
                slope,base,rss,_ = m.fit(*zip(*pairs))
                rows.append(dict(rms_w=math.sqrt(rss/len(pairs)),delay_s=shift,width_s=width,w_per_cpu=slope,rest_w=base))
        found[key] = dict(best=min(rows,key=lambda x:x['rms_w']),
                          best_at_width={str(w):min((x['rms_w'],x['delay_s']) for x in rows if x['width_s'] == w)
                                         for w in (.2,.5,1.,1.5,2.)})
    return found


def prior(runs, slope):
    """Where does B minus A come from in the 16 project builds?"""
    saved = json.loads(read(QOS/BUDGET/'results.json',PINS[QOS/BUDGET/'results.json']))
    rest = st.median(w for r in runs for t,w in r['ups'] if t < r['start'])
    blocks = []
    worst = 0.
    for i,name in enumerate(sorted({r['block'] for r in runs})):
        arms = {r['arm']:r for r in runs if r['block'] == name}
        span = 5+max(r['build']['end']-r['build']['start'] for r in arms.values())
        row = {}
        for k,r in sorted(arms.items()):
            series = [(x['t']-r['start'],x['uw']/1e6) for x in r['rows']]
            old = [trapezoid(series,s,s+span) for s in SHIFTS]
            worst = max(worst,*(abs(a-b) for a,b in zip(old,saved['blocks'][i][k]['shift_j'])))
            joules,cpu,ups = taken(r,7)
            row[k] = dict(old=old, joules=joules, background_cpu_s=cpu, adjusted=joules-slope*cpu,
                during=sum(w-rest for t,w in ups if t-1 < r['build_end']),
                after=sum(w-rest for t,w in ups if t-1 >= r['build_end']),
                adapter_w=[w for _,w in ups])
        blocks.append(row)
    diff = lambda k,f: [f(b[k])-f(b['A']) for b in blocks]
    out = dict(rest_w=rest, largest_mismatch_with_saved_j=worst, blocks=blocks)
    for k in 'BCD':
        out[k+'_minus_A'] = dict(
            earlier_shift_means=[st.fmean(diff(k,lambda x,i=i:x['old'][i])) for i in range(5)],
            earlier=spread(diff(k,lambda x:x['old'][0]),T3),
            by_update=spread(diff(k,lambda x:x['joules']),T3),
            during_build=st.fmean(diff(k,lambda x:x['during'])),
            after_build=st.fmean(diff(k,lambda x:x['after'])),
            background_cpu_s=st.fmean(diff(k,lambda x:x['background_cpu_s'])),
            background_adjusted=spread(diff(k,lambda x:x['adjusted']),T3))
    return out


def residual(table):
    """Repeat noise of one run after removing arm and block means."""
    arms = sorted(table[0])
    grand = st.fmean(v for t in table for v in t.values())
    arm = {a:st.fmean(t[a] for t in table) for a in arms}
    rss = sum((t[a]-arm[a]-st.fmean(t.values())+grand)**2 for t in table for a in arms)
    return math.sqrt(rss/((len(table)-1)*(len(arms)-1)))


def repeats(runs, slope):
    """Noise of whole repeated blocks, and of pairs that pass a background limit."""
    groups = {}
    for r in runs:
        groups.setdefault((r['set'],r['block']),{})[r['arm']] = r
    designs = {}
    for (where,_),arms in groups.items():
        if len(arms) == 4:
            designs.setdefault((where,''.join(sorted(arms))),[]).append(arms)
    table,kept = [],[]
    for (where,letters),blocks in designs.items():
        count = 9 if where == BUDGET else 13
        got = [{a:taken(r,count) for a,r in b.items()} for b in blocks]
        got = [g for g in got if all(g.values())]
        kept.append((count,letters,got))
        table.append(dict(set=(where or 'qos/')+' '+letters, blocks=len(got), seconds=count,
            sd_j=residual([{a:v[0] for a,v in g.items()} for g in got]),
            adjusted_sd_j=residual([{a:v[0]-slope*v[1] for a,v in g.items()} for g in got]),
            background_cpu_per_s=st.fmean(v[1]/count for g in got for v in g.values())))
    gates = []
    for limit in (.25,.30,.35,.50,math.inf):
        rss = [0.,0.]
        df = 0
        for count,letters,got in kept:
            for a,b in itertools.combinations(letters,2):
                pairs = [(g[a],g[b]) for g in got if max(g[a][1],g[b][1])/count <= limit]
                if len(pairs) > 1:
                    df += len(pairs)-1
                    for i,f in enumerate((lambda v:v[0],lambda v:v[0]-slope*v[1])):
                        ds = [f(x)-f(y) for x,y in pairs]
                        rss[i] += sum((d-st.fmean(ds))**2 for d in ds)*13/count
        gates.append(dict(limit=None if limit == math.inf else limit, pair_sd_j=math.sqrt(rss[0]/df),
                          adjusted_pair_sd_j=math.sqrt(rss[1]/df), reused_pairs_df=df))
    rates = {key:[taken(r,9)[1]/9 for _,r in sorted(arms.items(),key=lambda x:x[1]['epoch'])]
             for key,arms in groups.items()}
    threes = [max(v[i:i+3]) <= QUIET for v in rates.values() for i in range(len(v)-2)]
    return dict(designs=table, pairs_at_13_s=gates,
                runs_within_limit=st.fmean(x <= QUIET for v in rates.values() for x in v),
                three_in_a_row_within_limit=st.fmean(threes), threes=len(threes))


def acceptance(runs):
    """How often would saved runs have met the proposed background and rest limits?"""
    groups,steps = {},[]
    for r in runs:
        count = 9 if r['end']-r['start'] < 4 else 12       # short runs have fewer readings
        i = m.window(r['ups'],r['start'],count)
        step = st.fmean(w for _,w in r['ups'][i+count-1:i+count+1])-st.fmean(w for _,w in r['ups'][i-3:i])
        ok = taken(r,count)[1]/count <= QUIET
        if ok:
            steps.append(step)
        ok = ok and abs(step) <= STEP_W
        groups.setdefault((r['set'],r['block']),[]).append((r['epoch'],ok))
    def rate(where):
        rows = [[ok for _,ok in sorted(v)] for k,v in groups.items() if where in (None,k[0])]
        threes = [all(v[i:i+3]) for v in rows for i in range(len(v)-2)]
        p = st.fmean(threes)
        return dict(runs=st.fmean(ok for v in rows for ok in v), three_in_a_row=p, threes=len(threes),
                    six_of_nine_attempts=sum(math.comb(9,k)*p**k*(1-p)**(9-k) for k in range(6,10)))
    return dict(all_saved=rate(None), quietest_set=rate('order/'), project_builds=rate(BUDGET),
                quiet_runs=len(steps), step_over_2_w=sum(abs(x) > 2 for x in steps), step_over_4_w=sum(abs(x) > STEP_W for x in steps))


def background(tails):
    slope,base,rss,_ = m.fit([t['cpu'] for t in tails],[t['j'] for t in tails])
    order = sorted(tails,key=lambda t:t['at'])
    persist = {}
    for step in (1,2,4,8):
        pairs = [(p['j'],q['j']) for p,q in zip(order,order[step:]) if q['at']-p['at'] < 70*step]
        persist[str(step)] = m.fit(*zip(*pairs))[3]
    js = [t['j'] for t in tails]
    gate = lambda lim: [t['j'] for t in tails if t['cpu']/7 <= lim]
    return dict(windows=len(js), seconds=7, mean_j=st.fmean(js), median_j=st.median(js), sd_j=st.stdev(js),
        range_j=[min(js),max(js)], j_per_background_cpu_s=slope, sd_after_fit_j=math.sqrt(rss/(len(js)-2)),
        within_limit=dict(cpu_per_s=QUIET,windows=len(gate(QUIET)),sd_j=st.stdev(gate(QUIET)),
                          range_j=[min(gate(QUIET)),max(gate(QUIET))]),
        correlation_with_a_later_run=persist)


def stock8(runs):
    """Replay the saved stock order through eight slots. An estimate, since no such build was run."""
    times = {}
    for r in runs:
        rows = {}
        for line in r['build']['log'].splitlines()[1:]:
            a,z,_,name,_ = line.split('\t')
            rows[name] = int(a),int(z)
        times.setdefault(r['arm'],[]).append(rows)
    head,lib,exe,main = 'build/browse_py.h','build/libninja.a','ninja','build/ninja.o'
    def replay(source, durations, slots):
        order = [n for n in sorted(times[source][0],key=lambda n:times[source][0][n]) if n not in (head,lib,exe)]
        cost = {n:st.fmean(t[n][1]-t[n][0] for t in times[durations])/1000 for n in times[durations][0]}
        free = [0.]*(slots-1)+[cost[head]]
        heapq.heapify(free)
        done = {}
        for n in order:
            at = max(heapq.heappop(free),cost[head] if n == 'build/browse.o' else 0.)
            done[n] = at+cost[n]
            heapq.heappush(free,done[n])
        archive = max(v for n,v in done.items() if n != main)+cost[lib]
        return max(archive,done[main])+cost[exe]
    measured = {k:st.fmean(r['build']['seconds'] for r in runs if r['arm'] == k) for k in 'ABCD'}
    return dict(measured_s=measured, cpu_s={k:st.fmean(r['build']['cpu'] for r in runs if r['arm'] == k) for k in 'ABCD'},
        replay_check_s={k:replay(k,k,n) for k,n in dict(A=12,B=8,C=12,D=9).items()},
        stock_order_eight_slots_s=[replay('A','B',8),replay('A','A',8)])


def power(cases, blocks=6, t=2.570582, trials=6000, seed=22):
    """Chance that a normal model passes the proposed rule in score.py. Fixed seed."""
    rng = random.Random(seed)
    out = []
    for raw,adjusted in cases:
        row = {}
        for effect in (0,3,5,7,9,11):
            hits = 0
            for _ in range(trials):
                a = [rng.gauss(-effect,adjusted) for _ in range(blocks)]
                r = [x+rng.gauss(0,math.sqrt(raw*raw-adjusted*adjusted)) for x in a]
                hits += (max(r) < 0 or min(r) > 0) and all(
                    abs(st.fmean(v)) > t*math.sqrt(sum((x-st.fmean(v))**2 for x in v)/(blocks-1)/blocks)
                    and (st.fmean(v) < 0) == (r[0] < 0) for v in (a,r))
            row[str(effect)] = hits/trials
        out.append(dict(pair_sd_j=raw, adjusted_pair_sd_j=adjusted, detected=row))
    return out


def mac():
    rows = [json.loads(s) for s in read(MAC,PINS[MAC]).splitlines()]
    rows = [r for r in rows if 'elapsed' in r]
    return dict(readings=len(rows), system_equals_previous_adapter=sum(q['PSTR'] == p['PDTR'] for p,q in zip(rows,rows[1:])),
                largest_same_time_gap_w=max(abs(r['PSTR']-r['PDTR']) for r in rows))


def report():
    runs = load()
    ours = [r for r in runs if r['set'] == BUDGET]
    need(len(ours) == 16, 'project builds')
    tails = [idle(r) for r in runs]
    # The adjustment used on the 16 builds is fitted on the other receipts only.
    slope = m.fit(*zip(*[(t['cpu'],t['j']) for t in tails if t['r']['set'] != BUDGET]))[0]
    lags = [m.lag(r['ups'],r['busy'],r['start']-3,r['end']+4) for r in runs]
    noise = repeats(runs,slope)
    quiet = next(g for g in noise['pairs_at_13_s'] if g['limit'] == QUIET)
    busy = next(g for g in noise['pairs_at_13_s'] if g['limit'] == .35)
    # Between independent seconds and noise that persists for the whole window.
    grown = [(g['pair_sd_j']*k,g['adjusted_pair_sd_j']*k) for g in (quiet,busy) for k in (math.sqrt(16/13),16/13)]
    return dict(
        registers=dict(receipts=len(runs), linked_updates=sum(r['links'][0] for r in runs),
            split_by_a_poll=sum(r['links'][1] for r in runs),
            linked_updates_in_the_16=sum(r['links'][0] for r in ours), timing=timing(ours),
            per_run_lag_s=[min(x[0] for x in lags),max(x[0] for x in lags)],
            per_run_lowest_correlation=min(x[1] for x in lags), mac=mac()),
        project_builds=prior(ours,slope), slope_from_other_receipts=slope,
        background=background(tails), repeats=noise, stock8=stock8(ours),
        hottest_c=max(max(x['die'],x['soc']) for r in runs for x in r['rows'])/1000,
        trial=dict(window_s=16, acceptance=acceptance(runs), power=power(grown),
            control_range_j=[dict(pair_sd_j=a, one_pair_95=1.96*a, mean_of_six_95=2.570582*a/math.sqrt(6))
                             for a,_ in grown]))


def rounded(x):
    if type(x) is dict:
        return {k:rounded(v) for k,v in x.items()}
    if type(x) in (list,tuple):
        return [rounded(v) for v in x]
    return round(x,3) if type(x) is float else x


if __name__ == '__main__':
    print(json.dumps(rounded(report()),indent=1,allow_nan=False))
