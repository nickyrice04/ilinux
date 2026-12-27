"""Offline scorer for the trial in PROTOCOL.md. Opens saved receipts only and starts nothing.

score.py DIRECTORY            decide, once six blocks are accepted
score.py --gates DIRECTORY    list accepted and refused attempts, with no energy figures
"""
import hashlib
import json
import math
from pathlib import Path
import stat
import statistics as st
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import meter as m
from meter import Refuse, need

PROTOCOL = 'energyreview-1'
ARMS = {'A':(False,12), 'B':(True,8), 'S':(False,8)}      # priority flag, job slots
ORDERS = ('ABS','BSA','SAB','SBA','ASB','BAS')            # every order once, each half a Latin square
TOOL = '3dacdb3e9c82591ae23989cf10b605929517fe9127c198ad6da00f99f942265c'
MANIFEST = '0275bd367531f2e9981085f1618ebcea6743829114923f1cffc8df367ccaa99f'
TARGET = '5eeb3702d306176892537284eafd43f2d7e64d4805ce32e49c09f5331d456eff'
FROZEN = ('PROTOCOL.md','meter.py','score.py')             # every plan must pin these exact files
ATTEMPTS = 9
FILE_CAP, ROW_CAP = 512<<10, 400
UPDATES = 16                    # energy window, one-second updates
BUILDS_DONE = 14.               # last build must finish by here, seconds after release
EXIT = 17.2, 17.6               # every guest leaves in this interval
COVER = -5.5, 18.5              # polls must reach past both
EDGE_W = 4.                     # sustained step between rest before and after
BACKGROUND = .30                # CPU seconds per second outside the guest
J_PER_CPU_S = 3.478             # fixed by traces.py from receipts outside the 16 builds
LAG = -.3, .4                   # saved receipts gave 0 to 0.25
MATCH = .95                     # saved receipts gave at least 0.97
RELEASES = 45., 60.             # seconds between releases inside a block
RECOVERY = 31.                  # existing limit, seconds of rest before a release
HOT = 68000
EQUAL_J = 5.                    # one joule per build
T95, T90, T975 = 2.570582, 2.015048, 3.163381      # Student t, 5 degrees of freedom


def load(path):
    info = path.lstat()
    need(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= FILE_CAP, 'receipt file')
    def bad(_):
        raise Refuse('not a number')
    return json.loads(path.read_bytes(),parse_constant=bad)


def frozen():
    return {n:hashlib.sha256((HERE/n).read_bytes()).hexdigest() for n in FROZEN}


def number(x):
    return type(x) in (int,float) and math.isfinite(x)


def guest(run, arm, builds):
    """Five whole builds in the right arm, then rest until the common exit."""
    need(len(run['jobs']) == 1, 'scope count')
    job = run['jobs'][0]
    r,used = job['result'],job['finished']['usage']
    need(r['ok'] is True and type(r['times']) is bool and type(r['slots']) is int and
         (r['times'],r['slots']) == ARMS[arm] and r['tool'] == TOOL and r['manifest'] == MANIFEST, 'arm identity')
    need(not any(used['memory.events'].values()) and not any(used['pids.events'].values()), 'scope limit')
    start = run['start']
    need(number(start) and abs(r['start']-start) < 1e-6 and len(r['builds']) == builds, 'build count')
    at = start
    for i,b in enumerate(r['builds']):
        need(all(number(b[k]) for k in ('begin','end','cpu')) and b['target'] == TARGET, 'build output')
        need(0 <= b['begin']-at <= (.05 if i == 0 else .15) and b['begin'] < b['end'] and
             0 < b['cpu'] <= ARMS[arm][1]*(b['end']-b['begin'])+.1, 'build timing')
        at = b['end']
    need(at-start <= BUILDS_DONE, 'late build')
    need(EXIT[0] <= r['exit']-start <= EXIT[1] and r['exit'] <= run['observed_end'], 'exit time')
    inside = r['cpu_exit']-r['cpu_start']
    total = sum(b['cpu'] for b in r['builds'])
    need(number(inside) and r['cpu_start'] >= 0 and total-.05 <= inside <= total+1 and
         -.1 <= used['cpu.stat']['usage_usec']/1e6-r['cpu_exit'] <= 1, 'CPU accounting')
    return dict(end=at, cpu=inside, seconds=st.fmean(b['end']-b['begin'] for b in r['builds']),
                build_cpu=total/builds, peak_mib=used['memory.peak']/2**20)


