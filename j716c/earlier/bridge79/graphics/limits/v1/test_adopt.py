#!/usr/bin/env python3
"""Tests of the proposed call-site changes (limits/adopt.diff), run on the patched copies that limits/mkadopt.py
writes to limits/scratch/adopt/. Each copy is loaded with its real path as __file__, so it reads the real pins and
evidence; it writes only under limits/scratch. Fakes are tiny python3 scripts. No GPU, no lock, no plan: the
cmd_gpu case refuses in preflight and its lab() is replaced by a function that raises.

    nice -n 19 python3 -IB limits/test_adopt.py [--json FILE]
"""
import contextlib, datetime as dt, importlib.util, io, json, os, shutil, signal, subprocess as sp, sys, time
from importlib.machinery import SourceFileLoader
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ADOPT = HERE / 'scratch' / 'adopt'
SCR = HERE / 'scratch' / 'adopt-tests'
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import b79limits as L  # noqa: E402

PY = sys.executable
ROWS = []


def check(name, ok, want, got):
    ROWS.append({'name': name, 'ok': bool(ok), 'want': want, 'got': got})
    print(f'{"ok  " if ok else "FAIL"} {name}: want {want}; got {got}', flush=True)


def load(name, real, code):
    loader = SourceFileLoader(name, str(code))
    spec = importlib.util.spec_from_file_location(name, str(real), loader=loader)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    loader.exec_module(m)
    return m


def fake(d, name, body):
    p = d / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('# b79lim-fake\n' + body)
    return p


def alive(pid):
    try:
        with open(f'/proc/{pid}/stat') as f:
            return f.read().rsplit(')', 1)[1].split()[0] != 'Z'
    except OSError:
        return False


