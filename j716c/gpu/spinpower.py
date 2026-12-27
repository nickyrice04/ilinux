#!/usr/bin/env python3
"""spinpower.py LABEL SECS MODE...: what one small spinner in a browser costs in the private desktop. Run under ../lab.lock. MODE = still, spin or steps, in the order given. Per cell: compositor frames a second, GPU ms a second by program, watts."""
import json, os, signal, subprocess as sp, sys, time
from pathlib import Path
G = Path(__file__).resolve().parent; os.environ['LAB_NAME'] = 'gpu'; os.environ['LAB_FILES'] = str(G / 'scratch'); sys.path[:0] = [str(G / 'lab'), str(G.parent / 'load')]
import busy; from busy import R, S, scope, stop; from busygpu import frames; from gpuwho import who; from watch import Watch; from quiet import settle
signal.signal(signal.SIGTERM, lambda *_: sys.exit(5)); label, secs, modes = sys.argv[1], float(sys.argv[2]), sys.argv[3:]; out = open(G / 'runs' / f'{label}.jsonl', 'a', buffering=1); sp.run(['rm', '-rf', str(R)]); sam = busy.Sampler()
comp = scope('gpulab-comp', 'gpusession.slice', [G / 'lab/stack.sh', R], '4G', stdout=open(S / 'stack.out', 'w'), stderr=sp.STDOUT, env={**os.environ, 'NEST_HIGH': '1', 'NEST_WHO': 'EGL'})
def cpu(): return {u: int(next(l for l in open(busy.UG / f'gpu{p}.slice/gpulab-{u}.scope/cpu.stat') if l.startswith('usage')).split()[1]) / 1e3 for u, p in (('comp', 'session'), ('app', 'app'))}
try:
    with Watch() as w:
        for _ in range(150):
            if (R / 'up').exists() and (R / 'up').stat().st_size: break
            time.sleep(.1)
        app = scope('gpulab-app', 'gpuapp.slice', ['node', G / 'lab/spin.mjs', R, S], '6G', stdin=sp.PIPE, stdout=sp.PIPE, text=True); print(app.stdout.readline().strip())
        for m in modes:
            app.stdin.write(m + '\n'); app.stdin.flush(); app.stdout.readline(); q = settle(1.2, 64, 25); time.sleep(1); t0 = time.monotonic(); c0 = cpu(); g = who(secs); t1 = time.monotonic(); c1 = cpu(); time.sleep(.2)
            n = [x for x in frames() if t0 * 1e3 <= x[0] <= t1 * 1e3]; pid = (R / 'up').read_text().split()[0]
            r = dict(mode=m, start=q, secs=round(t1 - t0, 1), fps=round(len(n) / (t1 - t0), 1), comp_gpu=g.get(f'Hyprland {pid}'), app_gpu=[round(sum(x), 2) for x in zip(*[v for k, v in g.items() if 'chrom' in k])], cpu_ms_s={k: round((c1[k] - c0[k]) / (t1 - t0), 1) for k in c0}, W=sam.cut(t0, t1)['W']); out.write(json.dumps(r) + '\n'); print(json.dumps(r), flush=True)
            if w.hit: break
        app.stdin.write('quit\n'); app.stdin.flush(); app.wait(8)
finally:
    for u in ('gpulab-app', 'gpulab-comp'): stop(u)
    sam.quit = True; comp.wait()
