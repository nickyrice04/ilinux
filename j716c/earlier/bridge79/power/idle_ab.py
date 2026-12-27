#!/usr/bin/python3 -IB
"""Non-invasive idle A/B for 58 vs 79 on AC, sized to the guarded trial window.

  python3 -IB idle_ab.py plan
  python3 -IB idle_ab.py sample OUT.json [--window S] [--step S] [--calibration]
  python3 -IB idle_ab.py analyze A1.json B.json A2.json [--margin-mW M] [--block-s S] [--any-build]

sample reads /proc and /sys only, changes nothing (no brightness, radio, lock,
governor or power setting), and writes only OUT.json, which must not exist.
It waits for 240 s uptime and stops by 780 s, so a 79 arm ends well inside the
trial's 900 s watchdog auto-return. --calibration (58 only) samples at any
uptime; analyze refuses calibration files unless --any-build.

analyze exit codes: 0 79 not worse than 58 by more than the margin (improvement,
equivalent or not-worse), 1 79 worse by more than the margin, 2 inconclusive or
unusable. Power is the SMC "Total System Power" sensor (PSTR) read by label.
"""
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import probe  # noqa: E402
from qualify import diff_ci, mean_ci  # noqa: E402

SCHEMA = 'bridge79.power.idle_ab/1'
START_UPTIME = 240
STOP_UPTIME = 780          # 79 trial: watchdog auto-return at open_timeout=900 s
STEP = 5
DEFAULT_WINDOW = 480
MIN_VALID = 24             # two minutes of valid samples
MAX_DIE_MC = 70000
MAX_BUSY = 0.15
MARGIN_MW = 100
BLOCK_S = 30

PLAN = """Idle A/B protocol (non-invasive, on AC, three boots: 58, 79, 58)

Hold constant for all three arms: AC adapter connected and battery Full or
Not charging, lid open, panel brightness and keyboard light unchanged, no USB,
dock or SD card, same Wi-Fi network, no apps started, no input during sampling,
same room. Nothing here changes a setting; the operator holds them constant.

Arm A1 (58): boot, sign in, leave idle. Run
    python3 -IB summit/bridge79/power/probe.py > A1-probe.json
    python3 -IB summit/bridge79/power/idle_ab.py sample A1.json
It waits for 240 s uptime and samples every 5 s until 720 s (or 780 s at most).
Arm B (79 trial): the same two commands to B-probe.json and B.json at the
same uptimes. The sampler stops by 780 s; restart normally before 900 s, when
the trial watchdog auto-return would act. Do not open /dev/watchdog.
Arm A2 (58 again): the same two commands to A2-probe.json and A2.json.

Then offline:
    python3 -IB summit/bridge79/power/idle_ab.py analyze A1.json B.json A2.json
    python3 -IB summit/bridge79/power/qualify.py A1-probe.json B-probe.json A2-probe.json

Matched uptime windows remove the post-boot activity confound. A1 and A2
bracket the 79 arm, so drift (room, battery, background work) shows up as an
A1-A2 difference; when that exceeds the margin the result is inconclusive.
Samples with more than 15 % CPU busy, a die above 70 C, AC loss, a changed
backlight or a USB change are excluded and counted. The power estimate uses
30 s block means for its confidence interval, because 5 s samples are
autocorrelated. One ABA run screens for a difference of 100 mW or more;
repeat in the order 79, 58, 79 for a close call.
"""


def stat_ticks(r):
    raw = r.text('proc/stat')
    if not raw:
        return None, None, None
    first = raw.splitlines()[0].split()
    ticks = [int(x) for x in first[1:9]]
    intr = None
    for line in raw.splitlines():
        if line.startswith('intr '):
            intr = int(line.split()[1])
            break
    busy = sum(ticks) - ticks[3] - ticks[4]  # minus idle and iowait
    return sum(ticks), busy, intr


