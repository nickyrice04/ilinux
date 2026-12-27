#!/usr/bin/env python3
"""table.py FILE [LOAD]: one line per policy, busy cells only."""
import collections, json, sys
from show import take, pct
C = collections.defaultdict(list); load = sys.argv[2] if len(sys.argv) > 2 else None
for l in open(sys.argv[1]):
    d = json.loads(l)
    if d['kind'] == 'cell' and (not load or d['load'] == load): C[d['load'], d['policy'] if d['cell'] == 'B' else '(idle)'].append(d)
print(f"{'load/policy':22}cells late>12.5  gap95 gapmax | key50 key95 keymax | launch50 max | shell50  max | fsync50  95 | app/comp runq | hot MHz  W  start | built/s")
for (ld, p), v in sorted(C.items(), key=lambda x: (x[0][0], x[0][1] != '(idle)')):
    o = take([r for d in v for r in d['rows']]); g = o['frame gap']; k = o['key>shown']; r = lambda n, q: pct(o[n], q)
    print(f"{ld + '/' + p:22}{len(v):3} {100 * sum(x > 12.5 for x in g) / len(g):7.1f}% {pct(g, .95):7.1f}{max(g):7.1f} |{pct(k, .5):6.1f}{pct(k, .95):6.1f}{max(k):7.1f} |{r('launch', .5):8.1f}{r('launch', 1):6.1f}|{r('shell', .5):8.1f}{r('shell', 1):7.1f}|{r('save 4K+fsync', .5):7.1f}{r('save 4K+fsync', .95):6.1f}|{r('app runq ms/scroll', .5):6.0f}{r('comp runq ms/scroll', .5):6.0f}  |{max(d['hot'] for d in v):5.0f} {[d['mhz'][2] for d in v]} {[round(d["W"]) for d in v]} cap {[d.get('cap_min') for d in v]} slow {[f"{100 * sum(x[2] < 2200 for x in d['trace'] if x[0] >= 0) / max(1, sum(x[0] >= 0 for x in d['trace'])):.0f}%" if 'trace' in d else '-' for d in v]} {[d.get('start',[0,0])[1] for d in v]} | {[round(d.get('built',0)/d['secs'],1) for d in v]}")
