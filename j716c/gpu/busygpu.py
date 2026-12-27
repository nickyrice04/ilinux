#!/usr/bin/env python3
"""busygpu.py LABEL CELL...: everyday actions in the private desktop beside a GPU load. Run under ../lab.lock, under four minutes. Sibling of ../load/busy.py, whose groups, limits and checks it uses.
CELL = none or MODE:MS:DEPTH:PRIORITY[+compile], for example compute:20:2:medium. Cells run in the order given, so give them alternated.
--high gives the nested compositor the priority the real one has. --page uses Chromium instead of the small window. --rounds N.
Frames are timed by the GPU's own finish, from nest.so, not by the headless output's report. Stops at the first new kernel message from the GPU, display or memory. Rows go to runs/LABEL.jsonl."""
import argparse, bisect, json, os, signal, subprocess as sp, sys, time
from pathlib import Path
G = Path(__file__).resolve().parent; os.environ['LAB_NAME'] = 'gpu'; os.environ['LAB_FILES'] = str(G / 'scratch'); sys.path[:0] = [str(G / 'lab'), str(G.parent / 'load')]
import busy, policy; from busy import R, S, UG, scope, stop, built, wait_ready
from watch import Watch
YIELD = policy.P(load_slice=policy.BACK, hint='0', weight=30, long=10000000)
def frames(): return [tuple(map(float, l.split())) for l in open(R / 'frames.log') if l.count(' ') == 1 and l.endswith('\n')]
def measure(rows, fr, t0, t1):
    """rows from the window or the page -> lists of ms. fr = (handed over, finished) per composed frame."""
    H = [a for a, _ in fr]; m = {k: [] for k in ('gpu', 'finish_gap', 'key', 'app_gap', 'update_screen', 'update', 'page', 'launch')}
    m['gpu'] = [b - a for a, b in fr if t0 <= a <= t1]
    def gaps(a, b): f = [e for h, e in fr if a <= h <= b]; return [y - x for x, y in zip(f, f[1:])]
    for r in rows:
        for k in r.get('key', []):
            i = bisect.bisect_right(H, k[3] + k[2] + .6) - 1      # the frame the compositor reported as shown
            if i >= 0: m['key'].append(fr[i][1] - k[3])
        if 'scroll' in r: m['app_gap'] += r['scroll']; m['finish_gap'] += gaps(*r['at'])
        if 'gap' in r:
            m['app_gap'] += r['gap']; m['finish_gap'] += gaps(*r['at']); m['update'] += r['update']; m['page'].append(r['page'])
            for a, d in zip(r['upat'], r['update']):
                i = bisect.bisect_left(H, a + d - .5)              # the first frame composed after the page's own update
                if i < len(H) and H[i] < a + 1000: m['update_screen'].append(fr[i][1] - a)
        if r.get('launch'): m['launch'].append(r['launch'])
    return {k: [round(x, 2) for x in v] for k, v in m.items() if v}
