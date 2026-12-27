"""How sensitive are selected matched comparisons to pre-launch desktop activity?

Always show the original result. There is no exclusion or power correction.
These are descriptive checks on the same blocks, not independent replications.
"""
import argparse
import json
from pathlib import Path
from statistics import median
import sys

# short name, first condition, second condition, principal performance measure
PAIRS = {
    "higher limit": ("fixed-caps", "equal", "work", "s"),
    "different arithmetic code": ("fixed-source", "equal", "unrolled", "s"),
    "Blender": ("render-policy", "stock", "base", "s"),
    "Blender higher limit": ("render-policy", "base", "work", "s"),
    "Godot": ("game-policy", "stock", "base", "s"),
    "Godot hint": ("game-policy", "base", "local", "s"),
    "background launcher policy": ("share-classes", "normal", "gentle", "rate"),
    "cache cold": ("cache-cons", "plain-12", "coldpp-12", "s"),
    "cache warm": ("cache-cons", "plain-12", "warmpp-12", "s"),
    "two builds": ("project-use", "off", "auto", "s"),
    "D3D12": ("d3d-cadence", "serial", "packed", "p99_ms"),
    "OpenGL draws": ("surface-draws", "default", "zink", "rate"),
    "OpenGL uploads": ("surface-upload", "default", "zink", "rate"),
    "OpenGL readbacks": ("surface-readback", "default", "zink", "rate"),
    "OpenGL fill": ("surface-fill", "default", "zink", "rate"),
    "unpaced GNU": ("omp-local", "gcc-default", "gcc-t15", "s"),
    "paced GNU": ("omp-paced", "gcc-default", "gcc-t15", "p99_ms"),
    "bound GNU": ("omp-pin-stream", "gcc-default", "gcc-bind", "s"),
    "bound GNU paced": ("omp-pin-ticks", "gcc-default", "gcc-bind", "p99_ms"),
    "bound ImageMagick": ("desk-bind", "default", "bind", "s"),
    "bound OCR": ("text-bind", "default", "bind", "s"),
    "CPU inference": ("ai-wait", "free/normal/18", "free/normal/15", "s"),
    "long prompt": ("ai-stalls", "t18-default", "t15-default", "s"),
    "long generation": ("ai-bound", "t18-default", "t15-default", "s"),
    "combined vs original": ("fixed-combined", "equal", "work-opt", "s"),
    "combined vs same code": ("fixed-combined", "unrolled", "work-opt", "s"),
}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def summarize(pairs, keys):
    """Rank by the busier launch in each pair, then by the original index."""
    n = len(pairs)
    need(n >= 2, "repeat required")
    ranks = {}
    for key in ("idle_busy", "base_W"):
        maxima = [max(a[key], z[key]) for a, z in pairs]
        ranks[key] = sorted(range(n), key=lambda i: (maxima[i], i))[:(n+1)//2]
    changes = {}
    for key in keys:
        need(all(a[key] > 0 and z[key] > 0 for a, z in pairs), "nonpositive comparison")
        delta = [100 * (z[key] / a[key] - 1) for a, z in pairs]
        leave_one = [median(delta[:i] + delta[i+1:]) for i in range(n)]
        changes[key] = dict(
            all=median(delta),
            quieter=median(delta[i] for i in ranks["idle_busy"]),
            lower_power=median(delta[i] for i in ranks["base_W"]),
            leave_one_range=[min(leave_one), max(leave_one)],
            lower=sum(x < 0 for x in delta),
            paired=delta,
        )
    return dict(n=n, selected=ranks, changes=changes)


def describe(path, base, candidate, key):
    from gains import compare
    from gains.compare import b

    head = b.read(path / "report.json")
    need(head["receipt"] == b.read(path / "complete"), "receipt mismatch")
    ref = compare.paired(head, base)
    groups = [{} for _ in head["order"]]
    for item in head["cases"]:
        groups[item["i"]][item["label"]] = item["stats"]
    pairs = [(group[base], group[candidate]) for group in groups]
    summary = summarize(pairs, dict.fromkeys((key, "s", "J", "equal_J")))
    for name, stats in summary["changes"].items():
        need(stats["all"] == ref["differences"][candidate][name]["pct"]["med"],
             "paired comparison mismatch")
    return dict(folder=path.name, sha256=b.sha(path / "report.json"), base=base,
                candidate=candidate, metric=key, window=head["window"], **summary)


def collect():
    from gains import compare
    from gains.compare import b

    audit = b.read(b.RUNS / "audit.json")
    result = {}
    for name, (short, base, candidate, key) in PAIRS.items():
        entry = describe(compare.path(short), base, candidate, key)
        need(entry["sha256"] == audit["runs"][entry["folder"]]["report"], "audit mismatch")
        result[name] = entry
    return result


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from gains.compare import b

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    result = collect()
    path = b.RUNS / "sensitivity.json"
    if args.save:
        b.write(path, result)
    elif path.exists():
        need(json.loads(path.read_text()) == result, "changed comparisons")
    print("Study | performance and equal-time energy paired % | original, quieter, lower power, leave-one-out range")
    for name, entry in result.items():
        values = []
        for field in (entry["metric"], "equal_J"):
            r = entry["changes"][field]
            values.append("{} {:+.1f} {:+.1f} {:+.1f} [{:+.1f},{:+.1f}]".format(
                field, r["all"], r["quieter"], r["lower_power"], *r["leave_one_range"]))
        print(name, entry["n"], *values, sep=" | ")