def host(rows):
    need(100 <= len(rows) <= ROW_CAP, 'poll count')
    for r in rows:
        need(all(number(r[k]) for k in ('t','soc','die')) and r['ac'] == 1 and r['capacity'] >= 98 and
             r['thermal_alert'] is False and not any(r['fans']) and not any(r['events'].values()) and
             5000 < min(r['soc'],r['die']) and max(r['soc'],r['die']) < HOT, 'host state')
        need(all(type(r[k]) is int for k in ('uw','in_uw','batt_uw')) and 1_000_000 <= r['uw'] <= 125_000_000 and
             1_000_000 <= r['in_uw'] <= 150_000_000 and 0 <= r['elapsed'] <= .2, 'power reading')
        need(len(r['ticks']) == 18 and all(type(x) is int and x >= 0 for x in r['ticks']), 'CPU ticks')
    state = {(r['profile'],r['mode'],r['brightness']) for r in rows}
    need(len(state) == 1, 'state change')
    return state.pop()


def measure(d, arm, idx, builds):
    """All gates for one run. Raises Refuse on any missing, shifted or unquiet reading."""
    need(d['valid'] is True and not d.get('stop') and d['letter'] == arm and d['idx'] == idx and d['hz'] == 100, 'stopped run')
    rows,run = d['rows'],d['run']
    g = guest(run,arm,builds)
    state = host(rows)
    start = run['start']-d['origin']
    need(rows[0]['t'] <= start+COVER[0] and rows[-1]['t'] >= start+COVER[1], 'poll coverage')
    busy = m.Busy(rows,d['hz'])
    ups = m.updates(rows)
    m.linked(rows)
    shift,match = m.lag(ups,busy,start-3,start+COVER[1])
    need(LAG[0] <= shift <= LAG[1] and match >= MATCH, 'power shifted from work')
    # A shift of the whole poll log against the guest's clock would lose build CPU here.
    end = g['end']-d['origin']
    need(busy.between(start,end) >= .95*g['build_cpu']*builds, 'polls shifted from work')
    first = m.window(ups,start,UPDATES)
    need(first >= 3 and first+UPDATES < len(ups), 'edge coverage')
    kept = ups[first:first+UPDATES]
    step = st.fmean(w for _,w in ups[first+UPDATES-1:first+UPDATES+1])-st.fmean(w for _,w in ups[first-3:first])
    need(abs(step) <= EDGE_W, 'rest level moved')
    other = busy.between(kept[0][0]-1,kept[-1][0])-g['cpu']
    need(-.5 <= other <= BACKGROUND*UPDATES, 'background work')
    joules = sum(w for _,w in kept)
    return dict(g, start=run['start'], build_end=g['end'], raw=joules, adjusted=joules-J_PER_CPU_S*other,
                background_cpu_s=other, rest_step_w=step, state=state, hottest=max(max(r['soc'],r['die']) for r in rows)/1000)


def last_poll(path, order):
    """When the attempt's last readable receipt ended, whether or not the run was usable."""
    seen = []
    for i,arm in enumerate(order):
        try:
            d = load(path/f'{i}-{arm}.json')
            seen.append(float(d['origin']+d['rows'][-1]['t']))
        except (KeyError,TypeError,ValueError,IndexError,OSError):
            pass
    return max(seen,default=None)


def attempt(path, order, builds, rested, state):
    """One block. Any refused run refuses the whole block."""
    runs,before = {},None
    for i,arm in enumerate(order):
        r = runs[arm] = measure(load(path/f'{i}-{arm}.json'),arm,i,builds)
        need(state in (None,r['state']), 'state differs from accepted blocks')
        state = r['state']
        if before is None:
            need(rested is None or r['start']-rested >= RECOVERY, 'release spacing')
        else:
            need(r['start']-before['build_end'] >= RECOVERY and
                 RELEASES[0] <= r['start']-before['start'] <= RELEASES[1], 'release spacing')
        before = r
    return runs


