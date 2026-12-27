#!/usr/bin/env python3
"""Offline: does ab.py's analysis resolve 0.1 W on real quiet-idle traces?

Takes the saved 13 and 14 December idle recordings (4 Hz, alternating CPU profiles that
differed by 0.02-0.05 W), keeps fresh SMC values, cuts random stretches into the ab.py
schedule and adds a known step to the B arms. Counters were not saved then, so the
quiet-second filter only sees CPU busy."""
import importlib.util, json, random, statistics as st, sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("ab", __file__.rsplit("/", 2)[0] + "/ab.py")
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
BASE = "/home/omarchy/Projects/eyelinux/adaptive/runs/"
traces = []
for r in ("idle-1z1k1cnx", "idle-l78pw4sw"):
    rows, last = [], None
    for l in open(BASE + r + "/data.jsonl"):
        d = json.loads(l)
        if d["W"] != last:
            rows.append(dict(W=d["W"], busy=d["busy"] * 1000, agent=0, dcp=0, hid=0, timer=0, ipi=0, wifi=0, nvme=0))
            last = d["W"]
    traces.append(rows)
rng = random.Random(7)
def trial(step, holds=4, drift=0.0):
    out = []
    for h in range(holds):
        tr = rng.choice(traces); n = 8 * 25; s = rng.randrange(len(tr) - n)
        arms = []
        for i, code in enumerate(("ABBABAAB", "BAABABBA")[h % 2]):
            seg = tr[s + 25 * i + 5: s + 25 * i + 25]
            arms.append(dict(code=code, rows=[dict(r, W=r["W"] + (step if code == "B" else 0) + drift * (25 * i + j) / 200) for j, r in enumerate(seg)]))
        out.append(arms)
    return ab.analyse(out)
for holds in (2, 4, 6):
    for step, drift in ((0, 0), (0, .5), (-.05, 0), (-.1, 0), (-.1, .5), (-.2, 0)):
        R = [trial(step, holds, drift) for _ in range(600)]
        R = [r for r in R if "ci95" in r]
        neg = sum(r["ci95"][1] < 0 for r in R) / len(R)
        pos = sum(r["ci95"][0] > 0 for r in R) / len(R)
        cov = sum(r["ci95"][0] <= step <= r["ci95"][1] for r in R) / len(R)
        print(f"holds {holds} step {step:+.2f} W drift {drift:.1f} W/hold: mean {st.mean(r['change_W'] for r in R):+.3f}  "
              f"half-width median {st.median(r['half_width_W'] for r in R):.3f}  says 'less' {100*neg:5.1f}%  says 'more' {100*pos:4.1f}%  interval covers truth {100*cov:.1f}%")
