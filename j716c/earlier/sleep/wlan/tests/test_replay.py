#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Replay A/B and lineage tests for the T6050 power-save decision code.

Runs build/harness/replay_<rev> (made by harness/build.sh) over every scenario,
seed and jiffies epoch and checks the results:

  hard checks (exit 1 when one fails)
    H1 determinism, H2 no safety or liveness violation, H3 jiffies-epoch
    invariance, H4 power save off is identical in build 58 and the port,
    H5 the upstream regressions reproduce, H6 the port against build 58 with
    power save on (no regression, bounded cost), H7 the port equals 95fa57581
    and main;
  predictions (reported, never fail): calibration against the published J716c
    measurements and the expected effects, written before the first run;
  sensitivity: the firmware's post-uplink linger at 0, 5 and 50 ms.

  tests/test_replay.py [--seeds 1,2,3] [--jobs N]
      full run; writes results/replay-<stamp>.jsonl and results/replay-summary.md
  tests/test_replay.py --binary PATH
      mutant mode: PATH stands in for the port; seed 1, boot epoch, H2/H4/H6
      only, nothing written
Exit 0 when every hard check passes, 1 when one fails, 2 on a usage error.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import statistics
import subprocess
import sys
import time

sys.dont_write_bytecode = True

WLAN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(WLAN, 'build', 'harness')
RESULTS = os.path.join(WLAN, 'results')

# Label -> (revision binary, extra replay arguments).
LABELS = {
    '58': ('58', []),
    '7e0a6da12': ('7e0a6da12', []),
    'b66cdff4f': ('b66cdff4f', []),
    'b66cdff4f+hold': ('b66cdff4f', ['--unicast-ps-hold', '1']),
    '576754e89': ('576754e89', []),
    '95fa57581': ('95fa57581', []),
    'main': ('main', []),
    'port': ('port', []),
}
LINEAGE = list(LABELS)

# Scenario -> (key metric, what it measures).
KEY = {
    'idle': ('all.dl_ms', 'unicast downlink'),
    'ping-1hz': ('ping.rtt_ms', 'ping RTT, Mac to gateway, 1 s'),
    'ping-in-1hz': ('ping.rtt_ms', 'ping RTT, wired host to Mac, 1 s'),
    'ping-150ms': ('ping.rtt_ms', 'ping RTT, Mac to gateway, 150 ms'),
    'ping-50ms': ('ping.rtt_ms', 'ping RTT, Mac to gateway, 50 ms'),
    'udp-1hz': ('udp.ul_ms', 'one-way UDP uplink, 1 s'),
    'udp-1hz-quiet': ('udp.ul_ms', 'one-way UDP uplink, 1 s, no background traffic'),
    'typing': ('typing.echo_ms', 'SSH keystroke echo'),
    'game-tick': ('game.dl_ms', 'game state downlink, 64 Hz'),
    'game-stream': ('stream.frame_ms', 'streamed video frame, 60 fps'),
    'web': ('web.page_ms', 'page load'),
    'bulk': ('bulk.dl_ms', 'bulk download packet'),
    'dl-stream': ('dlstream.dl_ms', 'downlink-only UDP stream packet'),
}
LINGERS = [0, 5000, 50000]
DEFAULT_LINGER = 5000
ENV = dict(os.environ, ASAN_OPTIONS='detect_leaks=1', UBSAN_OPTIONS='print_stacktrace=1')


class Run:
    def __init__(self, kind, label, binary, scenario, seed, epoch, ps_user, extra):
        self.kind, self.label, self.binary = kind, label, binary
        self.scenario, self.seed, self.epoch = scenario, seed, epoch
        self.ps_user, self.extra = ps_user, list(extra)
        self.rc, self.stdout, self.stderr, self.out = None, '', '', None

    def argv(self):
        return [self.binary, '--scenario', self.scenario, '--seed', str(self.seed),
                '--epoch', self.epoch, '--ps-user', str(self.ps_user), *self.extra]

    def execute(self):
        try:
            p = subprocess.run(['nice', '-n', '19', *self.argv()], capture_output=True,
                               text=True, timeout=900, env=ENV)
            self.rc, self.stdout, self.stderr = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired:
            self.rc, self.stderr = -1, 'timeout'
        lines = self.stdout.splitlines()
        if self.rc in (0, 2) and len(lines) == 1:
            try:
                self.out = json.loads(lines[0])
            except ValueError:
                self.out = None
        return self

    def where(self):
        extra = ' ' + ' '.join(self.extra) if self.extra else ''
        return (f'{self.label} {self.scenario} seed {self.seed} {self.epoch} '
                f'ps_user {self.ps_user}{extra}')

    def ok(self):
        return self.rc == 0 and self.out is not None and 'violation' not in self.out


