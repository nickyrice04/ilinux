"""Cycle length and CPU per cycle of the installed manager, from two saved idle runs. Reads JSON only."""
import json
from pathlib import Path

RUNS = Path(__file__).resolve().parents[3] / "adaptive/runs"
THERMAL = "ilinux-thermald"

if __name__ == "__main__":
    for run in ("idle-1z1k1cnx", "idle-l78pw4sw"):
        cases = json.loads((RUNS / run / "accounting.json").read_text())["cases"]
        used = [(c["after"]["services"][THERMAL]["CPUUsageNSec"] - c["before"]["services"][THERMAL]["CPUUsageNSec"]) / 1e6
                for c in cases]
        spans = [c["after"]["t"] - c["before"]["t"] for c in cases]
        starts, previous = [], None
        with open(RUNS / run / "data.jsonl") as rows:
            for line in rows:
                row = json.loads(line)
                stamp = row["t"] - row["age"]  # when the status file was written, to about 0.1 s
                if previous is None or stamp - previous > 0.5:
                    starts.append(stamp)
                    previous = stamp
        gaps = [b - a for a, b in zip(starts, starts[1:]) if b - a < 1.6]
        period = sum(gaps) / len(gaps)
        rate = sum(used) / sum(spans)
        each = [round(u / s, 2) for u, s in zip(used, spans)]
        print(json.dumps({"run": run, "seconds": round(sum(spans)), "cycle_s": round(period, 4), "cycles": len(gaps),
                          "cpu_ms_per_s": round(rate, 2), "window_range": [min(each), max(each)],
                          "cpu_ms_per_cycle": round(rate * period, 2)}))