def main(argv):
    t0 = time.monotonic()
    if SCR.exists():
        shutil.rmtree(SCR)
    SCR.mkdir(parents=True)
    r = sp.run([PY, '-IB', str(HERE / 'mkadopt.py')], stdout=sp.PIPE, stderr=sp.PIPE, text=True, timeout=60)
    d = sp.run(['/usr/bin/patch', '-p1', '--dry-run', '-d', str(ROOT)], stdin=open(HERE / 'adopt.diff'),
               stdout=sp.PIPE, stderr=sp.STDOUT, text=True, timeout=30)
    check('A1 the diff applies to the current files (dry run)', r.returncode == 0 and d.returncode == 0 and
          'FAILED' not in d.stdout, 'applies', (r.returncode, d.returncode, d.stdout.split('\n')[:6]))

    q0 = load('qual_orig', ROOT / 'qual.py', ROOT / 'qual.py')
    qa = load('qual_adopt', ROOT / 'qual.py', ADOPT / 'qual.py')
    qa.limits()
    pins = qa.load_pins()
    build = qa.build_of(pins) or 'none'

    # S0
    ctx = qa.Ctx(SCR / 'ctx', build, pins, soft=True)
    s = qa.run_s0(ctx, 'A2-S0')
    check('A2 S0 with the real probe (read only): unchanged result', s['status'] == 'pass' and s['probe_exit'] == 0,
          ('pass', 0), (s['status'], s['probe_exit'], s['problems'][:1]))
    fr = SCR / 'fakeroot'
    fake(fr, 'probe.py', 'import time\ntime.sleep(30)\n')
    real_root = (q0.ROOT, qa.ROOT)
    q0.ROOT = qa.ROOT = fr
    t_old = (q0.STEPS['S0']['timeout'], qa.STEPS['S0']['timeout'])
    q0.STEPS['S0']['timeout'] = qa.STEPS['S0']['timeout'] = 1
    try:
        try:
            q0.run_s0(q0.Ctx(SCR / 'ctx0', build, pins, soft=True), 'A3-S0')
            crashed = None
        except sp.TimeoutExpired as e:
            crashed = type(e).__name__
        check('A3a control: a hanging probe crashes the plan (uncaught TimeoutExpired, no verdict)',
              crashed == 'TimeoutExpired', 'TimeoutExpired', crashed)
        t = time.monotonic()
        s = qa.run_s0(ctx, 'A3-S0')
        check('A3b patched: S0 unavailable after its timeout, plan continues to the verdict',
              s['status'] == 'unavailable' and s['notes'] and 'timeout' in s['notes'][0] and
              time.monotonic() - t < 2.5, ('unavailable', 'probe timeout'), (s['status'], s['notes']))
        fake(fr, 'probe.py', 'import sys\nfor _ in range(128):\n    sys.stdout.write("x" * 65536)\n')
        s = qa.run_s0(ctx, 'A4-S0')
        check('A4 patched: an 8 MiB probe output stops at the 4 MiB cap', s['status'] == 'unavailable' and
              s['notes'] and 'output-cap' in s['notes'][0], ('unavailable', 'output-cap'), (s['status'], s['notes']))
    finally:
        q0.ROOT, qa.ROOT = real_root
        q0.STEPS['S0']['timeout'], qa.STEPS['S0']['timeout'] = t_old

    # S2 evidence text
    src = ROOT / 'evidence/cpu-20261221-140655/A1-pos-cpu'
    lim_saved = (L.LIMITS['text_head'], L.LIMITS['text_tail'])
    try:
        L.LIMITS['text_head'] = L.LIMITS['text_tail'] = 64 * 1024
        res = {}
        for case, junk in (('small', 0), ('large', 256 * 1024)):
            for who, q in (('orig', q0), ('adopt', qa)):
                out = SCR / f'A5-{case}-{who}'
                out.mkdir(parents=True)
                for f in ('stdout.txt', 'stderr.txt', 'meta.json', 'result.json'):
                    shutil.copy2(src / f, out / f)
                if junk:
                    with open(out / 'stderr.txt', 'a') as f:
                        f.write(('loader: debug message without findings\n' * (junk // 40 + 1))[:junk])
                c = q.Ctx(SCR / f'A5-ctx-{case}-{who}', build, pins, soft=True)
                st = q.eval_s2(c, 'A5', out, json.loads((out / 'result.json').read_text()),
                               json.loads((out / 'meta.json').read_text()))
                res[f'{case}-{who}'] = (st['status'], [p[:60] for p in st['problems']][:2])
    finally:
        L.LIMITS['text_head'], L.LIMITS['text_tail'] = lim_saved
    check('A5a small evidence: patched S2 evaluation equals the original', res['small-orig'] == res['small-adopt'] and
          res['small-orig'][0] == 'pass', 'both pass', {k: v for k, v in res.items() if k.startswith('small')})
    check('A5b stderr over the read limit: original passes it unread, patched says so (regression)',
          res['large-orig'][0] == 'pass' and res['large-adopt'][0] == 'regression' and
          'stderr is' in res['large-adopt'][1][0], ('pass', 'regression'),
          {k: v for k, v in res.items() if k.startswith('large')})

    # S7
    def snap(lines, status='ok'):
        x = L.Lines(lines)
        x.status = status
        return x
    before = (snap(['usb: a']), snap([]))
    saved = qa.kernel_snapshot
    try:
        qa.kernel_snapshot = lambda: (snap(['usb: a', 'usb: b']), snap([]))
        s_ok = qa.run_s7(ctx, before, None, sid='A6-S7-ok')['status']
        qa.kernel_snapshot = lambda: (snap(['usb: a', 'usb: b'], 'timeout'), snap([]))
        s_short = qa.run_s7(ctx, before, None, sid='A6-S7-short')
    finally:
        qa.kernel_snapshot = saved
    v = qa.verdict_of({'S7': {'status': s_short['status']}})
    check('A6 S7 with an unfinished journal read: unavailable, never pass', s_ok == 'pass' and
          s_short['status'] == 'unavailable' and v[0] == 'unavailable', ('pass', 'unavailable', 'unavailable'),
          (s_ok, s_short['status'], v, s_short['problems'][-1:]))

    # cmd_gpu refuses before lab() and the lock
    runs_before = sorted(os.listdir(qa.EVID))
    saved = (qa.lab, qa.KernelWatch, L.LIMITS['mem_floor'])

    def no_lab():
        raise RuntimeError('test: lab() must not be reached')
    qa.lab, qa.KernelWatch, L.LIMITS['mem_floor'] = no_lab, None, 1 << 60
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            until = (dt.datetime.now() + dt.timedelta(hours=2)).isoformat(timespec='seconds')
            rc = qa.cmd_gpu(['s2-d14', '--until', until])
        out = json.loads(buf.getvalue().strip().splitlines()[-1])
    except Exception as e:
        rc, out = None, {'error': f'{type(e).__name__}: {e}'}
    finally:
        qa.lab, qa.KernelWatch, L.LIMITS['mem_floor'] = saved
    check('A7 cmd_gpu below the memory floor: not-ready (exit 6) before lab(), lock or run directory',
          rc == 6 and out.get('verdict') == 'not-ready' and 'MemAvailable' in out.get('error', '') and
          sorted(os.listdir(qa.EVID)) == runs_before, (6, 'not-ready'), (rc, out.get('verdict'), out.get('error')))

    # launcher
    w = load('gfx79_adopt', ROOT / 'launch/eyelinux-gfx79', ADOPT / 'launch/eyelinux-gfx79')
    lr = SCR / 'launcher'
    cases = {}
    p = fake(lr, 'ok.py', 'import json\nprint(json.dumps({"verdict": "pass"}))\n')
    cases['ok'] = w.run_probe(p, timeout=5)
    p = fake(lr, 'flood.py', 'import sys\nfor _ in range(64):\n    sys.stdout.write("x" * 65536)\n')
    t = time.monotonic()
    cases['flood'] = w.run_probe(p, timeout=5) + (round(time.monotonic() - t, 2),)
    p = fake(lr, 'hang.py', 'import time\ntime.sleep(30)\n')
    t = time.monotonic()
    cases['hang'] = w.run_probe(p, timeout=1) + (round(time.monotonic() - t, 2),)
    p = fake(lr, 'held.py', 'import json, subprocess\nk = subprocess.Popen(["/usr/bin/sleep", "30"])\n'
             'print(json.dumps({"verdict": "pass", "kid": k.pid}), flush=True)\n')
    t = time.monotonic()
    held = w.run_probe(p, timeout=1)
    held_s = round(time.monotonic() - t, 2)
    time.sleep(0.2)
    kid_alive = alive(held[1].get('kid', 0)) if isinstance(held[1], dict) else None
    check('A8 launcher probe capture: normal, 4 MiB flood, hang, held pipe',
          cases['ok'] == (0, {'verdict': 'pass'}) and cases['flood'][0] == 2 and 'cap' in cases['flood'][1]['error']
          and cases['flood'][2] < 2 and cases['hang'][0] == 2 and cases['hang'][2] < 2 and held[0] == 0 and
          held_s < 2 and kid_alive is False,
          'pass; refused; refused in ~1 s; pass, descendant killed',
          {**{k: (v[0], v[1].get('error', v[1].get('verdict'))) + tuple(v[2:]) for k, v in cases.items()},
           'held': (held[0], held_s, kid_alive)})

    (ADOPT / 'scratch').mkdir(exist_ok=True)
    r = sp.run([PY, '-IB', str(ADOPT / 'launch/test_gfx79.py')], stdout=sp.PIPE, stderr=sp.STDOUT, text=True,
               timeout=120)
    last = r.stdout.strip().splitlines()[-1:] if r.stdout.strip() else []
    check('A9 the launcher test suite on the patched launcher, scratch on disk', r.returncode == 0,
          'exit 0', (r.returncode, last))
    shm = [n for n in os.listdir('/dev/shm') if n.startswith('b79g-')]
    check('A10 nothing of ours in /dev/shm', not shm, [], shm)

    pa = load('probe_adopt', ROOT / 'probe.py', ADOPT / 'probe.py')
    p0 = load('probe_orig', ROOT / 'probe.py', ROOT / 'probe.py')
    outs = []
    for m in (p0, pa):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = m.main([])
        o = json.loads(buf.getvalue())
        o.pop('elapsed_s', None)
        outs.append((code, o))
    check('A11 patched probe.py: same snapshot as the published one', outs[0] == outs[1], 'equal',
          (outs[0][0], outs[1][0], outs[0][1].get('verdict'), outs[1][1].get('verdict')))

    bad = [x['name'] for x in ROWS if not x['ok']]
    summary = {'schema': 1, 'passed': len(ROWS) - len(bad), 'total': len(ROWS), 'failed': bad,
               'elapsed_s': round(time.monotonic() - t0, 1), 'release': os.uname().release, 'cases': ROWS}
    if '--json' in argv:
        Path(argv[argv.index('--json') + 1]).write_text(json.dumps(summary, indent=1, default=str))
    print(f'{summary["passed"]}/{summary["total"]} as expected in {summary["elapsed_s"]} s')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
