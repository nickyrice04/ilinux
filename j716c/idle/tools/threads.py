#!/usr/bin/env python3
"""Read-only: per-thread CPU and wake rate for named processes, in slices."""
import os, re, sys, time
secs, slices, names = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3:]
def snap():
    o = {}
    for p in os.listdir("/proc"):
        if not p.isdigit(): continue
        try:
            c = open(f"/proc/{p}/comm").read().strip()
            if c not in names: continue
            for t in os.listdir(f"/proc/{p}/task"):
                b = f"/proc/{p}/task/{t}/"
                s = open(b + "status").read()
                o[p, t] = (c, open(b + "comm").read().strip(), int(open(b + "schedstat").read().split()[0]),
                           int(re.search(r"^voluntary_ctxt_switches:\s+(\d+)", s, re.M)[1]))
        except (OSError, TypeError): pass
    return o
hist = [snap()]
for _ in range(slices):
    time.sleep(secs); hist.append(snap())
rows = []
for k, v in hist[-1].items():
    o = hist[0].get(k)
    if not o: continue
    d = secs * slices
    per = [round((hist[i+1][k][2] - hist[i][k][2]) / 1e6 / secs, 1) for i in range(slices) if k in hist[i] and k in hist[i+1]]
    rows.append(((v[2]-o[2])/1e6/d, (v[3]-o[3])/d, k[0], v[0], v[1], per))
for r in sorted(rows, reverse=True)[:22]:
    print(f"{r[0]:8.2f} ms/s {r[1]:7.1f} wakes/s  pid {r[2]:>8} {r[3]:<14} {r[4]:<16} slices {r[5]}")
