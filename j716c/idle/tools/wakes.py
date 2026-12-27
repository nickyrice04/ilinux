#!/usr/bin/env python3
"""Read-only: wakes per thread in short slices, to tell a fixed poll from event-driven work."""
import os, re, sys, time
secs, slices, names = float(sys.argv[1]), int(sys.argv[2]), sys.argv[3:]
def snap():
    o = {}
    for p in os.listdir("/proc"):
        if not p.isdigit(): continue
        try:
            c = open(f"/proc/{p}/comm").read().strip()
            if c not in names: continue
            for t in os.listdir(f"/proc/{p}/task"):
                s = open(f"/proc/{p}/task/{t}/status").read()
                w = open(f"/proc/{p}/task/{t}/wchan").read()
                o[p, t] = (c, open(f"/proc/{p}/task/{t}/comm").read().strip(), int(re.search(r"^voluntary_ctxt_switches:\s+(\d+)", s, re.M)[1]), w)
        except (OSError, TypeError): pass
    return o
h = [snap()]; t0 = time.monotonic(); ts = [t0]
for _ in range(slices):
    time.sleep(secs); h.append(snap()); ts.append(time.monotonic())
rows = []
for k, v in h[-1].items():
    if k not in h[0]: continue
    r = [round((h[i+1][k][2] - h[i][k][2]) / (ts[i+1] - ts[i]), 1) for i in range(slices) if k in h[i] and k in h[i+1]]
    rows.append(((v[2] - h[0][k][2]) / (ts[-1] - t0), k, v, r))
for a, k, v, r in sorted(rows, reverse=True)[:30]:
    print(f"{a:7.1f}/s pid {k[0]:>8} {v[0]:<14} {v[1]:<16} {v[3]:<26} {r}")
