#!/usr/bin/env python3
"""Short GPU retest of the corrected `copies` scene and `queries_sync` on Zink and native GL
(coordinator msg_68373c6fc711: 09:16:12-09:17:25 EST only).

Guards, per step: inside the allowance (starts no earlier than START, no step starts after LAST_START, the
outer `timeout` kills at 09:17:20), outside notes/quiet.json windows, the shared lock taken non-blockingly
(busy = skip, never wait), on AC with the chip below 60 C and no foreign GPU client, render node only
(src/lab/gfx.py sandbox), the trial stopped above 70 C, and the plan stopped by any new kernel message
(every line of `journalctl -k`, not only GPU lines) or a guard stop.

usage: retest.py [START [LAST_START]]   (defaults 09:16:12 and 09:16:38)
"""
import datetime as dt
import json
import subprocess as sp
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(LAB / 'src/lab'))
import gfx  # noqa: E402

BIN = LAB / 'bin/glmatrix'
SCENES = 'copies,queries_sync'
START_C, STOP_C = 60.0, 70.0
EXPECT = {'native': 'G17C', 'zink': 'zink'}


class Sampler70(gfx.Sampler):
    def __init__(self, root_pid_fn, hz=10, limit_C=STOP_C):
        super().__init__(root_pid_fn, hz=hz, limit_C=min(limit_C, STOP_C))


def kernel_lines():
    out = sp.run(['/usr/bin/journalctl', '-b', '-k', '--no-pager', '-o', 'cat'], stdout=sp.PIPE,
                 stderr=sp.DEVNULL, text=True, timeout=20).stdout
    return out.splitlines()


def renderer_ok(kind, r):
    if kind == 'zink':
        return r.startswith('zink') and 'G17C' in r
    return 'G17C' in r and 'zink' not in r and 'llvmpipe' not in r


def at(hms):
    return dt.datetime.combine(dt.date.today(), dt.time.fromisoformat(hms))


def step(kind, last_start, log):
    now = dt.datetime.now()
    if now > last_start:
        return dict(kind=kind, status='skipped', why='past the last start time'), False
    q = gfx.quiet_now()
    if q:
        return dict(kind=kind, status='skipped', why=f'quiet window ({q:.0f} s)'), False
    s = gfx.sense()
    if not (s['ac'] == 1 and s['C'] < START_C):
        return dict(kind=kind, status='skipped', why=f'not ready: ac={s["ac"]} C={s["C"]:.1f}'), False
    lock = gfx.SharedLock()
    try:
        lock.acquire(max_wait=0)              # non-blocking: busy means skip
    except RuntimeError:
        return dict(kind=kind, status='skipped', why='shared lock busy'), False
    try:
        ready = gfx.wait_ready(START_C, 40.0, max_wait=0)
        if not ready['ready']:
            return dict(kind=kind, status='skipped', why='not ready', ready=ready), False
        k0 = kernel_lines()
        gfx.Sampler = Sampler70
        env, expect, binds = gfx.profile('sys', kind)
        uses = ('gl', 'vulkan') if kind == 'zink' else ('gl',)
        stamp = time.strftime('%Y%m%d-%H%M%S')
        out = LAB / 'runs' / f'glmatrix-retest-sys{kind}-{stamp}'
        (out / 'img').mkdir(parents=True, exist_ok=True)
        argv = ['/usr/bin/nice', '-n', '10', str(BIN), '--timeout', '8', '--dump', str(out / 'img'),
                '--require-renderer', EXPECT[kind], '--scene', SCENES]
        res = gfx.trial(out, argv, env, home=out / 'home', binds=binds, timeout=15, uses=uses, expect=expect,
                        soft=False, client_match='glmatrix')
    finally:
        lock.release()
    k1 = kernel_lines()
    new_k = k1[len(k0):] if k1[:len(k0)] == k0 else [l for l in k1 if l not in set(k0)]
    lines = [json.loads(l) for l in (out / 'stdout.txt').read_text(errors='replace').splitlines() if l.startswith('{')]
    info = next((l for l in lines if 'glmatrix' in l), {})
    res.update(ready=ready, kernel_all_new=new_k, scenes={l['scene']: l for l in lines if 'scene' in l},
               renderer=info.get('renderer', ''), renderer_ok=renderer_ok(kind, info.get('renderer', '')),
               stop_C=STOP_C)
    gfx.dump(out / 'result.json', res)
    stop = bool(new_k) or bool(res.get('kernel_new_lines')) or str(res.get('status')).startswith('guard') \
        or res.get('status') == 'timeout'
    summary = dict(kind=kind, dir=str(out.relative_to(LAB)), status=res.get('status'), C_start=res.get('C_start'),
                   C_max=res.get('C_max'), kernel_all_new=len(new_k), renderer_ok=res['renderer_ok'],
                   scenes={k: (v['status'], v.get('reason', '')[:200]) for k, v in res['scenes'].items()})
    log(json.dumps(summary))
    return summary, stop


def main(a):
    start = at(a[0] if a else '09:16:12')
    last_start = at(a[1] if len(a) > 1 else '09:16:38')
    log = lambda m: print(m, flush=True)  # noqa: E731
    while dt.datetime.now() < start:
        time.sleep(0.5)
    log(f'start {dt.datetime.now():%H:%M:%S}')
    for kind in ('zink', 'native'):
        summary, stop = step(kind, last_start, log)
        if summary.get('status') == 'skipped':
            log(json.dumps(summary))
        if stop:
            log(f'STOP after {kind}: new kernel message, guard or timeout')
            break
    log(f'end {dt.datetime.now():%H:%M:%S}; lock released')


if __name__ == '__main__':
    main(sys.argv[1:])
