#!/usr/bin/env python3
"""wakes.py LABEL POLICY...: scheduler delays alone, during the build. Reuses busy.py's groups and policies. Run through flock."""
import json, os, subprocess as sp, sys, time, signal
import busy, policy
from pathlib import Path
signal.signal(signal.SIGTERM, lambda *_: sys.exit(5)); H, S, UG = busy.H, busy.S, busy.UG; out = open(H / 'runs' / f'{sys.argv[1]}.jsonl', 'a', buffering=1)
for name in sys.argv[2:]:
    q = busy.wait_ready(); proc = None; p = policy.get('base' if name == 'idle' else name)
    keep = busy.scope('loadlab-comp', 'loadsession.slice', ['sleep', '60'], '64M'); app = busy.scope('loadlab-app', 'loadapp.slice', ['bash', '-c', 'read; exec "$0" 5', H / 'lab/wake'], '256M', stdin=sp.PIPE, stdout=sp.PIPE, text=True)
    try:
        if name != 'idle': proc = busy.scope('loadlab-load', p.load_slice, [*p.load_prefix, H / 'lab/loads.sh', 'compile', S], '90G', 600, (), stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        time.sleep(.5); p.loaded(UG); time.sleep(3); app.stdin.write('\n'); app.stdin.flush(); b0 = busy.built(); cc = sp.run(['pgrep', '-n', 'cc1'], capture_output=True, text=True).stdout.strip(); pol = sp.run(['chrt', '-p', cc], capture_output=True, text=True).stdout.split('\n')[0][-14:] if cc and name != 'idle' else ''
        r = json.loads(app.stdout.readline()); r.update(policy=name, start=q, cap=busy.cap(), hot=int(busy.HOT.read_text()) / 1e3, built=busy.built() - b0, build_class=pol); out.write(json.dumps(r) + '\n')
        print(f"{name:14} runq {r['runq_ms']} wake {r['wake']} hand {r['handover']} work {r['work1']} fast {r['on_fast_cores']} n {r['n']}/{r['expected']} built {r['built']} hot {r['hot']:.0f} cap {r['cap']} {pol}", flush=True)
    finally:
        for u in ('loadlab-load', 'loadlab-app', 'loadlab-comp'): busy.stop(u)
        sp.run(['find', str(S / 'out'), '-mindepth', '1', '-delete'])
