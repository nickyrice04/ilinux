#!/usr/bin/env python3
"""showwhere.py FILE: small saves per load, and what the slow ones slept on."""
import collections, json, sys
g = collections.defaultdict(list)
for l in open(sys.argv[1]): d = json.loads(l); g[d['load']].append(d)
for k, v in g.items():
    x = sorted(d['ms'] for d in v); p = lambda q: x[min(len(x) - 1, int(q * len(x)))]; print(f"\n{k}: n {len(x)}  p50 {p(.5):.1f}  p90 {p(.9):.1f}  p95 {p(.95):.1f}  p99 {p(.99):.1f}  max {x[-1]:.1f} ms;  over 30 ms: {sum(a > 30 for a in x)}, of those with a commit during the save: {sum(d['commits'] > 0 for d in v if d['ms'] > 30)}")
    for name, sel in (('typical', [d for d in v if d['ms'] <= p(.6)]), ('slowest tenth', [d for d in v if d['ms'] >= p(.9)])):
        w = collections.Counter(); [w.update(d['wait']) for d in sel]; print(f"  {name:14}", ', '.join(f"{a} {b / len(sel):.1f}" for a, b in w.most_common(6)))
