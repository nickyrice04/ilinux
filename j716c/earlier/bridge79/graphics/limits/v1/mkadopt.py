#!/usr/bin/env python3
"""Builds the proposed call-site changes (limits/AUDIT.md) as patched copies under limits/scratch/adopt/ and as
limits/adopt.diff. Edits no published file; every replaced text must occur exactly once in the current file.

    python3 -IB limits/mkadopt.py        # then: patch -p1 --dry-run -d . < limits/adopt.diff
"""
import difflib, hashlib, json, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / 'scratch' / 'adopt'

P = {}

P['qual.py'] = [
    # F1, F2, F4, F6, F9, F10: the run-time limits, installed once with the lab harness
    ("""    gfx.Sampler = Guard
    _LAB['gfx'], _LAB['Guard'] = gfx, Guard
    return gfx
""", """    gfx.Sampler = Guard
    _LAB['gfx'], _LAB['Guard'] = gfx, Guard
    limits().install(sys.modules[__name__])     # limits/AUDIT.md: tmpfs sizes, child rlimits, memory and task guard
    return gfx


def limits():
    \"\"\"limits/b79limits.py: the resource limits of every helper path (limits/AUDIT.md).\"\"\"
    if 'limits' not in _LAB:
        p = str(ROOT / 'limits')
        if p not in sys.path:
            sys.path.insert(0, p)
        import b79limits
        _LAB['limits'] = b79limits
    return _LAB['limits']


def output_problems(**infos):
    \"\"\"Evidence text over the read limit is a problem of its own (limits/AUDIT.md F3).\"\"\"
    lim = limits().LIMITS
    return [f'{k} is {v["bytes"]} bytes; only the first {lim["text_head"]} and last {lim["text_tail"]} were read'
            for k, v in infos.items() if v['truncated']]
"""),
    # F5: bounded capture, no uncaught TimeoutExpired, the probe's whole session ends with it
    ("""    r = sp.run([sys.executable, '-IB', str(ROOT / 'probe.py')], stdout=sp.PIPE, stderr=sp.PIPE, text=True,
               timeout=STEPS['S0']['timeout'])
    d = load_json_text(r.stdout)
    status = {0: 'pass', 1: 'regression', 2: 'unavailable'}.get(r.returncode, 'unavailable')
    notes = []
    failed = set((d or {}).get('failed') or [])
    if r.returncode == 1 and failed == {'runtime.latest_gpu_run'}:
""", """    r = limits().bounded_run([sys.executable, '-IB', str(ROOT / 'probe.py')], timeout=STEPS['S0']['timeout'])
    d = load_json_text(r['stdout'].decode('utf-8', 'replace'))
    rc = r['rc'] if r['status'] == 'ok' else None
    status = {0: 'pass', 1: 'regression', 2: 'unavailable'}.get(rc, 'unavailable')
    notes = [] if r['status'] == 'ok' else [f'probe {r["status"]} after {r["wall_s"]} s']
    failed = set((d or {}).get('failed') or [])
    if rc == 1 and failed == {'runtime.latest_gpu_run'}:
"""),
    ("""    return finish_step(ctx, sid, {'status': status, 'probe_exit': r.returncode, 'probe': d, 'notes': notes,""",
     """    return finish_step(ctx, sid, {'status': status, 'probe_exit': rc, 'probe': d, 'notes': notes,"""),
    ("""    r = sp.run([str(TSO_PROBE)], stdout=sp.PIPE, stderr=sp.DEVNULL, text=True, timeout=5)
    probe = load_json_text(r.stdout.strip())
""", """    r = limits().bounded_run([str(TSO_PROBE)], timeout=5, cap=64 * 1024)
    probe = load_json_text(r['stdout'].decode('utf-8', 'replace').strip()) if r['status'] == 'ok' else None
"""),
    # F3: evaluators read at most head + tail of the evidence text; more is a problem, not a silent pass
    ("""    text = (out / 'stdout.txt').read_text(errors='replace')
    err = (out / 'stderr.txt').read_text(errors='replace')
    ref = None if ctx.soft else find_ref(ctx, meta['refkey'], so_sha=drv['sha'], refdir=refdir)
    ev = eval_vkqual(text, res, drv, meta['size'], ref=ref, validation=meta['validation'], stderr=err,
                     uses=tuple(meta['uses']))
""", """    text, t_info = limits().read_bounded(out / 'stdout.txt')
    err, e_info = limits().read_bounded(out / 'stderr.txt')
    ref = None if ctx.soft else find_ref(ctx, meta['refkey'], so_sha=drv['sha'], refdir=refdir)
    ev = eval_vkqual(text, res, drv, meta['size'], ref=ref, validation=meta['validation'], stderr=err,
                     uses=tuple(meta['uses']))
    ev['problems'] += output_problems(stdout=t_info, stderr=e_info)
    ev['status'] = 'regression' if ev['problems'] and ev['status'] == 'pass' else ev['status']
"""),
    ("""    ev = eval_glmatrix((out / 'stdout.txt').read_text(errors='replace'), res, kind, ref, uses=tuple(uses))
""", """    text, t_info = limits().read_bounded(out / 'stdout.txt')
    ev = eval_glmatrix(text, res, kind, ref, uses=tuple(uses))
    ev['problems'] += output_problems(stdout=t_info)
    ev['status'] = 'regression' if ev['problems'] and ev['status'] == 'pass' else ev['status']
"""),
    # F4: a kernel journal read that did not finish cannot pass S7
    ("""            'problems': [f'{len(stops) or len(watched)} new kernel stop lines'] if stops or watched else []}
    return finish_step(ctx, sid, step)
""", """            'problems': [f'{len(stops) or len(watched)} new kernel stop lines'] if stops or watched else []}
    short = [s for s in (getattr(x, 'status', 'ok') for x in (*before, *after)) if s != 'ok']
    if short and step['status'] == 'pass':
        step['status'] = 'unavailable'
        step['problems'].append(f'kernel journal read: {short[0]}; new lines may be missing')
    return finish_step(ctx, sid, step)
"""),
    # F8: free space, memory floor and tmpfs scratch before the lock is taken
    ("""    gfx = lab()
    lock = gfx.SharedLock()
    try:
        lock.acquire(max_wait=0)
""", """    pre = limits().preflight(EVID)
    if pre['problems']:
        print(json.dumps({'verdict': 'not-ready', 'exit': 6, 'error': '; '.join(pre['problems']), 'limits': pre}))
        return 6
    gfx = lab()
    lock = gfx.SharedLock()
    try:
        lock.acquire(max_wait=0)
"""),
    ("""                    'lock': '/run/user/1000/eyelinux-v10.lock (non-blocking)', 'deadline': ctx.deadline}}
""", """                    'lock': '/run/user/1000/eyelinux-v10.lock (non-blocking)', 'deadline': ctx.deadline,
                    'limits': limits().LIMITS}}
"""),
    ("""    for p in (ROOT / 'qual.py', ROOT / 'probe.py', VKQUAL, DRMPARAMS, GLMATRIX, ROOT / 'refs/ref58.json'):""",
     """    for p in (ROOT / 'qual.py', ROOT / 'probe.py', VKQUAL, DRMPARAMS, GLMATRIX, ROOT / 'refs/ref58.json',
              ROOT / 'limits/b79limits.py'):"""),
]

