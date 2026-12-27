#!/usr/bin/python3 -IBS
"""Split the saved December 21 Blender launches. Reads summit/graphics/runs only.

startup = Blender's own clock at "Saved" minus the script's render and scene-build times
outside = harness wall time minus that clock (launcher, sandbox and exit)
"""
import collections, json, re, statistics as st
from pathlib import Path
RUNS = Path(__file__).resolve().parents[2] / "graphics/runs"
rows = collections.defaultdict(list)
for path in sorted(RUNS.glob("apps-*/*/result.json")):
    r = json.loads(path.read_text())
    b = r.get("blender")
    log = "".join((path.parent / n).read_text(errors="replace") for n in ("stdout.txt", "stderr.txt"))
    m = re.search(r"^(\d+):(\d+\.\d+)\s+render\s+\| Saved", log, re.M)
    if b and m and r.get("verdict") == "ok":
        saved = int(m[1]) * 60 + float(m[2])
        rows[r["cfg"]].append((saved - b["seconds"] - b["build_s"], r["wall_s"] - saved, r["wall_s"]))
def show(v): return dict(median=round(st.median(v), 3), range=[round(min(v), 3), round(max(v), 3)])
print(json.dumps({k: dict(launches=len(v), startup_s=show([x[0] for x in v]), outside_s=show([x[1] for x in v]),
                          wall_s=show([x[2] for x in v])) for k, v in rows.items() if len(v) > 4}, indent=1))
