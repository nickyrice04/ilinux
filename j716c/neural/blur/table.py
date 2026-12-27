# SPDX-License-Identifier: MIT
"""table.py RESULT.json...: every arm against the resting phase of its own pass. Files with the same rate are pooled."""
import json
import statistics as st
import sys

pool = {}
for f in sys.argv[1:]:
    d = json.load(open(f))
    for p in {r["pass"] for r in d["rows"]}:
        rows = {r["arm"]: r for r in d["rows"] if r["pass"] == p}
        if any(r["meter_gap_s"] > 2 for r in rows.values()):
            print(f"{f} pass {p}: the power sensor stood still, left out")
            continue
        for arm, r in rows.items():
            pool.setdefault((d["args"]["rate"], d["args"].get("beside_call", False)), {}).setdefault(arm, []).append(
                r | {"more": r["watts"] - rows["rest"]["watts"], "more_soc": r["heatpipe_watts"] - rows["rest"]["heatpipe_watts"]})
for (rate, call), by_arm in sorted(pool.items()):
    print(f"\n{'as fast as it goes' if not rate else f'{rate:g} results per second'}{', beside a video encoder' if call else ''}")
    print(f"{'':9}{'passes':>7}{'W laptop':>10}{'W above rest, median (range)':>32}{'W above, chip part':>20}{'mJ each':>9}{'results/s':>11}{'ms':>7}{'ms p99':>8}{'cpu ms':>8}")
    for arm, rs in by_arm.items():
        def mid(k):
            return st.median(r[k] for r in rs)
        more = sorted(r["more"] for r in rs)
        each = 1e3 * mid("more") / mid("per_second")
        print(f"{arm:9}{len(rs):7}{mid('watts'):10.2f}{mid('more'):+14.2f} ({more[0]:+.2f} to {more[-1]:+.2f}){'':1}{mid('more_soc'):+18.2f}"
              f"{each:10.1f}{mid('per_second'):11.1f}{mid('ms_median'):8.3f}{mid('ms_p99'):8.2f}{mid('own_cpu_ms_each'):8.2f}")