P['probe.py'] = [
    # F12: the 5 s budget holds however many runs accumulate; a runaway file is never read
    ("""            for v in self.evidence.glob('*/verdict.json'):
                try:
                    d = json.loads(v.read_text())
""", """            for v in newest(self.evidence.glob('*/verdict.json'), 200):
                try:
                    if v.stat().st_size > 1 << 20:      # a verdict is a few KiB
                        continue
                    d = json.loads(v.read_text())
"""),
    ("""def sha(p):
""", """def newest(paths, n):
    \"\"\"The n most recently modified paths.\"\"\"
    def mtime(p):
        try:
            return p.stat().st_mtime
        except OSError:
            return 0
    return sorted(paths, key=mtime, reverse=True)[:n]


def sha(p):
"""),
]

P['launch/eyelinux-gfx79'] = [
    # F5: the wrapper keeps at most 1 MiB of probe output and ends the probe's whole session at 5 s
    ("""import subprocess as sp
import sys
""", """import signal
import subprocess as sp
import sys
import threading
"""),
    ("""def run_probe(probe):
    try:
        r = sp.run([sys.executable, '-IB', str(probe)], stdout=sp.PIPE, stderr=sp.DEVNULL, text=True, timeout=5)
        return r.returncode, json.loads(r.stdout)
    except (OSError, sp.TimeoutExpired, ValueError) as e:
        return 2, {'error': f'probe: {type(e).__name__}'}
""", """def run_probe(probe, timeout=5, cap=1 << 20):
    \"\"\"probe.py prints a few KiB. More than `cap`, a timeout, a signal or an error goes to the policy.\"\"\"
    def end():
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
    try:
        p = sp.Popen([sys.executable, '-IB', str(probe)], stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL,
                     start_new_session=True)
    except OSError as e:
        return 2, {'error': f'probe: {type(e).__name__}'}
    timer = threading.Timer(timeout, end)
    timer.start()
    try:
        out = p.stdout.read(cap + 1)
    finally:
        timer.cancel()
        end()
        p.stdout.close()
        rc = p.wait()
    if len(out) > cap:
        return 2, {'error': 'probe: output over the cap'}
    if rc < 0:
        return 2, {'error': f'probe: timeout or signal {-rc}'}
    try:
        return rc, json.loads(out)
    except ValueError as e:
        return 2, {'error': f'probe: {type(e).__name__}'}
"""),
]

