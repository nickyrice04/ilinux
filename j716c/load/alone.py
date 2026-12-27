#!/usr/bin/env python3
"""alone.py: build speed with nobody at the desk, today against the service. Then the service for 60 s on a quiet machine. Run through flock, under four minutes."""
import json, os, subprocess as sp, sys, time, signal
import busy
signal.signal(signal.SIGTERM, lambda *_: sys.exit(5)); H, S, N = busy.H, busy.S, busy.N; out = open(H / 'runs/alone.jsonl', 'a', buffering=1)
for name in ('base', 'svc', 'svc', 'base'):
    q = busy.wait_ready(); svc = busy.Service() if name == 'svc' else None; proc = None
    try:
        if svc: svc.t0 = time.monotonic()
        proc = busy.scope(f'{N}lab-load', f'{N}app.slice', [H / 'lab/loads.sh', 'compile', S], '90G', 600, (), stdout=sp.DEVNULL, stderr=sp.DEVNULL); time.sleep(7); b, t = busy.built(), time.monotonic(); time.sleep(20)
        r = dict(policy=name, start=q, files_s=round((busy.built() - b) / (time.monotonic() - t), 2), hot=int(busy.HOT.read_text()) / 1e3)
    finally:
        log = svc.end() if svc else None; busy.stop(f'{N}lab-load')
        if proc: proc.terminate(); proc.wait()
        sp.run(['find', str(S / 'out'), '-mindepth', '1', '-delete'])
    r['service'] = log; out.write(json.dumps(r) + '\n'); print(r, flush=True)
q = busy.settle(); svc = busy.Service(); time.sleep(60); r = dict(policy='quiet 60 s', start=q, service=svc.end()); out.write(json.dumps(r) + '\n'); print(r)