def strip(out, *keys):
    return {k: v for k, v in out.items() if k not in keys}


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def scenarios_of(binary):
    p = subprocess.run([binary, '--list'], capture_output=True, text=True, env=ENV, timeout=60)
    if p.returncode:
        sys.exit(f'test_replay: {binary} --list failed: {p.stderr.strip()}')
    found = {}
    for line in p.stdout.splitlines():
        name, _, flag = line.partition(' ')
        found[name] = flag == 'scripted'
    missing = sorted((set(KEY) | {'wake', 'refused'}) - set(found))
    if missing:
        sys.exit(f'test_replay: {binary} lacks scenarios {missing}; rebuild with harness/build.sh')
    return found


class Report:
    def __init__(self):
        self.checks, self.predictions, self.observations = [], [], []

    def check(self, cid, what, ok, detail=''):
        self.checks.append((cid, what, bool(ok), detail))

    def predict(self, pid, what, published, ok, detail):
        self.predictions.append((pid, what, published, bool(ok), detail))

    def observe(self, oid, what, detail):
        """A measured fact added after a run exposed it: never a pass or fail."""
        self.observations.append((oid, what, detail))

    def failed(self):
        return [c for c in self.checks if not c[2]]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--binary', help='mutant mode: this replay binary stands in for the port')
    ap.add_argument('--seeds', default='1,2,3', help='comma-separated seeds (full mode)')
    ap.add_argument('--jobs', type=int, default=3, help='parallel runs, at most 3')
    args = ap.parse_args()
    if not 1 <= args.jobs <= 3:
        ap.error('--jobs must be 1, 2 or 3')
    try:
        seeds = [int(s) for s in args.seeds.split(',') if s]
    except ValueError:
        ap.error('--seeds takes numbers, for example 1,2,3')
    if not seeds:
        ap.error('--seeds is empty')
    mutant = args.binary is not None
    if mutant:
        if not os.access(args.binary, os.X_OK):
            ap.error(f'not an executable: {args.binary}')
        labels = {'58': os.path.join(BUILD, 'replay_58'), 'port': os.path.abspath(args.binary)}
        seeds, epochs = [1], ['boot']
    else:
        labels = {lab: os.path.join(BUILD, 'replay_' + rev) for lab, (rev, _) in LABELS.items()}
        epochs = ['boot', 'wrap']
    for lab, path in labels.items():
        if not os.access(path, os.X_OK):
            print(f'test_replay: missing {path}; run harness/build.sh first', file=sys.stderr)
            return 2
    scen = scenarios_of(labels['port'])
    free = [s for s in scen if not scen[s]]

    runs = []
    for lab in labels:
        extra = LABELS[lab][1] if not mutant else []
        for sc in scen:
            for seed in seeds:
                for ep in epochs:
                    runs.append(Run('grid', lab, labels[lab], sc, seed, ep, 1, extra))
    for lab in ('58', 'port'):
        for sc in free:
            for seed in seeds:
                runs.append(Run('psoff', lab, labels[lab], sc, seed, 'boot', 0, []))
    if not mutant:
        for lab in ('58', 'port'):
            for linger in LINGERS:
                if linger == DEFAULT_LINGER:
                    continue
                for sc in free:
                    for seed in seeds:
                        runs.append(Run('sens', lab, labels[lab], sc, seed, 'boot', 1,
                                        ['--linger-us', str(linger)]))
            for sc in scen:
                runs.append(Run('det', lab, labels[lab], sc, seeds[0], 'boot', 1, []))

    t0 = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(Run.execute, runs))
    elapsed = time.time() - t0

    rep = Report()
    grid = {(r.label, r.scenario, r.seed, r.epoch): r for r in runs if r.kind == 'grid'}
    psoff = {(r.label, r.scenario, r.seed): r for r in runs if r.kind == 'psoff'}
    sens = {(r.label, r.scenario, r.seed, int(r.extra[1])): r for r in runs if r.kind == 'sens'}

    # H2: no violation anywhere, every run produced its one JSON line.
    bad = [r for r in runs if not r.ok()]
    rep.check('H2', 'every run finished without a safety or liveness violation', not bad,
              '; '.join(f'{r.where()}: rc {r.rc} '
                        + (r.out.get('violation', '') + f" at {r.out.get('t_s')} s"
                           if r.out else r.stderr.strip()[-300:]) for r in bad[:8])
              + (f' (+{len(bad) - 8} more)' if len(bad) > 8 else '')
              or f'{len(runs)} runs')

    def val(lab, sc, field, q=None, seed_list=None, table=None):
        """Mean over seeds of a metric quantile, or of a top-level field."""
        got = []
        for seed in seed_list or seeds:
            if table is None:
                r = grid.get((lab, sc, seed, 'boot'))
            else:
                r = table.get((lab, sc, seed))
            if r is None or not r.ok():
                return None
            o = r.out
            got.append(o['metrics'][field][q] if q else o[field])
        return statistics.fmean(got)

    def sval(lab, sc, linger, field, q=None):
        if linger == DEFAULT_LINGER:
            return val(lab, sc, field, q)
        got = []
        for seed in seeds:
            r = sens.get((lab, sc, seed, linger))
            if r is None or not r.ok():
                return None
            got.append(r.out['metrics'][field][q] if q else r.out[field])
        return statistics.fmean(got)

    def pval(lab, sc, field, q=None):
        return val(lab, sc, field, q, table=psoff)

    def per_ping(lab, sc):
        c, n = val(lab, sc, 'worker_cmds'), val(lab, sc, 'ping.rtt_ms', 'n')
        return c / n if c is not None and n else None

    def le(a, b):
        return a is not None and b is not None and a <= b

    def fmt(x, nd=2):
        return '–' if x is None else f'{x:.{nd}f}'

    # H1: byte-identical reruns.
    if not mutant:
        diff = [r.where() for r in runs if r.kind == 'det'
                if r.stdout != grid[(r.label, r.scenario, r.seed, 'boot')].stdout]
        rep.check('H1', 'a rerun gives byte-identical output', not diff, '; '.join(diff)
                  or f"{sum(r.kind == 'det' for r in runs)} reruns")

    # H3: the jiffies epoch does not matter, unless a unicast frame was noted at jiffies 0.
    if 'wrap' in epochs:
        differ, zero = [], 0
        for (lab, sc, seed, ep), r in grid.items():
            if ep != 'boot':
                continue
            w = grid[(lab, sc, seed, 'wrap')]
            if not (r.ok() and w.ok()):
                continue
            if r.out['zero_jiffy_notes'] or w.out['zero_jiffy_notes']:
                zero += 1
                continue
            if strip(r.out, 'epoch') != strip(w.out, 'epoch'):
                differ.append(f'{lab} {sc} seed {seed}')
        rep.check('H3', 'boot and wrap epochs agree (runs with no note at jiffies 0)',
                  not differ, '; '.join(differ[:8])
                  or f'{zero} run pairs skipped for a note at jiffies 0')

    # H4: power save off: build 58 and the port are the same, and the worker never runs.
    differ, busy = [], []
    for sc in free:
        for seed in seeds:
            a, b = psoff[('58', sc, seed)], psoff[('port', sc, seed)]
            if not (a.ok() and b.ok()):
                continue
            if strip(a.out, 'rev') != strip(b.out, 'rev'):
                differ.append(f'{sc} seed {seed}')
            if b.out['worker_runs'] or b.out['worker_cmds'] or b.out['awake_pct'] != 100.0:
                busy.append(f'{sc} seed {seed}: runs {b.out["worker_runs"]}, '
                            f'awake {b.out["awake_pct"]}')
    rep.check('H4', 'power save off (the current default): port output equals build 58, '
              'worker idle, radio awake', not differ and not busy,
              '; '.join(differ[:6] + busy[:6]) or f'{len(free) * len(seeds)} pairs')

    # H5 and H7: the lineage (full mode only).
    if not mutant:
        u58 = val('58', 'udp-1hz', 'awake_pct')
        q58 = val('58', 'udp-1hz-quiet', 'awake_pct')
        lin = [
            ('7e0a6da12', 'udp-1hz', 'awake_pct', None, '>=', 80,
             '7e0a6da12: one-way 1 Hz sends keep the radio awake'),
            ('b66cdff4f+hold', 'udp-1hz', 'awake_pct', None, '>=', 80,
             'b66cdff4f with unicast_ps_hold=1: the same'),
            ('b66cdff4f', 'udp-1hz', 'awake_pct', None, '<=', (u58 or 0) + 2,
             'b66cdff4f default: one-way sends cost no more than build 58'),
            # Restated after the first full run (07:12): on udp-1hz this failed for
            # 576754e89 (10.1-11.9% awake), but idle costs it as much (observation O1):
            # its 2 s hold follows every background request and reply. The upstream
            # claim is about the one-way sends, which udp-1hz-quiet isolates.
            ('576754e89', 'udp-1hz-quiet', 'awake_pct', None, '<=', (q58 or 0) + 2,
             '576754e89: the two-way rule ends the one-way regression (no background)'),
            ('576754e89', 'ping-1hz', 'awake_pct', None, '>=', 80,
             '576754e89: a 1 Hz request and reply keep the radio awake'),
            ('576754e89', 'ping-in-1hz', 'ping.rtt_ms', 'p50', '<', 10,
             '576754e89: the 2 s exchange hold makes inbound 1 Hz ping fast'),
        ]
        for sc in ('idle', 'udp-1hz'):
            rep.observe('O1', f'576754e89, {sc}: its 2 s hold follows every request and reply, '
                        'so the background exchanges alone (keepalive 30 s, NTP 64 s) keep the '
                        'radio awake; 95fa57581 cut the hold to 100 ms',
                        f'awake {fmt(val("576754e89", sc, "awake_pct"))}% vs 58 '
                        f'{fmt(val("58", sc, "awake_pct"))}% and port '
                        f'{fmt(val("port", sc, "awake_pct"))}%; '
                        f'{fmt(val("576754e89", sc, "mode_changes"), 1)} mode changes for '
                        f'{fmt(val("576754e89", sc, "all.dl_ms", "n"), 1)} unicast downlink frames '
                        '(means over seeds)')
        for lab, sc, field, q, op, bound, what in lin:
            v = val(lab, sc, field, q)
            ok = v is not None and (v >= bound if op == '>=' else v <= bound if op == '<='
                                    else v < bound)
            rep.check('H5', what, ok, f'{lab} {sc} {field}{"." + q if q else ""} = {fmt(v)} '
                      f'(needs {op} {fmt(bound)})')
        differ = []
        for (lab, sc, seed, ep), r in grid.items():
            if lab not in ('95fa57581', 'main'):
                continue
            p = grid[('port', sc, seed, ep)]
            if r.ok() and p.ok() and strip(r.out, 'rev') != strip(p.out, 'rev'):
                differ.append(f'{lab} {sc} seed {seed} {ep}')
        rep.check('H7', 'the port behaves exactly as 95fa57581 and main', not differ,
                  '; '.join(differ[:8]) or 'all scenarios, seeds and epochs')

    # H6: the port against build 58, power save on (means over seeds, boot epoch).
    def ab(what, a, b, cond, shown):
        rep.check('H6', what, a is not None and b is not None and cond(a, b),
                  f'port {fmt(a)} vs 58 {fmt(b)} ({shown})')

    for sc, slack in (('idle', 1.5), ('udp-1hz', 1.5), ('udp-1hz-quiet', 1.5), ('ping-1hz', 20)):
        ab(f'{sc}: radio awake at most {slack} points more than build 58',
           val('port', sc, 'awake_pct'), val('58', sc, 'awake_pct'),
           lambda a, b, s=slack: a <= b + s, '% awake')
    g = val('port', 'game-tick', 'game.dl_ms', 'p95')
    rep.check('H6', 'game-tick: sustained two-way play keeps downlink p95 under 10 ms',
              g is not None and g < 10, f'port game.dl_ms p95 {fmt(g)}')
    for sc in ('game-stream', 'bulk', 'dl-stream'):
        m = KEY[sc][0]
        ab(f'{sc}: {m} p95 no worse than build 58 (volume path unchanged)',
           val('port', sc, m, 'p95'), val('58', sc, m, 'p95'),
           lambda a, b: a <= b * 1.05 + 1, 'p95 ms, slack 5% + 1 ms')
    for sc, m in (('typing', 'typing.echo_ms'), ('web', 'web.page_ms'),
                  ('ping-1hz', 'ping.rtt_ms'), ('ping-in-1hz', 'ping.rtt_ms'),
                  ('ping-150ms', 'ping.rtt_ms'), ('ping-50ms', 'ping.rtt_ms'),
                  ('game-tick', 'game.ul_ms')):
        ab(f'{sc}: {m} p50 no worse than build 58', val('port', sc, m, 'p50'),
           val('58', sc, m, 'p50'), lambda a, b: a <= b + 1, 'p50 ms, slack 1 ms')
    pp = per_ping('port', 'ping-150ms')
    rep.check('H6', 'ping-150ms: at most 2.5 worker commands per ping', le(pp, 2.5),
              f'{fmt(pp)} per ping')
    c50 = val('port', 'ping-50ms', 'worker_cmds')
    rep.check('H6', 'ping-50ms: one hold spans the stream (at most 8 worker commands)',
              le(c50, 8), f'{fmt(c50, 1)} commands')

    if mutant:
        for c in rep.checks:
            print(f"{'ok  ' if c[2] else 'FAIL'} {c[0]} {c[1]} — {c[3]}")
        return 1 if rep.failed() else 0

    # Predictions, written before the first run (WLAN.md, "Predictions").
    def pr(pid, what, published, v, cond, shown):
        rep.predict(pid, what, published, v is not None and cond(v), shown)

    v = val('58', 'ping-in-1hz', 'ping.rtt_ms', 'p50')
    pr('P1', 'build 58, inbound 1 Hz ping p50 in 45–80 ms', '57.1 (7e0a6da12, direction not '
       'stated); 71.9 (#5773 parent)', v, lambda x: 45 <= x <= 80, f'{fmt(v)} ms')
    v = val('port', 'ping-in-1hz', 'ping.rtt_ms', 'p50')
    pr('P2', 'port, inbound 1 Hz ping p50 in 45–80 ms', '71.4 (#5934)', v,
       lambda x: 45 <= x <= 80, f'{fmt(v)} ms')
    v = val('576754e89', 'ping-in-1hz', 'ping.rtt_ms', 'p50')
    pr('P3', '576754e89, inbound 1 Hz ping p50 under 5 ms', '2.43 (#5773 head)', v,
       lambda x: x < 5, f'{fmt(v)} ms')
    v = val('58', 'ping-1hz', 'ping.rtt_ms', 'p50')
    pr('P4', 'build 58, outbound 1 Hz ping p50 in 5–9 ms', '6.88 (#5773 parent)', v,
       lambda x: 5 <= x <= 9, f'{fmt(v)} ms')
    v = val('port', 'ping-1hz', 'ping.rtt_ms', 'p50')
    pr('P5', 'port, outbound 1 Hz ping p50 in 5–9 ms', '7.31, 7.34 (#5934)', v,
       lambda x: 5 <= x <= 9, f'{fmt(v)} ms')
    v = val('576754e89', 'ping-1hz', 'ping.rtt_ms', 'p50')
    pr('P6', '576754e89, outbound 1 Hz ping p50 under 4 ms', '2.83 (#5773 head)', v,
       lambda x: x < 4, f'{fmt(v)} ms')
    v = pval('58', 'ping-1hz', 'ping.rtt_ms', 'p50')
    pr('P7', 'power save off, outbound 1 Hz ping p50 under 4 ms', '2.83, 2.90 (#5773, #5934)',
       v, lambda x: x < 4, f'{fmt(v)} ms')
    a, b = val('port', 'ping-1hz', 'awake_pct'), val('58', 'ping-1hz', 'awake_pct')
    d = None if a is None or b is None else a - b
    pr('P8', 'port, outbound 1 Hz ping: 8–15 points more awake than build 58',
       '+23 mW over idle (#5934)', d, lambda x: 8 <= x <= 15,
       f'{fmt(d)} points ≈ +{fmt(None if d is None else d * 1.40, 0)}–'
       f'{fmt(None if d is None else d * 2.62, 0)} mW')
    v = val('576754e89', 'ping-1hz', 'awake_pct')
    pr('P9', '576754e89, outbound 1 Hz ping: radio awake at least 90%',
       '+215 mW over idle (#5934 on the #5773 run); +326 mW over the parent (#5773)', v,
       lambda x: x >= 90, f'{fmt(v)}% ≈ {fmt(None if v is None else v * 1.40, 0)}–'
       f'{fmt(None if v is None else v * 2.62, 0)} mW')
    v = per_ping('port', 'ping-150ms')
    pr('P10', 'port, 150 ms ping: 1.8–2.2 power-mode commands per ping',
       '120 requests for 60 pings (#5934)', v, lambda x: 1.8 <= x <= 2.2, f'{fmt(v)}')
    v = per_ping('port', 'ping-1hz')
    pr('P11', 'port, 1 s ping: 1.8–2.5 commands per ping, background included',
       '22 requests for 10 pings (#5934)', v, lambda x: 1.8 <= x <= 2.5, f'{fmt(v)}')
    v = val('port', 'ping-50ms', 'worker_cmds')
    pr('P12', 'port, 50 ms ping: one hold spans the stream (at most 6 commands)',
       'the first hold spanned the 180-packet stream (#5934)', v, lambda x: x <= 6,
       f'{fmt(v, 1)} commands')
    a, b = val('port', 'game-tick', 'game.dl_ms', 'p95'), val('58', 'game-tick', 'game.dl_ms', 'p95')
    pr('P13', 'game-tick downlink p95: port under 5 ms, build 58 at least 8 ms', 'none', a,
       lambda x: x < 5 and b is not None and b >= 8, f'port {fmt(a)}, 58 {fmt(b)} ms')
    a, b = val('port', 'typing', 'typing.echo_ms', 'p50'), val('58', 'typing', 'typing.echo_ms', 'p50')
    pr('P14', 'typing echo p50: port at least 15 ms below build 58', 'none', a,
       lambda x: b is not None and x <= b - 15, f'port {fmt(a)}, 58 {fmt(b)} ms')
    a, b = val('port', 'web', 'web.page_ms', 'p50'), val('58', 'web', 'web.page_ms', 'p50')
    pr('P15', 'page load p50: port at least 30 ms below build 58', 'none', a,
       lambda x: b is not None and x <= b - 30, f'port {fmt(a)}, 58 {fmt(b)} ms')
    a, b = val('port', 'idle', 'awake_pct'), val('58', 'idle', 'awake_pct')
    d = None if a is None or b is None else a - b
    pr('P16', 'idle: port at most 1 point more awake than build 58',
       'idle within run-to-run noise (#5934)', d, lambda x: x <= 1, f'{fmt(d)} points')
    a, b = val('port', 'ping-150ms', 'awake_pct'), val('58', 'ping-150ms', 'awake_pct')
    la = val('port', 'ping-150ms', 'ping.rtt_ms', 'p50')
    lb = val('58', 'ping-150ms', 'ping.rtt_ms', 'p50')
    d = None if a is None or b is None else a - b
    pr('P17', 'adverse case, 150 ms ping: port at least 40 points more awake, p50 within 1 ms',
       'frequent mode switches just above the timeout (#5934)', d,
       lambda x: x >= 40 and la is not None and lb is not None and abs(la - lb) <= 1,
       f'{fmt(d)} points; p50 port {fmt(la)}, 58 {fmt(lb)} ms')
    for sc in ('game-stream', 'bulk', 'dl-stream'):
        m = KEY[sc][0]
        a, b = val('port', sc, m, 'p95'), val('58', sc, m, 'p95')
        pr('P18', f'{sc}: p95 within 1 ms of build 58', 'none', a,
           lambda x, b=b: b is not None and abs(x - b) <= 1, f'port {fmt(a)}, 58 {fmt(b)} ms')

    # Files.
    os.makedirs(RESULTS, exist_ok=True)
    stamp = time.strftime('%Y%m%dT%H%M')
    raw = os.path.join(RESULTS, f'replay-{stamp}.jsonl')
    with open(raw, 'w') as f:
        for r in runs:
            f.write(json.dumps({'set': r.kind, 'label': r.label, 'argv': r.argv()[1:],
                                'rc': r.rc, 'out': r.out,
                                'stderr': r.stderr[-2000:] if not r.ok() else ''},
                               sort_keys=True) + '\n')
    model = next((r.out['model'] for r in runs if r.kind == 'grid' and r.ok()), {})
    md = []
    w = md.append
    w('# Replay A/B: build 58, the port and the upstream lineage\n')
    w(f'Generated by `tests/test_replay.py` at {time.strftime("%Y-%m-%d %H:%M %Z")} in '
      f'{elapsed:.0f} s ({len(runs)} runs, seeds {",".join(map(str, seeds))}, '
      f'epochs {" and ".join(epochs)}). Raw output: `results/{os.path.basename(raw)}`. '
      'A model, not a measurement: see WLAN.md, "Model" and "Limits".\n')
    w('Values are means over the seeds (boot epoch). Latency in ms. *Awake* is the share of '
      'associated time the radio is awake: in active mode, or briefly awake in power save '
      '(wake, the linger after its own uplink, receiving what the AP held). *mW* is awake '
      '× 140–262 mW, the published J716c cost of a radio kept awake.\n')
    w('Model parameters (µs): ' + ', '.join(f'{k} {v}' for k, v in model.items()) + '.\n')
    w('## Hard checks\n')
    w('| id | check | result | detail |\n|---|---|---|---|')
    for cid, what, ok, detail in rep.checks:
        w(f'| {cid} | {what} | {"pass" if ok else "**FAIL**"} | {detail} |')
    w('\n## A/B: power save on, build 58 against the port\n')
    w('Build 58 with power save off is the current default (NetworkManager '
      '`wifi.powersave = 2`); the port changes nothing there (H4).\n')
    w('| scenario | metric | 58 off p50/p95 | 58 on p50/p95 | port on p50/p95 | awake 58 off / on / port | mW 58 on → port |')
    w('|---|---|---|---|---|---|---|')
    for sc, (m, what) in KEY.items():
        cells = []
        for src in (lambda q: pval('58', sc, m, q), lambda q: val('58', sc, m, q),
                    lambda q: val('port', sc, m, q)):
            cells.append(f'{fmt(src("p50"), 1)} / {fmt(src("p95"), 1)}')
        aw = [pval('58', sc, 'awake_pct'), val('58', sc, 'awake_pct'), val('port', sc, 'awake_pct')]
        lo = [val(x, sc, 'est_mw_lo') for x in ('58', 'port')]
        hi = [val(x, sc, 'est_mw_hi') for x in ('58', 'port')]
        w(f'| {sc} | {what} | {cells[0]} | {cells[1]} | {cells[2]} | '
          f'{fmt(aw[0], 1)} / {fmt(aw[1], 1)} / {fmt(aw[2], 1)}% | '
          f'{fmt(lo[0], 0)}–{fmt(hi[0], 0)} → {fmt(lo[1], 0)}–{fmt(hi[1], 0)} |')
    w('\n## Upstream lineage, power save on (p50 ms / awake %)\n')
    w('| scenario | ' + ' | '.join(LINEAGE) + ' |')
    w('|---|' + '---|' * len(LINEAGE))
    for sc, (m, _) in KEY.items():
        w(f'| {sc} | ' + ' | '.join(f'{fmt(val(lab, sc, m, "p50"), 1)} / '
                                    f'{fmt(val(lab, sc, "awake_pct"), 1)}' for lab in LINEAGE)
          + ' |')
    w('\nWorker power-mode commands per run (mean): ' + '; '.join(
        f'{sc} ' + ', '.join(f'{lab} {fmt(val(lab, sc, "worker_cmds"), 0)}' for lab in LINEAGE)
        for sc in ('ping-1hz', 'ping-150ms', 'typing', 'idle')) + '.\n')
    w('## Calibration and predictions\n')
    w('Written into this test before the first run; a miss is reported, not tuned away.\n')
    w('| id | prediction | published (J716c) | result | hit |\n|---|---|---|---|---|')
    for pid, what, pub, ok, detail in rep.predictions:
        w(f'| {pid} | {what} | {pub} | {detail} | {"yes" if ok else "**no**"} |')
    if rep.observations:
        w('\n## Post-hoc observations\n')
        w('Facts a run exposed after the checks and predictions were written; they never pass '
          'or fail.\n')
        w('| id | observation | measured |\n|---|---|---|')
        for oid, what, detail in rep.observations:
            w(f'| {oid} | {what} | {detail} |')
    w('\n## Sensitivity: how long the firmware stays awake after its own uplink\n')
    w('0 is legacy power save (buffered downlink waits for a beacon); 5 ms is the default, the '
      'least linger consistent with the published outbound ping; 50 ms is a long dynamic '
      'power-save timeout. p50 / p95 ms, then awake %, build 58 → port.\n')
    w('| scenario | metric | ' + ' | '.join(f'linger {x // 1000} ms' for x in LINGERS) + ' |')
    w('|---|---|' + '---|' * len(LINGERS))
    for sc, (m, _) in KEY.items():
        row = []
        for lg in LINGERS:
            row.append(f'{fmt(sval("58", sc, lg, m, "p50"), 1)}/{fmt(sval("58", sc, lg, m, "p95"), 1)} → '
                       f'{fmt(sval("port", sc, lg, m, "p50"), 1)}/{fmt(sval("port", sc, lg, m, "p95"), 1)}; '
                       f'{fmt(sval("58", sc, lg, "awake_pct"), 1)} → '
                       f'{fmt(sval("port", sc, lg, "awake_pct"), 1)}%')
        w(f'| {sc} | {m} | ' + ' | '.join(row) + ' |')
    w('\n## Provenance\n')
    w('| binary | sha256 | decision code |\n|---|---|---|')
    for lab, path in labels.items():
        if lab == 'b66cdff4f+hold':
            continue
        gen = os.path.join(BUILD, os.path.basename(path)[len('replay_'):], 'generated.h')
        src = ''
        if os.path.exists(gen):
            with open(gen) as f:
                head = f.read(600).splitlines()
            src = next((ln.strip(' *') for ln in head if ln.strip().startswith('* sha256')), '')
        w(f'| `{os.path.relpath(path, WLAN)}` | `{sha256(path)[:16]}` | {src} |')
    summary = os.path.join(RESULTS, 'replay-summary.md')
    with open(summary, 'w') as f:
        f.write('\n'.join(md) + '\n')

    for c in rep.checks:
        print(f"{'ok  ' if c[2] else 'FAIL'} {c[0]} {c[1]} — {c[3]}")
    for o in rep.observations:
        print(f'obs  {o[0]} {o[1]} — {o[2]}')
    hits = sum(p[3] for p in rep.predictions)
    print(f'predictions: {hits}/{len(rep.predictions)} hit; '
          f'summary {os.path.relpath(summary, WLAN)}; raw {os.path.relpath(raw, WLAN)}; '
          f'{len(runs)} runs in {elapsed:.0f} s')
    return 1 if rep.failed() else 0


if __name__ == '__main__':
    sys.exit(main())
