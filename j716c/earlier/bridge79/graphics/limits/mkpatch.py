#!/usr/bin/env python3
"""Builds limits/graphics79-limits.patch: the containment and limits changes for summit/bridge79/graphics, against
the archived published files in limits/before. Edits nothing outside limits/. Every replaced text must occur exactly once.

    python3 -IB limits/mkpatch.py            # verifies the original patch, prints its summary
"""
import difflib, hashlib, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PATCH = HERE / 'graphics79-limits.patch'
BASE = {   # sha256 of the published files the replacements were written against
    'qual.py': 'ffe2c98e394d122f6db2c0633145f18e93325d10d4995086e6b83d4d4747deae',
    'probe.py': 'e3cccc807cb503e6dc612426f62fd73765e37f9e14f6da09e82d7f5f8662303b',
    'launch/eyelinux-gfx79': 'e818ab099f0f7928ab53ee88568696b1f45c4fd1ace2f7ea619625bd190a8a7b',
    'launch/test_gfx79.py': '171723b94ac4e64f37fbec0b409117e0c0bcb76626583ee2a19e27b6f9e0852b',
    'tools/cpufix.py': '97f61969e6d32d91d5ad27ff2e59dd9fe32a19a52cbc54226ad9f9cf6213e3ce',
    'tools/uapi_abi.py': 'daf812dd89a672484fb23a88c78cc7e965f1af41613d60dbd2b535cc6032f1f4',
    'INTERFACE.md': 'a73a427e5e275ad8c09cbf6f76352c8344a287382f950ef3ed02a7f69595d11e',
}
NEW = {'tools/b79limits.py': HERE / 'b79limits.py'}