def read_sample(r):
    ctx = probe.context(r)
    devs, usb = probe.devices(r)
    total, busy, intr = stat_ticks(r)
    up = r.text('proc/uptime')
    bl = None
    for name in r.ls('sys/class/backlight'):
        bl = r.int(f'sys/class/backlight/{name}/actual_brightness')
    kbd = r.int('sys/class/leds/kbd_backlight/brightness')
    return {
        't': time.monotonic(), 'uptime_s': float(up.split()[0]) if up else None,
        'system_mW': ctx.get('system_mW'), 'ac_input_mW': ctx.get('ac_input_mW'),
        'heatpipe_mW': ctx.get('heatpipe_mW'), 'die_mC': ctx.get('die_mC'), 'ac_online': ctx.get('ac_online'),
        'battery_status': ctx.get('battery_status'), 'battery_power_mW': ctx.get('battery_power_mW'),
        'loadavg1': ctx.get('loadavg1'), 'cpu_total': total, 'cpu_busy': busy, 'intr_total': intr,
        'usb_attached': usb['usb_attached'], 'backlight': bl, 'kbd': kbd,
        'runtime': {k: [v.get('active_ms'), v.get('suspended_ms')] for k, v in devs.items()
                    if isinstance(v.get('active_ms'), int) and k.startswith(('platform:', 'pci:'))},
    }


def validity(prev, cur, first):
    why = []
    if cur['ac_online'] != 1:
        why.append('ac')
    if not isinstance(cur['die_mC'], int) or cur['die_mC'] > MAX_DIE_MC:
        why.append('die')
    if cur['system_mW'] is None:
        why.append('meter')
    if prev and cur['cpu_total'] and prev['cpu_total'] and cur['cpu_total'] > prev['cpu_total']:
        frac = (cur['cpu_busy'] - prev['cpu_busy']) / (cur['cpu_total'] - prev['cpu_total'])
        cur['busy_frac'] = round(frac, 4)
        if frac > MAX_BUSY:
            why.append('busy')
    if cur['backlight'] != first['backlight'] or cur['kbd'] != first['kbd']:
        why.append('backlight')
    if cur['usb_attached'] != first['usb_attached']:
        why.append('usb')
    if cur['battery_status'] not in ('Full', 'Not charging'):
        why.append('charging')
    return why


