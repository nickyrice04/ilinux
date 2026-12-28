#!/usr/bin/env python3
"""Is the running system the 58 the plan starts from, and does it meet the tool's conditions? Reads only, no root.
The boot partition itself is not read here (root only): `raw-esp` and `status --gates install` do that on the day."""
import json, sys
from pathlib import Path
N = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(N / "kt"))
from ktrial import services, system as S, payload as P
plan = json.loads(next((N / "kt/plans").glob("*-guarded-sep.json")).read_text()); live = S.live(); p = live.probe; bad = 0
def say(ok, name, detail="", block=True):
    global bad; bad += (not ok and block); print(f"{'ok  ' if ok else 'BAD ' if block else 'LOOK'} {name}  {detail}"[:210])
say(p.uname() == plan["base"]["release"], "running kernel", p.uname())
m = p.measurements(); want = plan["base"]["measurements"]
for k, v in want.items(): say(m.get(k) == v, f"started from: {k}", f"{str(m.get(k))[:16]} (plan {v[:16]})")
for c in services.static_gates(live, plan["release"]): say(c.ok, c.name, c.detail, c.block)
now = services.predict("plain", plan["base"]["release"], ())
for c in services.check_units(now, p.units([e.unit for e in now.expectations])): say(c.ok, c.name, c.detail, c.block)
print("plan", plan["id"][:12], "tool", plan["tool_sha256"][:12]); sys.exit(bad > 0)