def interval(ds, t):
    mean = st.fmean(ds)
    half = t*st.stdev(ds)/math.sqrt(len(ds))
    return [mean-half,mean+half]


def verdict(raw, adjusted, t, equal=False):
    """Lower or higher needs both intervals clear of zero and all six raw blocks on one side."""
    need(len(raw) == len(adjusted) == len(ORDERS), 'block count')
    a,b = interval(raw,t),interval(adjusted,t)
    if max(raw) < 0 and a[1] < 0 and b[1] < 0:
        return 'lower'
    if min(raw) > 0 and a[0] > 0 and b[0] > 0:
        return 'higher'
    if equal and all(-EQUAL_J < x < EQUAL_J for ds in (raw,adjusted) for x in interval(ds,T90)):
        return 'equal within 1 J per build'
    return 'unresolved'


def trial(root):
    """Walk attempts in time order. The orders and the refusals are decided here."""
    root = Path(root)
    need(root.is_dir() and not root.is_symlink(), 'evidence directory')
    names = sorted(p.name for p in root.iterdir())
    need(0 < len(names) <= ATTEMPTS, 'attempt count')
    fixed = frozen()
    log,blocks = [],[]
    common = rested = state = None
    for name in names:
        need(len(blocks) < len(ORDERS), 'attempt after the sixth accepted block')
        path = root/name
        need(path.is_dir() and not path.is_symlink(), 'attempt directory')
        plan = load(path/'plan.json')
        order = ORDERS[len(blocks)]
        need(plan['protocol'] == PROTOCOL and plan['order'] == order and plan['builds'] in (4,5) and
             isinstance(plan['pins'],dict) and plan['pins'], 'plan')
        need(all(plan['pins'].get(n) == h for n,h in fixed.items()), 'protocol or scorer changed')
        need(common in (None,(plan['builds'],plan['pins'])), 'plan changed during the trial')
        common = plan['builds'],plan['pins']
        try:
            runs = attempt(path,order,plan['builds'],rested,state)
        except (Refuse,KeyError,TypeError,ValueError,IndexError,AttributeError,OSError,ArithmeticError) as e:
            why = str(e) if type(e) is Refuse else 'malformed or missing receipt'
            log.append(dict(attempt=name,order=order,accepted=False,why=why))
        else:
            state = runs[order[-1]]['state']
            blocks.append(runs)
            log.append(dict(attempt=name,order=order,accepted=True))
        ended = last_poll(path,order)
        rested = rested if ended is None else ended
    return log,blocks,common[0]


def decide(blocks):
    out = {}
    for name,x,y,t in (('B-A','B','A',T95),('B-S','B','S',T975),('S-A','S','A',T975)):
        raw = [b[x]['raw']-b[y]['raw'] for b in blocks]
        adjusted = [b[x]['adjusted']-b[y]['adjusted'] for b in blocks]
        out[name] = dict(raw_j=raw, raw_mean_j=st.fmean(raw), raw_interval_j=interval(raw,t),
            adjusted_mean_j=st.fmean(adjusted), adjusted_interval_j=interval(adjusted,t),
            verdict=verdict(raw,adjusted,t,equal=name == 'B-A'))
    return out


def report(root, gates=False):
    log,blocks,builds = trial(root)
    out = dict(protocol=PROTOCOL, attempts=log, accepted=len(blocks), complete=len(blocks) == len(ORDERS),
               energy='withheld until six blocks are accepted')
    if gates or not out['complete']:
        return out
    out['energy'] = decide(blocks)
    out['window_s'],out['builds'] = UPDATES,builds
    out['arms'] = {k:{f:st.fmean(b[k][f] for b in blocks) for f in
                      ('raw','adjusted','background_cpu_s','rest_step_w','seconds','build_cpu','peak_mib','hottest')} for k in ARMS}
    return out


if __name__ == '__main__':
    args = sys.argv[1:]
    gates = args[:1] == ['--gates']
    if len(args) != 1+gates:
        raise SystemExit(__doc__)
    print(json.dumps(report(args[-1],gates),indent=1,allow_nan=False))