def sample(out, window, step, calibration, root='/', sleep=time.sleep, clock=None):
    if os.path.lexists(out):
        raise SystemExit(f'refusing to overwrite {out}')
    r = probe.Reader(root, deadline=1e9)
    ident = probe.identity(r)
    if not ident['board_ok']:
        raise SystemExit('not a T6050 J716c')
    if calibration and ident['build'] == '79':
        raise SystemExit('--calibration is for build 58 only')
    up = ident['uptime_s'] or 0
    if not calibration:
        if up > STOP_UPTIME - 120:
            raise SystemExit(f'uptime {up:.0f} s: too late for a matched window (start by {STOP_UPTIME - 120} s)')
        while (probe.identity(r)['uptime_s'] or 0) < START_UPTIME:
            sleep(1)
    start = time.monotonic() if clock is None else clock()
    rows, first, prev = [], None, None
    n = int(window // step) + 1
    for i in range(n):
        due = start + i * step
        now = time.monotonic() if clock is None else clock()
        if due > now:
            sleep(due - now)
        cur = read_sample(r)
        if not calibration and (cur['uptime_s'] or 0) >= STOP_UPTIME:
            break
        first = first or cur
        cur['excluded'] = validity(prev, cur, first)
        rows.append(cur)
        prev = cur
    doc = {'schema': SCHEMA, 'kernel': probe.identity(r), 'calibration': calibration, 'step_s': step,
           'start_uptime_s': rows[0]['uptime_s'] if rows else None, 'samples': rows}
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as fh:
        json.dump(doc, fh, separators=(',', ':'))
        fh.write('\n')
    valid = sum(1 for x in rows if not x['excluded'])
    print(json.dumps({'written': out, 'samples': len(rows), 'valid': valid}))
    return 0


def load(path, any_build):
    with open(path) as fh:
        d = json.load(fh)
    if d.get('schema') != SCHEMA or not isinstance(d.get('samples'), list):
        raise ValueError(f'{path}: not an idle_ab sample file')
    if d.get('calibration') and not any_build:
        raise ValueError(f'{path}: calibration run (any uptime) cannot be an arm')
    return d


def blocks(rows, step, block_s):
    per = max(1, int(round(block_s / step)))
    vals = [x['system_mW'] for x in rows if not x['excluded'] and isinstance(x.get('system_mW'), (int, float))]
    out = [sum(vals[i:i + per]) / per for i in range(0, len(vals) - per + 1, per)]
    return out, len(vals)


def residency(rows):
    """Suspended fraction of each device during the sampled window (not since boot)."""
    if len(rows) < 2:
        return {}
    a, b = rows[0]['runtime'], rows[-1]['runtime']
    out = {}
    for k, (act1, sus1) in a.items():
        if k not in b:
            continue
        act2, sus2 = b[k]
        da, ds = act2 - act1, sus2 - sus1
        if da < 0 or ds < 0:
            out[k] = {'error': 'counter fell'}
        elif da + ds > 0:
            out[k] = {'suspended': round(ds / (da + ds), 3)}
    return out


def arm_summary(d, block_s):
    rows = d['samples']
    bl, nvalid = blocks(rows, d['step_s'], block_s)
    excl = {}
    for x in rows:
        for w in x['excluded']:
            excl[w] = excl.get(w, 0) + 1
    die = mean_ci([x['die_mC'] for x in rows if not x['excluded']])
    busy = mean_ci([x.get('busy_frac') for x in rows if not x['excluded'] and 'busy_frac' in x])
    span = (rows[-1]['t'] - rows[0]['t']) if len(rows) > 1 else 0
    intr = None
    if len(rows) > 1 and rows[-1]['intr_total'] is not None and rows[0]['intr_total'] is not None and span > 0:
        intr = round((rows[-1]['intr_total'] - rows[0]['intr_total']) / span, 1)
    return {'build': d['kernel'].get('build'), 'start_uptime_s': d.get('start_uptime_s'), 'samples': len(rows),
            'valid': nvalid, 'excluded': excl, 'power_blocks': mean_ci(bl), 'die_mC': die, 'busy': busy,
            'irq_per_s': intr, 'residency': residency(rows)}


def analyze(paths, margin, block_s, any_build=False):
    docs = [load(p, any_build) for p in paths]
    arms = dict(zip(('A1', 'B', 'A2'), docs))
    want = {'A1': '58', 'B': '79', 'A2': '58'}
    rep = {'schema': SCHEMA + '/analysis', 'margin_mW': margin, 'block_s': block_s, 'flags': []}
    if not any_build:
        got = {k: v['kernel'].get('build') for k, v in arms.items()}
        if got != want:
            return dict(rep, verdict='unusable', exit=2, reason=f'arm builds {got}, expected {want}')
    summ = {k: arm_summary(v, block_s) for k, v in arms.items()}
    rep['arms'] = summ
    for k, s in summ.items():
        if s['valid'] < MIN_VALID or not s['power_blocks'] or s['power_blocks']['n'] < 3:
            return dict(rep, verdict='inconclusive', exit=2, reason=f'arm {k}: {s["valid"]} valid samples')
    ups = [s['start_uptime_s'] or 0 for s in summ.values()]
    if not any_build and max(ups) - min(ups) > 60:
        rep['flags'].append('uptime windows differ by more than 60 s')
    drift = diff_ci(summ['A1']['power_blocks'], summ['A2']['power_blocks'])
    rep['control_drift'] = drift
    if drift and abs(drift['diff']) > margin:
        rep['flags'].append(f"58 arms differ by {drift['diff']:.0f} mW: drift exceeds the margin")
    a1 = [x for x in blocks(arms['A1']['samples'], arms['A1']['step_s'], block_s)[0]]
    a2 = [x for x in blocks(arms['A2']['samples'], arms['A2']['step_s'], block_s)[0]]
    pooled = mean_ci(a1 + a2)
    effect = diff_ci(pooled, summ['B']['power_blocks'])
    rep['effect_B_minus_58'] = effect
    da = mean_ci([x['die_mC'] for k in ('A1', 'A2') for x in arms[k]['samples'] if not x['excluded']])
    db = summ['B']['die_mC']
    if da and db and abs(db['mean'] - da['mean']) > 4000:
        rep['flags'].append(f"die temperature differs by {(db['mean'] - da['mean']) / 1000:.1f} C")
    ba = [summ[k]['busy']['mean'] for k in ('A1', 'A2') if summ[k]['busy']]
    if ba and summ['B']['busy'] and abs(summ['B']['busy']['mean'] - sum(ba) / len(ba)) > 0.03:
        rep['flags'].append('CPU busy differs by more than 3 points')
    devices = []
    for k, s in summ['B']['residency'].items():
        x1, x2 = summ['A1']['residency'].get(k), summ['A2']['residency'].get(k)
        if not x1 or not x2 or 'suspended' not in s or 'suspended' not in x1 or 'suspended' not in x2:
            continue
        if x1['suspended'] >= 0.9 and x2['suspended'] >= 0.9 and s['suspended'] < 0.5:
            devices.append({'device': k, 'class': 'regression', 'detail': f"idle residency {x1['suspended']}, "
                            f"{s['suspended']}, {x2['suspended']} (58, 79, 58)"})
        elif x1['suspended'] < 0.5 and x2['suspended'] < 0.5 and s['suspended'] >= 0.9:
            devices.append({'device': k, 'class': 'improvement', 'detail': f"idle residency {x1['suspended']}, "
                            f"{s['suspended']}, {x2['suspended']} (58, 79, 58)"})
    for k in summ['A1']['residency']:
        if k in summ['A2']['residency'] and k not in summ['B']['residency']:
            devices.append({'device': k, 'class': 'missing', 'detail': 'runtime counters on both 58 arms, not on 79'})
    rep['devices'] = devices
    lo, hi = effect['ci95']
    # half-width of the 95 % interval: the smallest difference this run can resolve
    rep['resolution_mW'] = round((hi - lo) / 2)
    if rep['flags']:
        verdict, code = 'inconclusive', 2
    elif lo > margin:
        verdict, code = 'regression', 1
    elif hi < -margin:
        verdict, code = 'improvement', 0
    elif hi < margin and lo > -margin:
        verdict, code = 'equivalent', 0
    elif hi < margin:
        verdict, code = 'not-worse', 0
    else:
        verdict, code = 'inconclusive', 2
    if any(d['class'] == 'regression' for d in devices) and code == 0:
        verdict, code = 'device-regression', 1
    return dict(rep, verdict=verdict, exit=code)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ('plan', 'sample', 'analyze'):
        print(__doc__, file=sys.stderr)
        return 2
    cmd = argv.pop(0)
    if cmd == 'plan':
        print(PLAN)
        return 0
    opts = {'--window': DEFAULT_WINDOW, '--step': STEP, '--margin-mW': MARGIN_MW, '--block-s': BLOCK_S}
    flags, pos, root = set(), [], '/'
    while argv:
        x = argv.pop(0)
        if x in opts and argv:
            opts[x] = float(argv.pop(0))
        elif x in ('--calibration', '--any-build'):
            flags.add(x)
        elif x == '--root' and argv:
            root = argv.pop(0)
        else:
            pos.append(x)
    if cmd == 'sample':
        if len(pos) != 1:
            print('usage: idle_ab.py sample OUT.json', file=sys.stderr)
            return 2
        os.umask(0o077)
        return sample(pos[0], opts['--window'], opts['--step'], '--calibration' in flags, root)
    if len(pos) != 3:
        print('usage: idle_ab.py analyze A1.json B.json A2.json', file=sys.stderr)
        return 2
    try:
        rep = analyze(pos, opts['--margin-mW'], opts['--block-s'], '--any-build' in flags)
    except (OSError, ValueError, KeyError) as exc:
        rep = {'schema': SCHEMA + '/analysis', 'verdict': 'unusable', 'exit': 2, 'reason': str(exc)}
    print(json.dumps(rep, indent=1, sort_keys=True))
    return rep['exit']


if __name__ == '__main__':
    sys.exit(main())