# F7: scratch on disk (RAM-backed tmpfs and no swap here; a killed run would leave it in RAM until reboot)
P['launch/test_gfx79.py'] = [
    ('"""Tests for the eyelinux-gfx79 proposal in a scratch tree under /dev/shm (fake launchers',
     '"""Tests for the eyelinux-gfx79 proposal in a scratch tree under graphics/scratch (fake launchers'),
    ("    t = Path(tempfile.mkdtemp(prefix='b79g-launch-', dir='/dev/shm'))",
     "    t = Path(tempfile.mkdtemp(prefix='b79g-launch-', dir=str(Path(__file__).resolve().parents[1] / 'scratch')))"),
]
P['tools/cpufix.py'] = [
    ("    tmp = Path(tempfile.mkdtemp(prefix='b79g-fx-', dir='/dev/shm'))",
     "    tmp = Path(tempfile.mkdtemp(prefix='b79g-fx-', dir=str(q.ROOT / 'scratch')))"),
]
P['tools/uapi_abi.py'] = [
    ("    with tempfile.TemporaryDirectory(prefix='b79g-abi-', dir='/dev/shm') as tmp:",
     "    with tempfile.TemporaryDirectory(prefix='b79g-abi-', dir=str(ROOT / 'scratch')) as tmp:"),
]

COPY = ['launch/fallback.json', 'launch/mkshims', 'pins.json']      # what the launcher tests read beside the copies


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    diff, pins = [], {}
    for rel, reps in P.items():
        src = ROOT / rel
        old = src.read_text()
        pins[rel] = hashlib.sha256(old.encode()).hexdigest()
        new = old
        for a, b in reps:
            n = new.count(a)
            if n != 1:
                sys.exit(f'{rel}: expected text found {n} times, the file changed since the proposal:\n{a[:200]}')
            new = new.replace(a, b)
        dst = OUT / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(new)
        shutil.copymode(src, dst)
        diff += difflib.unified_diff(old.splitlines(True), new.splitlines(True), f'a/{rel}', f'b/{rel}')
    for rel in COPY:
        if (ROOT / rel).exists():
            (OUT / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, OUT / rel)
    head = ('# Proposed call-site changes for limits/b79limits.py (limits/AUDIT.md). Not applied.\n'
            '# Base files (sha256):\n' + ''.join(f'#   {k} {v}\n' for k, v in pins.items()) +
            '# Apply from summit/bridge79/graphics: patch -p1 < limits/adopt.diff\n')
    (HERE / 'adopt.diff').write_text(head + ''.join(diff))
    print(json.dumps({'files': len(P), 'hunks': sum(1 for l in diff if l.startswith('@@')),
                      'lines': len(diff), 'base': pins}, indent=1))


if __name__ == '__main__':
    main()
