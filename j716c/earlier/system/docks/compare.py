#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the current check and both candidates on the same made-up trees.

  python3 -IB compare.py [--write results.json]
"""
import json
from pathlib import Path
import re
import sys
import tempfile
from types import ModuleType

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixture  # noqa: E402
import portcheck  # noqa: E402

READINESS = HERE.parents[1] / "ane/devices/readiness.py"


def patched():
    """readiness.py before and after readiness-ports.patch, whether or not it has landed."""
    before = after = READINESS.read_text()
    for hunk in re.split(r"^@@.*\n", (HERE / "readiness-ports.patch").read_text(), flags=re.M)[1:]:
        lines = hunk.splitlines(keepends=True)
        old, new = ("".join(x[1:] for x in lines if x[0] in " " + side) for side in "-+")
        if after.count(new) == 1:
            before = before.replace(new, old)
        elif after.count(old) == 1:
            after = after.replace(old, new)
        else:
            raise SystemExit("readiness.py differs from the reviewed source")
    return before, after


def module(name, text):
    m = ModuleType(name)
    m.__file__ = str(READINESS)
    exec(compile(text, name, "exec"), m.__dict__)
    return m


CONTROL, NARROW = (module(n, t) for n, t in zip(("control", "narrow"), patched()))


def usb_issues(mod, root):
    issues = []
    ports = mod.usb_report(mod.Root(root), issues)["typec_ports"]
    issues = [(i["id"], i["severity"]) for i in issues]
    # The frozen I/O probe also counts the ports, so credit both versions with that.
    return issues + ([("typec.ports", "error")] if len(ports) != 4 else [])


def alarm(issues):
    """The rule the frozen I/O probe applies: a warning or error fails the USB check."""
    return any(sev in ("warn", "error") for _, sev in issues)


def tell(root, expect=()):
    facts = portcheck.collect(portcheck.Tree(root))
    return portcheck.judge(facts, portcheck.parse_expect(expect, facts))["exit"]


def run(root, expect):
    control, narrow = usb_issues(CONTROL, root), usb_issues(NARROW, root)
    return {"control": 1 if alarm(control) else 0, "narrow": 1 if alarm(narrow) else 3 if narrow else 0,
            "reader": tell(root), "reader_told": tell(root, expect)}


def compare():
    rows = []
    with tempfile.TemporaryDirectory(dir=HERE, prefix=".test-") as tmp:
        for i, (name, tree, expect, works) in enumerate(fixture.CASES):
            root = fixture.build(Path(tmp) / str(i), **tree)
            rows.append({"case": name, "works": works, "expect": expect, **run(root, expect)})
    out = {}
    for tool in ("control", "narrow", "reader", "reader_told"):
        good, bad = ([r[tool] for r in rows if r["works"] is w] for w in (True, False))
        out[tool] = {"faults": len(bad), "reported": bad.count(1), "flagged_unclear": bad.count(3), "missed": bad.count(0),
                     "working": len(good), "false_alarms": good.count(1), "asked_about_working": good.count(3)}
    return {"note": "Made-up trees. These count states, not how often they happen.", "totals": out, "cases": rows}


if __name__ == "__main__":
    result = compare()
    if sys.argv[1:2] == ["--write"]:
        Path(sys.argv[2]).write_text(json.dumps(result, indent=1) + "\n")
    for r in result["cases"]:
        print(f"{'works' if r['works'] else 'FAULT'}  {r['control']} {r['narrow']} {r['reader']} {r['reader_told']}  {r['case']}")
    for k, v in result["totals"].items():
        print(k, v)