def pc(v, q): v = sorted(v); return v[min(len(v) - 1, int(q * len(v)))]
def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(5))
    a = argparse.ArgumentParser(); a.add_argument('label'); a.add_argument('cells', nargs='+'); a.add_argument('--rounds', type=int, default=3); a.add_argument('--high', action='store_true'); a.add_argument('--page', action='store_true'); a.add_argument('--warm', type=float, default=1.0)
    a = a.parse_args(); out = open(G / 'runs' / f'{a.label}.jsonl', 'a', buffering=1); sp.run(['rm', '-rf', str(R)]); sam = busy.Sampler(); env = {**os.environ, 'NEST_HIGH': str(int(a.high)), 'NEST_WHO': 'EGL'}
    comp = scope('gpulab-comp', 'gpusession.slice', [G / 'lab/stack.sh', R], '4G', stdout=open(S / 'stack.out', 'w'), stderr=sp.STDOUT, env=env); bad = 0
    try:
        with Watch() as w:
            for _ in range(150):
                if (R / 'up').exists() and (R / 'up').stat().st_size: break
                time.sleep(.1)
            else: raise SystemExit('nested compositor did not start')
            log = next(R.glob('hypr/*/hyprland.log')).read_text(errors='replace'); got = 'high' if 'Got a high priority' in log else 'not high'
            if (got == 'high') != a.high: raise SystemExit(f'compositor priority is {got}')
            app = scope('gpulab-app', 'gpuapp.slice', [*(['node', G / 'lab/page.mjs'] if a.page else [sys.executable, '-B', G / 'lab/agent.py']), R, S], '6G', stdin=sp.PIPE, stdout=sp.PIPE, text=True)
            def ask(c): app.stdin.write(c + '\n'); app.stdin.flush(); return json.loads(app.stdout.readline())
            ready = json.loads(app.stdout.readline()); time.sleep(1); out.write(json.dumps(dict(kind='run', label=a.label, at=time.time(), high=a.high, page=a.page, ready=ready)) + '\n')
            for k, cell in enumerate(a.cells):
                q = wait_ready(); gpu, cpu = cell.replace('+compile', ''), cell.endswith('+compile'); L = C = None; lo = {}
                if cpu:      # the build as the installed yield service leaves it: its own group at weight 30, no clock hint, 10 ms slices
                    C = scope('gpulab-load', policy.BACK, [G.parent / 'load/lab/loads.sh', 'compile', S], '60G', 600, stdout=sp.DEVNULL, stderr=sp.DEVNULL); time.sleep(.3); YIELD.loaded(UG)
                if gpu != 'none':
                    m, ms, depth, pr = gpu.split(':'); L = w.own(scope('gpulab-gpu', 'gpuapp.slice', [G / 'lab/gload', m, ms, depth, 60, pr], '2G', 100, stdout=sp.PIPE, stderr=sp.DEVNULL, text=True))
                    if not L.stdout.readline(): print('load did not start', L.wait()); bad = 1; break
                time.sleep(a.warm); t0 = time.monotonic(); b0 = built(); rows = []
                for i in range(a.rounds):
                    for c in (['page'] if a.page else ['key 10', 'scroll 900', 'launch']): rows.append(ask(c))
                t1 = time.monotonic(); b1 = built(); time.sleep(.3)
                if L:
                    L.send_signal(signal.SIGTERM)
                    try: lo = json.loads(L.communicate(timeout=20)[0].strip().split('\n')[-1])
                    except Exception as e: print('load gave no result', e); bad = 1
                if C: stop('gpulab-load'); C.wait(); sp.run(['find', str(S / 'out'), '-mindepth', '1', '-delete'])
                time.sleep(.2); d = measure(rows, frames(), t0 * 1e3, t1 * 1e3)
                rec = dict(kind='cell', label=a.label, high=a.high, page=a.page, k=k, cell=cell, start=q, secs=round(t1 - t0, 1), built=b1 - b0, load=lo, ms=d, **{x: y for x, y in sam.cut(t0, t1).items() if x != 'trace'}); out.write(json.dumps(rec) + '\n'); f = d['finish_gap']
                print(f"{cell:30} finish {pc(d['gpu'], .5):5.1f} {pc(d['gpu'], .95):5.1f} late {100 * sum(x > 12.5 for x in f) / len(f):4.0f}% of {len(f)} max {max(f):4.0f} | " + (f"update>screen {pc(d['update_screen'], .5):4.0f} {pc(d['update_screen'], 1):4.0f} page {pc(d['page'], .5):4.0f} app late {100 * sum(x > 12.5 for x in d['app_gap']) / len(d['app_gap']):3.0f}%" if a.page else f"key>screen {pc(d['key'], .5):5.1f} {pc(d['key'], .95):5.1f} launch {pc(d.get('launch', [0]), .5):4.0f}")
                      + f" | load {lo.get('per_s')}/s work {lo.get('work_per_s')} gpu {lo.get('gpu_ms')} built {b1 - b0} | {rec['W']} W {rec['hot']:.0f} C", flush=True)
                if w.hit or bad: bad = 1; break
            if not bad: app.stdin.write('quit\n'); app.stdin.flush(); app.wait(8)
    finally:
        for u in ('gpulab-load', 'gpulab-gpu', 'gpulab-app', 'gpulab-comp'): stop(u)
        sam.quit = True; comp.wait()
    sys.exit(6 if bad else 0)
if __name__ == '__main__': main()
