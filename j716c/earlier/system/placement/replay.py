#!/usr/bin/python3 -IBS
# SPDX-License-Identifier: MIT
"""Recompute the measured side of the comparison from saved runs. Reads only."""
import json
import math
from pathlib import Path
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[3]


def lines(path):
    return [json.loads(line) for line in path.open()]


def compile_study(name):
    folder = ROOT / "summit/logs" / name
    rows, meter = lines(folder / "rows.jsonl"), lines(folder / "meter.jsonl")
    out = dict(jobs=rows[0]["output"]["threads"])
    for mode, label in (("A", "all"), ("B", "0-11")):
        runs = [r for r in rows if r["mode"] == mode]
        checks = [c for r in runs for c in r["output"]["foreground"]["checks"]]
        live = [m for r in runs for m in meter if r["start"] <= m["t"] <= r["end"]]
        out[label] = dict(
            build_s=round(st.mean(r["s"] for r in runs), 2),
            check_ms=round(1000 * st.mean(c["seconds"] for c in checks), 1),
            check_cpu_ms=round(1000 * st.mean(c["cpu"] for c in checks), 1),
            check_wait_ms=round(1000 * st.mean(c["seconds"] - c["cpu"] for c in checks), 1),
            cluster_MHz=[round(st.mean(m["cur"][i] for m in live)) for i in range(3)])
    return out


def light_probe():
    """120 Hz probe, stock CPU limits. Work time excludes the wait to start."""
    out = {}
    for path in sorted((ROOT / "background/run.e3r4h48s").glob("[0-9]-*.json")):
        mode = path.stem.split("-")[1]
        out.setdefault(mode, []).append([((s - due) / 1e6, (e - s) / 1e6)
                                         for due, s, e, _ in json.loads(path.read_text())["probes_ns"]])

    def p95(values):
        return sorted(values)[math.ceil(.95 * len(values)) - 1]
    return {mode: dict(wait_p95_ms=round(st.mean(p95([w for w, _ in run]) for run in runs), 3),
                       work_p95_ms=round(st.mean(p95([x for _, x in run]) for run in runs), 3),
                       work_over_1500us_pct=round(100 * st.mean(st.mean(x > 1.5 for _, x in run) for run in runs), 1))
            for mode, runs in out.items()}


def scopes(name, labels):
    report = json.loads((ROOT / "gains/runs" / name / "report.json").read_text())
    base = report["base"]
    out = {}
    for label in labels:
        runs = [c for c in report["cases"] if c["label"] == label]
        refs = [c for c in report["cases"] if c["label"] == base]
        row = {k: round(st.median(c["stats"][k] for c in runs), 2) for k in ("rate", "p99_ms", "bg_s", "equal_J")}
        row["launches"] = len(runs)
        if label != base:
            row["paired_rate_pct"] = [round(100 * (a["stats"]["rate"] / b["stats"]["rate"] - 1), 1)
                                      for a, b in zip(runs, refs, strict=True)]
        out[label] = row
    return out


if __name__ == "__main__":
    json.dump(dict(
        compile=[compile_study(n) for n in ("place-1ophpgi9", "place-lcocq4cx")],
        light_probe=light_probe(),
        separate_scopes=scopes("share-classes-hmz60y7b", ("normal", "nice", "gentle", "idlejob")),
        first_series=scopes("share-loaded-zbk1jffj", ("normal", "low", "gentle", "spare"))), sys.stdout, indent=1)
    print()
