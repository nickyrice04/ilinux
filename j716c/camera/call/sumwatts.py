"""Medians per window, so another worker's short burst does not decide the result. A pair counts if foreign load stayed under 0.3 core in both."""
import json, sys
from collections import defaultdict
from pathlib import Path
T = defaultdict(list)
for f in sorted(Path(__file__).resolve().parent.glob('results/'+(sys.argv[1] if len(sys.argv) > 1 else 'watts')+'-*.json')):
    d = json.loads(f.read_text()); w = d['windows']; k = d['case'] + (' '+f.stem.split('-')[2] if f.stem.startswith('hint') else '')
    for a, b in (('rest1', 'send1'), ('rest2', 'send2')):
        if a in w and b in w: T[k].append((round(w[b]['watts_median']-w[a]['watts_median'], 2), max(w[a]['other_cores'], w[b]['other_cores']) < .3, w[a]['watts_median'], w[b]['watts_median'], w[b]['browser_cores']))
for k, v in T.items():
    g = sorted(x[0] for x in v if x[1]); print(f"{k:38} clean pairs {len(g)}/{len(v)}  adds {g[len(g)//2] if g else '-'} W  {g}  paused {[x[2] for x in v]}  sending {[x[3] for x in v]} cores {[x[4] for x in v]}")
