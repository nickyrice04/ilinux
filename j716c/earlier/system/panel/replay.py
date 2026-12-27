"""Recompute the screen-on numbers in README.md from saved receipts. Opens files only."""
import hashlib, json, re, sys
from pathlib import Path
from statistics import fmean, median, stdev

HOME = Path('/home/omarchy')
LAB = HOME / 'Projects/eyelinux'
RAW = HOME / 'eyelinux/build/match/raw'
MAC = HOME / 'eyelinux/benchmarks/results'
OLD = HOME / 'ilinux/benchmarks/results'
INPUTS = {}


def load(path, lines=False):
    data = path.read_bytes()
    INPUTS[str(path.relative_to(HOME))] = hashlib.sha256(data).hexdigest()[:16]
    return [json.loads(x) for x in data.splitlines()] if lines else json.loads(data)


def energy(rows, a, b, key='PSTR'):
    """Trapezoid between a and b, interpolating at both ends."""
    if not (rows[0]['t'] <= a < b <= rows[-1]['t']):
        raise ValueError('window is not covered')
    total = 0.0
    for x, y in zip(rows, rows[1:]):
        lo, hi = max(a, x['t']), min(b, y['t'])
        if hi > lo:
            f = ((lo + hi) / 2 - x['t']) / (y['t'] - x['t'])
            total += (hi - lo) * (x[key] + f * (y[key] - x[key]))
    return total


def power(rows, a, b, key='PSTR'):
    return energy(rows, a, b, key) / (b - a)


def transition(rows, start, end, rest, active, tail=5.5):
    """Joules for one start plus one stop. A constant meter delay cancels out."""
    return energy(rows, start, end + tail) - rest * (end - start + tail) - (active - rest) * (end - start)


def idle(name):
    rows = load(RAW / name / 'samples.jsonl', True)
    a = rows[0]['t'] + 8
    return {k: round(power(rows, a, a + 120, k), 3) for k in ('PSTR', 'PHPC', 'PDBR')}


def jobs(name):
    rows = load(RAW / name / 'samples.jsonl', True)
    done = [e for e in load(RAW / name / 'events.jsonl', True) if e['event'] == 'done']
    return rows, done


def motion():
    rows, done = jobs('e2-cadence-idle')
    act = {j['name']: power(rows, j['start'] + 2.5, j['end']) for j in done}
    rest = fmean(v for k, v in act.items() if k.startswith('still'))
    moving = {k: v for k, v in act.items() if not k.startswith('still')}
    cost = {j['name']: round(transition(rows, j['start'], j['end'], rest, act[j['name']]), 1) for j in done}
    return dict(rest_W=round(rest, 2), moving_W=round(fmean(moving.values()), 2),
                added_W=[round(v - rest, 2) for v in moving.values()],
                start_stop_J={k: v for k, v in cost.items() if k in moving},
                same_estimate_on_still_J=[v for k, v in cost.items() if k not in moving])


def pairs(name):
    rows, done = jobs(name)
    w = [(j['name'][0], power(rows, j['start'], j['end'])) for j in done]
    diff = []
    for i in range(0, len(w), 2):
        two = dict(w[i:i + 2])
        diff.append(round(two['A'] - two['B'], 2))
    return dict(visible_W=round(median(v for k, v in w if k == 'A'), 2),
                hidden_W=round(median(v for k, v in w if k == 'B'), 2), pairs_W=diff)


def reduced():
    d = load(LAB / 'adaptive/runs/motion-p4mdh2iu/summary.json')
    w = [(c['code'], c['W']) for c in d['per_case']]
    diff = []
    for i in range(0, len(w), 2):
        two = dict(w[i:i + 2])
        diff.append(round(two['A'] - two['B'], 2))
    return dict(normal_W=round(d['means']['A']['W'], 2), reduced_W=round(d['means']['B']['W'], 2), pairs_W=diff)


