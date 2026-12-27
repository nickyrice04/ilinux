#!/usr/bin/python3 -IB
"""Offline ABA qualification of probe snapshots: 58 before, 79 trial, 58 after.

  python3 -IB qualify.py A58.json B79.json [C58.json] [--static FILE] [--any-build]

Each argument is one probe.py snapshot, a JSON list of snapshots, or JSON lines
(several snapshots per arm give confidence limits on the context readings).
Prints one JSON report. Exit 0 qualified (no regression), 1 regression,
2 unusable input. Reads only the named files; no live reads, no writes.

Every 58->79 difference is classed:
  false-positive   the same difference appears between the two 58 boots, or the
                   static analysis explains it (renames, boot-loader fixups)
  regression       79 is worse than 58, and (with C) worse than 58-after too
  improvement      79 is better than both 58 boots
  unresolved-risk  seen against one baseline only, or a risk-level change
  expected         a predicted 79 change that was observed as predicted
  context          information without a direction
Each row carries a confidence: high (structural: binding, provider, DT flag),
medium (runtime-PM fractions after settling), low (inferred domains, one-sample power).
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import probe  # noqa: E402

SCHEMA = 'bridge79.power.qualify/1'
STRUCTURAL = {'device-missing', 'driver-lost', 'runtime-pm-lost', 'provider-missing', 'domain-unregistered',
              'runtime-error', 'context-missing', 'class-count-fell', 'counter-drift', 'driver-changed',
              'counter-missing'}
SETTLED_RUNTIME = {'stuck-active', 'newly-idle', 'aspm-lost', 'aspm-gained'}
USB_DARTS = ('2a2f00000.iommu', '2a2f80000.iommu', '2aaf00000.iommu', '2aaf80000.iommu',
             '382f00000.iommu', '382f80000.iommu')
SCALERS = ('2285000000.scaler', '23a1000000.scaler')
FW_OWNED = ('apcie-gp', 'fab6-soc', 'apcie-sys-gp')
# DT changes from static58v79 that the probe reports as info on 79: expected, not regressions
EXPECTED_INFO = {('domain-changed', 'auss'), ('domain-new', 'soc-vmax')}
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262,
       10: 2.228, 15: 2.131, 20: 2.086, 30: 2.042, 60: 2.000}


class Unusable(Exception):
    pass


def tcrit(df):
    if df <= 0:
        return math.inf
    keys = sorted(T95)
    for k in keys:
        if df <= k:
            return T95[k]
    return 1.96


def mean_ci(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    n = len(xs)
    if n == 0:
        return None
    m = sum(xs) / n
    if n < 2:
        return {'n': 1, 'mean': m, 'ci95': None}
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    h = tcrit(n - 1) * sd / math.sqrt(n)
    return {'n': n, 'mean': m, 'ci95': [m - h, m + h], 'sd': sd}


def diff_ci(a, b):
    """Welch interval for mean(b) - mean(a)."""
    if not a or not b or a['n'] < 2 or b['n'] < 2:
        return None
    va, vb = a['sd'] ** 2 / a['n'], b['sd'] ** 2 / b['n']
    se = math.sqrt(va + vb)
    d = b['mean'] - a['mean']
    if se == 0:
        return {'diff': d, 'ci95': [d, d]}
    df = (va + vb) ** 2 / ((va ** 2 / (a['n'] - 1) if a['n'] > 1 else 0) + (vb ** 2 / (b['n'] - 1) if b['n'] > 1 else 0))
    h = tcrit(int(df)) * se
    return {'diff': d, 'ci95': [d - h, d + h], 'df': round(df, 1)}


def load_arm(path):
    try:
        with open(path, 'rb') as fh:
            raw = fh.read(64 << 20).decode('utf-8')
    except (OSError, UnicodeDecodeError) as exc:
        raise Unusable(f'{path}: {type(exc).__name__}')
    try:
        data = json.loads(raw)
        snaps = data if isinstance(data, list) else [data]
    except ValueError:
        try:
            snaps = [json.loads(line) for line in raw.splitlines() if line.strip()]
        except ValueError:
            raise Unusable(f'{path}: not JSON')
    good = [s for s in snaps if isinstance(s, dict) and s.get('schema') == probe.SCHEMA
            and s.get('verdict') != 'unavailable' and isinstance(s.get('devices'), dict)]
    if not good:
        raise Unusable(f'{path}: no usable probe snapshot')
    return good


def representative(snaps):
    settled = [s for s in snaps if (s['kernel'].get('uptime_s') or 0) >= probe.SETTLE_S]
    return (settled or snaps)[-1]


def keyed(findings):
    return {(f['id'], f['subject']): f for f in findings}


def evaluate(snap, base):
    findings, _ = probe.evaluate(snap, base)
    return keyed(findings)


def confidence(fid):
    if fid in STRUCTURAL:
        return 'high'
    if fid in SETTLED_RUNTIME:
        return 'medium'
    return 'low'


def classify(ab, ac, cb):
    rows = []
    for key, f in sorted(ab.items()):
        fid, subject = key
        sev = f['severity']
        row = {'id': fid, 'subject': subject, 'detail': f['detail'], 'confidence': confidence(fid)}
        if ac is not None and key in ac:
            row['class'] = 'false-positive'
            row['why'] = 'same difference between the two 58 boots'
            row['confidence'] = 'high'
        elif key in EXPECTED_INFO:
            row['class'] = 'expected'
            row['why'] = 'predicted by static58v79 from the 79 device tree'
        elif sev == 'regression':
            if cb is None:
                row['class'] = 'regression'
                row['why'] = 'against 58-before only (no 58-after snapshot)'
                row['confidence'] = 'medium' if row['confidence'] == 'high' else 'low'
            elif key in cb:
                row['class'] = 'regression'
                row['why'] = 'against both 58 boots'
            else:
                row['class'] = 'unresolved-risk'
                row['why'] = 'against 58-before but not 58-after'
        elif sev == 'improvement':
            if cb is not None and key not in cb:
                row['class'] = 'unresolved-risk'
                row['why'] = 'improvement against 58-before only'
            else:
                row['class'] = 'improvement'
                row['why'] = 'against both 58 boots' if cb is not None else 'against 58-before only'
        elif sev == 'risk':
            row['class'] = 'unresolved-risk'
            row['why'] = 'risk-level change'
        else:
            row['class'] = 'context'
            row['why'] = 'information'
        rows.append(row)
    return rows


def dev(snap, name):
    return snap['devices'].get('platform:' + name)


def expectations(a, b, c):
    """Source-grounded predictions for 79 (static58v79.md lists the anchors)."""
    out = []

    def add(eid, status, detail, anchor):
        out.append({'id': eid, 'status': status, 'detail': detail, 'anchor': anchor})

    provs_a, provs_b = set(a['domains']['providers']), set(b['domains']['providers'])
    if 'pmc-soc-vmax' in provs_b and 'pmc-soc-vmax' not in provs_a:
        add('soc-vmax-provider', 'confirmed', 'PMC floor registered as pmc-soc-vmax', 'source:pmc-floor-name')
    elif 'pmc-soc-vmax' in provs_b:
        add('soc-vmax-provider', 'unexpected', 'pmc-soc-vmax already present on 58', 'source:pmc-floor-name')
    else:
        add('soc-vmax-provider', 'not-observed', 'no pmc-soc-vmax provider on 79: floor domain missing; '
            'media blocks that list it would defer', 'source:pmc-floor-name')
    ia, ib = a['domains'].get('inferred', {}), b['domains'].get('inferred', {})
    auss_a, auss_b = ia.get('auss', {}).get('state'), ib.get('auss', {}).get('state')
    if auss_a == 'always-on' and auss_b == 'releasable':
        add('auss-releasable', 'confirmed', 'AUSS no longer always-on and no holder on 79 (inferred; real '
            'power-off needs debugfs or a power reading)', 'source:auss-gated')
    elif auss_b == 'held':
        add('auss-releasable', 'not-observed', 'AUSS held on 79 by ' + ', '.join(ib['auss']['holders'][:3]),
            'source:auss-gated')
    else:
        add('auss-releasable', 'unknown', f'58 {auss_a}, 79 {auss_b}', 'source:auss-gated')
    for name in SCALERS:
        da, db = dev(a, name), dev(b, name)
        fa = probe.fraction_suspended(da) if da else None
        fb = probe.fraction_suspended(db) if db else None
        settled = (b['kernel'].get('uptime_s') or 0) >= probe.SETTLE_S
        if db is None:
            add('scaler-autosuspend:' + name, 'not-observed', 'scaler absent on 79', 'source:scaler-autosuspend')
        elif fb is not None and fb >= 0.5:
            add('scaler-autosuspend:' + name, 'confirmed',
                f'suspended {fb:.0%} of the 79 boot (58: {fa if fa is None else round(fa, 2)})',
                'source:scaler-autosuspend')
        elif not settled:
            add('scaler-autosuspend:' + name, 'unknown', 'probe ran before 240 s uptime', 'source:scaler-autosuspend')
        else:
            add('scaler-autosuspend:' + name, 'not-observed',
                f"runtime {db.get('runtime_status')}, suspended {fb} of the boot: a user may hold it, "
                'or the predicted fix is not effective', 'source:scaler-autosuspend')
    kl_b = set(b.get('dt_sleep_props', {}).get('apple,keep-live-across-sleep', []))
    kl_a = set(a.get('dt_sleep_props', {}).get('apple,keep-live-across-sleep', []))
    darts_b = [d for d in USB_DARTS if 'platform:' + d in b.get('devices', {})]
    if not darts_b:
        add('usb-dart-keep-live', 'unknown', 'no USB DART bound in the 79 snapshot', 'source:dart-keep-live')
    elif set(darts_b) <= kl_b and not kl_a & set(USB_DARTS):
        add('usb-dart-keep-live', 'confirmed',
            f'{len(darts_b)} of {len(USB_DARTS)} USB DARTs bound on 79, all carry keep-live-across-sleep; '
            'none on 58', 'source:dart-keep-live')
    else:
        add('usb-dart-keep-live', 'not-observed',
            f'79 bound {darts_b}, flagged {sorted(kl_b)}; 58 flagged {sorted(kl_a)}', 'source:dart-keep-live')
    states = {d: (ia.get(d, {}).get('state'), ib.get(d, {}).get('state')) for d in FW_OWNED}
    if all(x == ('firmware-owned', 'firmware-owned') for x in states.values()):
        add('firmware-owned-pcie', 'confirmed', 'same firmware-owned PCIe/fabric domains on both: the package '
            'difference was a boot-loader fixup (false positive)', 'dt.fixups58')
    else:
        add('firmware-owned-pcie', 'not-observed', json.dumps(states), 'dt.fixups58')
    za, zb = a['context'].get('thermal_zones', {}), b['context'].get('thermal_zones', {})
    new = sorted(set(zb) - set(za))
    if any('soc-die' in z for z in new):
        add('soc-die-thermal-zone', 'confirmed', f'new zones {new}; passive trip at 100 °C (CPU policy is '
            'the CPU worker\'s)', 'dt.pkg.thermal')
    else:
        add('soc-die-thermal-zone', 'not-observed', f'new zones {new}', 'dt.pkg.thermal')
    wa, wb = a['context'].get('apple_wdt_params') or {}, b['context'].get('apple_wdt_params') or {}
    if 'hibernation_restore_timeout' in wb and 'hibernation_restore_timeout' not in wa:
        add('wdt-hibernation-param', 'confirmed', f"hibernation_restore_timeout={wb['hibernation_restore_timeout']}",
            'source:wdt-hibernation')
    elif wb:
        add('wdt-hibernation-param', 'not-observed', 'apple_wdt parameters readable, no new parameter',
            'source:wdt-hibernation')
    else:
        add('wdt-hibernation-param', 'unknown', 'apple_wdt parameters not readable', 'source:wdt-hibernation')
    dpin = [(k, v) for k, v in b['devices'].items() if (v.get('of') or '').startswith('dpin@')]
    bound = [(k, v) for k, v in dpin if v.get('driver')]
    stuck = [k for k, v in bound if v.get('runtime_status') in ('active', 'unsupported')]
    if not dpin:   # an empty list must not read as "all dpin devices idle"
        add('dpin-nodes', 'not-observed', 'no dpin device in this snapshot (79 enables 12)', 'dt.pkg')
    else:
        add('dpin-nodes', 'risk' if stuck else 'confirmed',
            f'{len(dpin)} dpin devices on 79, {len(bound)} bound, held on: {stuck[:4]}', 'dt.pkg')
    for c_name in ('typec_ports', 'sound_cards', 'backlight', 'power_supplies'):
        if b['classes'].get(c_name) != a['classes'].get(c_name):
            add('trial-count:' + c_name, 'not-observed',
                f"{a['classes'].get(c_name)} -> {b['classes'].get(c_name)}", 'trial79 first run')
    if c is not None:
        for c_name in ('typec_ports', 'sound_cards'):
            if c['classes'].get(c_name) != a['classes'].get(c_name):
                add('trial-count-58drift:' + c_name, 'context', 'differs between the two 58 boots', 'ABA')
    return out


def context_stats(arms):
    keys = ('system_mW', 'ac_input_mW', 'die_mC', 'loadavg1', 'battery_power_mW')
    out = {}
    for k in keys:
        out[k] = {name: mean_ci([s['context'].get(k) for s in snaps]) for name, snaps in arms.items()}
        a, b, c = out[k].get('A'), out[k].get('B'), out[k].get('C')
        if a and c and a['n'] >= 2 and c['n'] >= 2:
            pooled = mean_ci([s['context'].get(k) for s in arms['A'] + arms['C']])
        else:
            pooled = a
        out[k]['B_minus_58'] = diff_ci(pooled, b)
        if out[k]['B_minus_58'] is None:
            out[k]['note'] = 'fewer than two snapshots per arm: no confidence interval; use idle_ab.py for power'
    return out


def qualify(paths, any_build=False):
    arms = {'A': load_arm(paths[0]), 'B': load_arm(paths[1])}
    if len(paths) > 2:
        arms['C'] = load_arm(paths[2])
    reps = {k: representative(v) for k, v in arms.items()}
    builds = {k: v['kernel'].get('build') for k, v in reps.items()}
    want = {'A': '58', 'B': '79', 'C': '58'}
    if not any_build and any(builds[k] != want[k] for k in builds):
        raise Unusable(f'arm builds {builds}, expected {want}')
    a, b, c = reps['A'], reps['B'], reps.get('C')
    ab = evaluate(b, a)
    ac = evaluate(c, a) if c is not None else None
    cb = evaluate(b, c) if c is not None else None
    rows = classify(ab, ac, cb)
    abs_b = keyed(probe.evaluate(b, None)[0])
    for key, f in abs_b.items():
        if f['severity'] == 'regression' and key not in ab:
            rows.append({'id': f['id'], 'subject': f['subject'], 'detail': f['detail'], 'class': 'regression',
                         'why': 'absolute rule on 79', 'confidence': confidence(f['id'])})
    exp = expectations(a, b, c)
    ctx = context_stats(arms)
    counts = {}
    for r in rows:
        counts[r['class']] = counts.get(r['class'], 0) + 1
    verdict = 'regression' if counts.get('regression') else 'qualified'
    return {
        'schema': SCHEMA, 'verdict': verdict, 'exit': 1 if verdict == 'regression' else 0,
        'arms': {k: {'build': v['kernel'].get('build'), 'uptime_s': v['kernel'].get('uptime_s'),
                     'snapshots': len(arms[k]), 'settled': (v['kernel'].get('uptime_s') or 0) >= probe.SETTLE_S}
                 for k, v in reps.items()},
        'counts': counts, 'classified': rows, 'expectations': exp, 'context': ctx,
        'limits': ['domain states are inferred from consumers; debugfs is not read',
                   'one snapshot per arm gives no power confidence interval',
                   'sleep, hotplug, audio, rendering and battery drain are not exercised'],
    }


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    paths, any_build = [], False
    try:
        while argv:
            x = argv.pop(0)
            if x == '--any-build':
                any_build = True
            elif x == '--static' and argv:
                argv.pop(0)  # accepted for symmetry; expectations are built in and cite static58v79
            elif x.startswith('--'):
                raise Unusable('unknown option ' + x)
            else:
                paths.append(x)
        if len(paths) not in (2, 3):
            raise Unusable('usage: qualify.py A58.json B79.json [C58.json]')
        rep = qualify(paths, any_build)
    except Unusable as exc:
        rep = {'schema': SCHEMA, 'verdict': 'unusable', 'exit': 2, 'reason': str(exc)}
    json.dump(rep, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write('\n')
    return rep['exit']


if __name__ == '__main__':
    sys.exit(main())
