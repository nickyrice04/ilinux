#!/usr/bin/env python3
"""Run the saved and candidate bar samplers together. No changes to the shell."""
from contextlib import ExitStack
import fcntl
import json
from pathlib import Path
import select
import subprocess
import sys
import time

ROLLOUT = Path(__file__).resolve().parents[1] / "rollout"
STATS = ROLLOUT / "stats"
PROGRAMS = {"before": STATS / "saved/before-discovery/eyelinux-stats",
            "after": STATS / "build/eyelinux-stats"}


def sample(proc):
    if not select.select([proc.stdout], [], [], 4)[0]:
        raise TimeoutError("no sample")
    row = json.loads(proc.stdout.readline())
    if not (0 <= row["cpu"] <= 100 and 0 <= row["gpu"] <= 100 and 0 < row["used"] < row["total"]):
        raise ValueError(row)
    return row


def cpu_ns(proc):
    return int(Path(f"/proc/{proc.pid}/schedstat").read_text().split()[0])


def compare(active):
    with ExitStack() as stack:
        processes = {}
        for name, path in PROGRAMS.items():
            p = stack.enter_context(subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE))
            stack.callback(p.stdin.close)
            processes[name] = p
        for p in processes.values():
            sample(p)
        starts = {k: cpu_ns(p) for k, p in processes.items()}
        start = time.monotonic()
        # The new program is already running before a GPU client appears.
        # Limit it to a few seconds of headless drawing with a fixed frame rate.
        if active:
            if (Path("/sys/class/power_supply/macsmc-ac/online").read_text().strip() != "1"):
                raise RuntimeError("connect AC for the drawing test")
            device = stack.enter_context(subprocess.Popen(
                [STATS / "build/headless", "60", "7.1", "0", "0", "1920", "1080", "22"],
                stdout=subprocess.PIPE))
        rows = []
        for _ in range(6 if active else 64):
            values = {k: sample(p) for k, p in processes.items()}
            rows.append({"s": round(time.monotonic() - start, 3),
                         "gpu": {k: r["gpu"] for k, r in values.items()},
                         "cpu_ms": {k: round((cpu_ns(p) - starts[k]) / 1e6, 4)
                                    for k, p in processes.items()}})
        result = {"elapsed_s": rows[-1]["s"], "samples": rows,
                  "ms_per_second": {k: round(t / rows[-1]["s"], 5)
                                    for k, t in rows[-1]["cpu_ms"].items()}}
        if active:
            output, _ = device.communicate(timeout=3)
            if device.returncode:
                raise RuntimeError("headless drawing failed")
            result["drawing"] = json.loads(output)
        return result


if __name__ == "__main__":
    if sys.argv[1:] not in (["idle"], ["drawing"]):
        sys.exit("meter.py idle | drawing")
    with (ROLLOUT / "lab.lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        print(json.dumps(compare(sys.argv[1] == "drawing"), indent=2))
