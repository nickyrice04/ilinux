#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Per-phase summary of an SMC log: SoC hotspot, fans, system power and FMA throughput.

Reads the run directory that benchmarks/macos/run_thermal_reference.sh (macOS) or
ilinux-thermal-qual (the J716c session, which installs this file next to its benchmarks) writes:
smc.jsonl, one JSON line a second with label, t, TCMb (C), F0Ac/F1Ac (RPM) and PSTR (W), and
runs.jsonl with the cpubench results. When cpubench ran with -p, runs.jsonl also holds its
per-second "cpu-rate" rows; the summary then gives each load's rate over its first 10 s, its last
minute and its lowest second, counting only seconds in which every thread was still working.

  thermal_summary.py RUN_DIR                       print the summary
  thermal_summary.py --reference RUN_DIR           print it as JSON (the session's macOS reference)
  thermal_summary.py RUN_DIR --against REF.json    print it beside a reference
"""
from itertools import groupby
import json
from pathlib import Path
import sys


def rows(path):
    if not Path(path).is_file():
        return []
    found = []
    for line in Path(path).read_text().splitlines():
        if line.startswith("{"):
            try:
                found.append(json.loads(line))
            except ValueError:
                pass
    return found


def phases(run):
    samples = rows(Path(run) / "smc.jsonl")
    found = {}
    for label, group in groupby(samples, key=lambda r: r["label"]):
        group = list(group)
        start = group[0]["t"]
        temps = [r["TCMb"] for r in group if isinstance(r.get("TCMb"), (int, float))]
        fans = [(r["t"] - start, max(r.get("F0Ac") or 0, r.get("F1Ac") or 0)) for r in group]
        power = [r["PSTR"] for r in group[-25:] if isinstance(r.get("PSTR"), (int, float))]
        spinning = [s for s, rpm in fans if rpm > 0]
        found[label] = {
            "seconds": round(group[-1]["t"] - start),
            "hotspot_max_c": round(max(temps), 1) if temps else None,
            "hotspot_last60_c": round(sum(temps[-60:]) / len(temps[-60:]), 1) if temps else None,
            "fans_max_rpm": round(max(rpm for _, rpm in fans)) if fans else None,
            "fans_start_s": round(spinning[0]) if spinning else None,
            "power_last25_w": round(sum(power) / len(power), 2) if power else None,
        }
    # FMA throughput per load: labelled rows (the J716c tool), else the macOS runner's rows in
    # the order its loads ran.
    runs = rows(Path(run) / "runs.jsonl")
    results = [r for r in runs if r.get("bench") == "cpu"]
    loads = [label for label in found if label.startswith("fma-")]
    for index, result in enumerate(results):
        label = result.get("label") or (loads[index] if index < len(loads) else None)
        if label in found and isinstance(result.get("aggregate_median"), (int, float)):
            found[label]["gflops"] = result["aggregate_median"]
    for label, rates in rate_profiles(runs).items():
        if label in found:
            found[label].update(rates)
    return found


def rate_profiles(runs):
    """Per label: mean rate over the first 10 s and the last 60 s, and the lowest second, from
    cpubench -p rows taken while every thread still worked (threads_done 0)."""
    by_label = {}
    for r in runs:
        if (r.get("bench") == "cpu-rate" and r.get("label") and not r.get("threads_done")
                and isinstance(r.get("rate"), (int, float)) and isinstance(r.get("t"), (int, float))):
            by_label.setdefault(r["label"], []).append(r)
    profiles = {}
    for label, samples in by_label.items():
        samples.sort(key=lambda r: r["t"])
        first = [r["rate"] for r in samples if r["t"] <= 10.5]
        last = [r["rate"] for r in samples[-60:]]
        profiles[label] = {
            "rate_first10_gflops": round(sum(first) / len(first), 1) if first else None,
            "rate_last60_gflops": round(sum(last) / len(last), 1),
            "rate_min_gflops": round(min(r["rate"] for r in samples), 1),
            "rate_seconds": len(samples),
        }
    return profiles


def line(label, s):
    text = (f"{label:16} {s['seconds']:4d} s  hotspot max {s['hotspot_max_c']} C, last minute "
            f"{s['hotspot_last60_c']} C; fans max {s['fans_max_rpm']} RPM"
            + (f" from {s['fans_start_s']} s" if s.get("fans_start_s") is not None else "")
            + f"; power {s['power_last25_w']} W")
    if s.get("gflops") is not None:
        text += f"; {s['gflops']:.1f} GFLOP/s"
    if s.get("rate_last60_gflops") is not None:
        text += (f" (each second: first 10 s {s['rate_first10_gflops']}, last minute "
                 f"{s['rate_last60_gflops']}, lowest {s['rate_min_gflops']})")
    return text


def compare(found, reference):
    """The summary, with the reference's phase of the same label under each line."""
    lines = []
    for label, s in found.items():
        lines.append(line(label, s))
        ref = reference.get(label)
        if ref:
            lines.append(" " * 17 + "macOS: " + line("", ref).strip())
    return "\n".join(lines)


def main(argv):
    if len(argv) == 3 and argv[1] == "--reference":
        print(json.dumps(phases(argv[2]), indent=1))
        return 0
    if len(argv) == 4 and argv[2] == "--against":
        print(compare(phases(argv[1]), json.loads(Path(argv[3]).read_text())))
        return 0
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    print(compare(phases(argv[1]), {}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