def battery():
    rows = load(LAB / 'lid/readings/closed-20261216-151354.jsonl', True)
    lit = [r for r in rows if r['dpms'] == 'On' and r['brightness'] > 0]
    dark = [r for r in rows if r['dpms'] == 'Off' and r['mono_s'] > lit[-1]['mono_s'] + 60]
    return dict(lit_readings_W=[round(-r['power_now'] / 1e6, 2) for r in lit],
                dark_median_W=round(-median(r['power_now'] for r in dark) / 1e6, 2), dark_n=len(dark))


def mac():
    b = load(MAC / 'macos-2026-12-13-battery/summary.json')['phases']
    ac = load(MAC / 'macos-2026-12-12-match/idle.json')['metrics']
    first = [r for r in load(OLD / 'macos-2026-12-02-thermal/smc.jsonl', True) if r['label'] == 'idle-120s']
    other = load(OLD / 'macos-2026-12-02-smc-power/samples.jsonl', True)
    pick = lambda p: dict(W=round(p['system_W'], 2), backlight_W=round(p['PDBR_median'], 2),
                          gpu_busy=round(p['gpu_busy'], 2), brightness=round(p['brightness_median'], 3))
    return dict(battery_desktop=pick(b['quiet']), battery_scrolling=pick(b['web']),
                ac_desktop=dict(W=round(ac['system_W']['median'], 2), backlight_W=round(ac['PDBR_median']['median'], 2)),
                ac_light_desktop=dict(W=round(fmean(r['PSTR'] for r in first), 2),
                                      backlight_W_other_capture=round(median(r['PDBR'] for r in other), 2)))


def upstream():
    d = load(LAB / 'summit/sleep/wlan/upstream/prs/pull-6512.json')
    n = lambda s: float(s.replace(',', '')) / 1000
    lit = re.search(r'`bl=150/600`: `([\d,.]+) mW` → `([\d,.]+) mW`', d['body'])
    dark = re.search(r'`bl=0`: `([\d,.]+) mW` → `([\d,.]+) mW`', d['body'])
    a, b, c, e = n(lit[1]), n(lit[2]), n(dark[1]), n(dark[2])
    return dict(lit150_W=[round(a, 2), round(b, 2)], lit0_W=[round(c, 2), round(e, 2)],
                pcie_saving_W=[round(a - b, 2), round(c - e, 2)], mW_per_level=round((a - c) / 150 * 1000, 1))


def report():
    quiet, locked, busy = idle('e1-idle'), idle('l1-idle'), idle('n2-idle')
    spare = lambda d: d['PSTR'] - d['PDBR']
    steady = [c['W'] for c in load(LAB / 'adaptive/runs/idle-l78pw4sw/summary.json')['per_case']]
    up = upstream()
    level = (quiet['PDBR'] - locked['PDBR']) / 240 * 1000
    out = dict(
        linux_ac=dict(empty_workspace=quiet, locked_panel_off=locked, assistant_visible=busy),
        lit_minus_dark_without_backlight_W=round(spare(quiet) - spare(locked), 2),
        backlight_mW_per_level=dict(here=round(level, 1), upstream_same_model=up['mW_per_level']),
        estimate_dim_240_to_120_W=[round(x * 120 / 1000, 2) for x in sorted((level, up['mW_per_level']))],
        small_motion_120Hz=motion(), hide_assistant=dict(a2=pairs('a2-desktop'), m1=pairs('m1-desktop')),
        reduced_motion=reduced(), linux_battery_lid_test=battery(), mac=mac(), upstream_j716c_battery=up,
        repeatability=dict(windows=len(steady), seconds=37, mean_W=round(fmean(steady), 2), sd_W=round(stdev(steady), 3)))
    out['inputs_sha256_16'] = dict(sorted(INPUTS.items()))
    return out


if __name__ == '__main__':
    json.dump(report(), sys.stdout, indent=1, ensure_ascii=False)
    print()