P = {}
P['qual.py'] = [
    # run-time limits and gates, installed once with the lab harness
    ("""    gfx.Sampler = Guard
    _LAB['gfx'], _LAB['Guard'] = gfx, Guard
    return gfx
""", """    gfx.Sampler = Guard
    _LAB['gfx'], _LAB['Guard'] = gfx, Guard
    import png
    limits().install(sys.modules[__name__], gfx, png)   # tmpfs sizes, write limit, scope guard, GPU/lease gates
    return gfx


def limits():
    \"\"\"tools/b79limits.py: cgroup v2 containment of `gpu` and the resource limits of the helper paths.\"\"\"
    if 'limits' not in _LAB:
        p = str(ROOT / 'tools')
        if p not in sys.path:
            sys.path.insert(0, p)
        import b79limits
        _LAB['limits'] = b79limits
    return _LAB['limits']


def output_problems(**infos):
    \"\"\"Evidence text over the read limit is a problem of its own, never a silent pass.\"\"\"
    lim = limits().LIMITS
    return [f'{k} is {v["bytes"]} bytes; only the first {lim["text_head"]} and last {lim["text_tail"]} were read'
            for k, v in infos.items() if v['truncated']]
"""),
    # bounded capture, no uncaught TimeoutExpired, the probe's whole session ends with it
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
    # evaluators read at most head + tail of the evidence text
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
    # a kernel journal read that did not finish cannot pass S7
    ("""            'problems': [f'{len(stops) or len(watched)} new kernel stop lines'] if stops or watched else []}
    return finish_step(ctx, sid, step)
""", """            'problems': [f'{len(stops) or len(watched)} new kernel stop lines'] if stops or watched else []}
    short = [s for s in (getattr(x, 'status', 'ok') for x in (*before, *after)) if s != 'ok']
    if short and step['status'] == 'pass':
        step['status'] = 'unavailable'
        step['problems'].append(f'kernel journal read: {short[0]}; new lines may be missing')
    return finish_step(ctx, sid, step)
"""),
    # containment: direct entry starts the scope; the scoped runner verifies it before any device or the lease
    ("""def cmd_gpu(argv):
""", """def gpu_outer(argv, subset, build, pins, plan, need, until):
    \"\"\"Direct entry of `gpu`: run this same command inside its own cgroup v2 scope and wait. The scoped runner prints
    its own output. This process prints only when no scope could be established (refused, exit 2), when another
    contained run is still active (not-ready, exit 6), or when the scope ended the runner (memory, runtime): then it
    writes the verdict and receipts the runner could not.\"\"\"
    lim = limits()
    stamp = time.strftime('%Y%m%d-%H%M%S')
    try:
        caps = lim.plan_caps(subset, plan, STEPS, need, until)
        unit = lim.unit_name(build, subset, stamp, lim.HOST.pid())
        slice_ = lim.slice_from_env()
    except lim.ContainmentError as e:
        print(json.dumps({'verdict': 'refused', 'exit': 2, 'error': f'containment: {e}'}))
        return 2
    stop, parent = lim.before_scope(unit)
    if stop:
        print(json.dumps(stop))
        return stop['exit']
    inner = [lim.HOST.python, '-IB', str(Path(__file__).resolve()), 'gpu', *argv]
    end = lim.run_scoped(unit, caps, inner, lim.entry_path(EVID, unit), stamp, slice_, parent)
    if end['state'] == 'not-established':
        print(json.dumps({'verdict': 'refused', 'exit': 2, 'error': 'containment: ' + end['error'], 'unit': unit}))
        return 2
    if end['state'] == 'refused':            # the runner printed its refusal
        return 2
    if end['state'] in ('finished', 'runner-exited'):
        return end['rc']
    return scope_ended(end, subset, build, pins, plan, until, stamp)


def scope_ended(end, subset, build, pins, plan, until, stamp):
    \"\"\"The scope ended the runner: finish its record as a safety stop of kind memory, timeout or killed.\"\"\"
    run = EVID / f'{build}-{subset}-{stamp}'
    lim = limits()
    lim.ENDED = dict(end.get('entry') or {}, ended={k: end.get(k) for k in ('state', 'reason', 'result', 'rc',
                                                                           'wall_s', 'outer_killed')})
    v = load_json(run / 'verdict.json')
    if not (v and v.get('exit') is not None):        # else the runner was ended after its verdict was written
        v = write_verdict(scope_record(end, run, build, pins, plan, until), subset)
    print(json.dumps({'run': tilde(run), 'verdict': v['verdict'], 'safety_kind': v['safety_kind'], 'exit': v['exit'],
                      'status_by_step': v['status_by_step']}, indent=1))
    return v['exit']


def scope_record(end, run, build, pins, plan, until):
    \"\"\"Steps the runner recorded stay; the first missing one is the safety stop, the rest were not started.\"\"\"
    ctx = Ctx(run, build, pins, soft=False, deadline=until - 2)
    ctx.started = (end.get('entry') or {}).get('started') or ctx.started
    caps = end['caps']
    why = (f'scope {end["unit"]} ended the runner ({end["reason"]}; systemd result {end["result"]}, exit {end["rc"]}, '
           f'{end["wall_s"]} s; caps {caps["memory_max"]} B, {caps["tasks_max"]} tasks, {caps["runtime_s"]} s)')
    first = True
    for sid in plan:
        s = load_json(run / sid / 'step.json')
        if s:
            ctx.steps[sid] = s
        elif first:
            finish_step(ctx, sid, {'status': 'safety-stop', 'safety_kind': end['reason'], 'problems': [why]})
            first = False
        else:
            finish_step(ctx, sid, {'status': 'skipped', 'problems': [f'not started: {why}']})
    return ctx


def cmd_gpu(argv):
"""),
    ("""    gfx = lab()
    lock = gfx.SharedLock()
    try:
        lock.acquire(max_wait=0)
    except RuntimeError:
        print(json.dumps({'verdict': 'not-ready', 'exit': 6, 'error': 'shared GPU lock busy'}))
        return 6
    stamp = time.strftime('%Y%m%d-%H%M%S')
""", """    lim = limits()
    if not lim.HOST.environ.get('B79G_SCOPE'):     # direct entry: the whole runner goes into its own scope first
        return gpu_outer(argv, subset, build, pins, plan, need, until)
    held = lim.contain_inner(lim.HOST.environ['B79G_SCOPE'], build, subset, plan, STEPS, need, until, EVID)
    if not held['ok']:                              # verified before any device, the lease or the lab harness
        print(json.dumps({'verdict': 'refused', 'exit': 2, 'error': 'containment: ' + '; '.join(held['problems'][:4]),
                          'unit': held.get('unit')}))
        return 2
    pre = lim.preflight(EVID)
    if pre['problems']:
        print(json.dumps({'verdict': 'not-ready', 'exit': 6, 'error': '; '.join(pre['problems']), 'limits': pre}))
        return 6
    gfx = lab()
    lock = gfx.SharedLock()
    try:
        lock.acquire(max_wait=0)
    except RuntimeError:
        print(json.dumps({'verdict': 'not-ready', 'exit': 6, 'error': 'shared GPU lock busy'}))
        return 6
    stamp = held['stamp']
"""),
    ("""    v = write_verdict(ctx, subset)
    print(json.dumps({'run': tilde(ctx.out), 'verdict': v['verdict'], 'safety_kind': v['safety_kind'], 'exit': v['exit'],
                      'status_by_step': v['status_by_step']}, indent=1))
    return v['exit']


def cmd_compare(argv):""", """    limits().observe_end()
    v = write_verdict(ctx, subset)
    print(json.dumps({'run': tilde(ctx.out), 'verdict': v['verdict'], 'safety_kind': v['safety_kind'], 'exit': v['exit'],
                      'status_by_step': v['status_by_step']}, indent=1))
    return v['exit']


def cmd_compare(argv):"""),
    ("""                    'lock': '/run/user/1000/eyelinux-v10.lock (non-blocking)', 'deadline': ctx.deadline}}
""", """                    'lock': '/run/user/1000/eyelinux-v10.lock (non-blocking)', 'deadline': ctx.deadline,
                    'limits': limits().LIMITS, 'containment': limits().record()}}
"""),
    ("""    for p in (ROOT / 'qual.py', ROOT / 'probe.py', VKQUAL, DRMPARAMS, GLMATRIX, ROOT / 'refs/ref58.json'):""",
     """    for p in (ROOT / 'qual.py', ROOT / 'probe.py', VKQUAL, DRMPARAMS, GLMATRIX, ROOT / 'refs/ref58.json',
              ROOT / 'tools/b79limits.py'):"""),
]

P['probe.py'] = [
    # a verdict is a few KiB (the saved ones are 15 and 28 KiB); a huge file is not read into memory
    ("""            for v in self.evidence.glob('*/verdict.json'):
                try:
                    d = json.loads(v.read_text())
""", """            for v in self.evidence.glob('*/verdict.json'):
                try:
                    if v.stat().st_size > 4 << 20:
                        continue
                    d = json.loads(v.read_text())
"""),
]

P['launch/eyelinux-gfx79'] = [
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
    \"\"\"The results of sp.run(timeout=5), with the output capped at `cap` (probe.py prints a few KiB) and the probe's
    whole session ended with it, so a descendant holding the pipe open cannot keep the launcher waiting.\"\"\"
    try:
        p = sp.Popen([sys.executable, '-IB', str(probe)], stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL,
                     start_new_session=True)
    except OSError as e:
        return 2, {'error': f'probe: {type(e).__name__}'}
    late = threading.Event()

    def end():
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass

    def expire():
        late.set()
        end()
    timer = threading.Timer(timeout, expire)
    timer.daemon = True
    timer.start()
    try:
        out = p.stdout.read(cap + 1)
    finally:
        timer.cancel()
        end()
        p.stdout.close()
        rc = p.wait()
    if late.is_set():
        return 2, {'error': 'probe: TimeoutExpired'}
    if len(out) > cap:
        return 2, {'error': 'probe: output over the cap'}
    try:
        return rc, json.loads(out.decode())
    except ValueError as e:
        return 2, {'error': f'probe: {type(e).__name__}'}
"""),
]

# scratch on disk: /dev/shm is RAM with no swap here, and a killed run would leave it there until reboot
P['launch/test_gfx79.py'] = [
    ('"""Tests for the eyelinux-gfx79 proposal in a scratch tree under /dev/shm (fake launchers',
     '"""Tests for the eyelinux-gfx79 proposal in a scratch tree under graphics/scratch (fake launchers'),
    ("    t = Path(tempfile.mkdtemp(prefix='b79g-launch-', dir='/dev/shm'))\n",
     "    scratch = Path(__file__).resolve().parents[1] / 'scratch'\n"
     "    scratch.mkdir(exist_ok=True)\n"
     "    t = Path(tempfile.mkdtemp(prefix='b79g-launch-', dir=str(scratch)))\n"),
]
P['tools/cpufix.py'] = [
    ("    tmp = Path(tempfile.mkdtemp(prefix='b79g-fx-', dir='/dev/shm'))\n",
     "    (q.ROOT / 'scratch').mkdir(exist_ok=True)\n"
     "    tmp = Path(tempfile.mkdtemp(prefix='b79g-fx-', dir=str(q.ROOT / 'scratch')))\n"),
]
P['tools/uapi_abi.py'] = [
    ("    with tempfile.TemporaryDirectory(prefix='b79g-abi-', dir='/dev/shm') as tmp:\n",
     "    (ROOT / 'scratch').mkdir(exist_ok=True)\n"
     "    with tempfile.TemporaryDirectory(prefix='b79g-abi-', dir=str(ROOT / 'scratch')) as tmp:\n"),
]
P['INTERFACE.md'] = [
    ("""record yet for a step that needs one).
""", """record yet for a step that needs one).

Containment (`tools/b79limits.py`, `limits/AUDIT.md`): `gpu` runs the whole runner and every process it starts in
a transient systemd user scope `b79g-<build>-<subset>-<stamp>-p<entry pid>.scope` (slice `b79g.slice`, or
`B79G_SLICE=NAME.slice`) with MemoryMax (s2-d14 2 GiB, smoke 8 GiB, full 12 GiB), MemorySwapMax=0, TasksMax (256,
1024, 1024), RuntimeMaxSec (s2-d14: the slot, so the scope ends by `--until`; smoke and full: the slot plus 60 s; at
most the plan's worst case), TimeoutStopSec=2, OOMPolicy=kill and `--collect`. No OOM score is changed. The runner
checks the scope in cgroupfs and systemd before it opens any device or takes the lock, and ends with the entry
process (parent-death signal). When the scope cannot be established or verified, when a unit of that name exists,
or when the entry process itself is in a b79g scope, `gpu` prints `{"verdict": "refused", "exit": 2, "error":
"containment: ..."}` and exits **2** without a run directory; while another b79g scope is active it exits **6**
(not ready). When the scope ends the runner (memory or runtime), the entry process writes the verdict and receipts
as a safety stop (exit **5**, safety_kind `memory`, `timeout` or `killed`). SIGTERM to the entry process ends its
own scope and then itself. `plan`, `cpu`, `d14-guard`, `compare`, `ref58` and probe.py never start a scope.
"""),
]


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def build(root=None, check_base=True):
    """Returns (patch text, {path: new text}). Raises SystemExit when a base file changed."""
    diff, new_files = [], {}
    for rel, reps in P.items():
        src = HERE / 'before' / (rel + '.txt') if root is None else Path(root) / rel
        old = src.read_text()
        if check_base and rel in BASE and sha(old) != BASE[rel]:
            raise SystemExit(f'{rel} changed since the proposal (sha256 {sha(old)[:12]}); regenerate the replacements')
        new = old
        for a, b in reps:
            n = new.count(a)
            if n != 1:
                raise SystemExit(f'{rel}: expected text found {n} times:\n{a[:200]}')
            new = new.replace(a, b)
        new_files[rel] = new
        diff += difflib.unified_diff(old.splitlines(True), new.splitlines(True), f'a/{rel}', f'b/{rel}')
    for rel, src in NEW.items():
        if root is not None and (Path(root) / rel).exists():
            raise SystemExit(f'{rel} already exists in the tree')
        text = src.read_text()
        new_files[rel] = text
        diff += difflib.unified_diff([], text.splitlines(True), '/dev/null', f'b/{rel}')
    head = ('# bridge79/graphics: cgroup v2 containment of `qual.py gpu` and resource limits (limits/AUDIT.md).\n'
            '# Apply from summit/bridge79/graphics:  patch -p1 < limits/graphics79-limits.patch\n'
            '# Revert:                              patch -p1 -R < limits/graphics79-limits.patch\n'
            '# Base files (sha256):\n' + ''.join(f'#   {k} {v}\n' for k, v in BASE.items()) +
            ''.join(f'# New file: {k} (sha256 {sha(new_files[k])})\n' for k in NEW))
    return head + ''.join(diff), new_files


def main():
    text, files = build()
    if PATCH.read_text() != text:
        raise SystemExit('archived patch differs from reconstructed proposal')
    print(json.dumps({'patch': str(PATCH.relative_to(ROOT)), 'sha256': sha(text), 'files': sorted(files),
                      'hunks': text.count('\n@@ '), 'lines': text.count('\n')}, indent=1))


if __name__ == '__main__':
    main()
