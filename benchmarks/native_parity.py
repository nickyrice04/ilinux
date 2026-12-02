#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Key metrics of a native parity run, and the macOS-to-Linux comparison.

A run directory holds the JSON lines the matched set writes (cpu.jsonl, mem.jsonl, gpu-gl.jsonl,
power.jsonl), from benchmarks/macos/run_native_parity.sh on macOS or ilinux-baseline on the
J716c. Stdlib only: the same file runs on macOS and inside the Linux session.

  native_parity.py MACOS_RUN [LINUX_RUN]     print the metrics, or the comparison
  native_parity.py --reference MACOS_RUN     print the metrics as JSON (the session's reference)
"""
import json
from pathlib import Path
import sys

# Parity is linux/macos for higher-is-better metrics and macos/linux for these.
LOWER_IS_BETTER = ("pingpong", "syscall", "latency")
# The rows a summary shows first, in this order.
HEADLINE = ("cpu freq 1t", "cpu fma 1t", "cpu intmix 1t", "cpu sgemm 1t", "cpu fma 18t", "cpu intmix 18t",
            "cpu sgemm 18t", "cpu syscall_getppid", "mem stream_triad 1t", "mem stream_triad 18t",
            "mem latency 2048MiB", "gl alu", "gl fill_blend", "power idle W", "power fma 1t W", "power fma 18t W")
# Power phases, the same on both systems: label -> metric. Each lasts 60 s; the mean of its last
# 25 s is reported, because macOS's battery-controller telemetry refreshes only every ~26 s.
POWER_PHASES = {"idle-60s": "power idle W", "fma-1t-60s": "power fma 1t W", "fma-18t-60s": "power fma 18t W"}
POWER_TAIL_S = 25


def lines(path):
    if not path.is_file():
        return []
    rows = []
    for raw in path.read_text(errors="replace").splitlines():
        raw = raw.strip()
        if raw.startswith("{"):
            try:
                rows.append(json.loads(raw))
            except json.JSONDecodeError:
                pass
    return rows


def metrics(run):
    """{name: (value, unit)} for one run directory."""
    run = Path(run)
    found = {}
    for row in lines(run / "cpu.jsonl"):
        if "aggregate_median" in row:
            found[f"cpu {row['kernel']} {row.get('threads', 1)}t"] = (row["aggregate_median"], row["unit"])
        elif "median" in row and "kernel" in row:  # ping-pong and system call: one figure, no threads
            found[f"cpu {row['kernel']}"] = (row["median"], row["unit"])
    largest = None
    for row in lines(run / "mem.jsonl"):
        test = row.get("test", "")
        if test.startswith("stream_"):
            found[f"mem {test} {row['threads']}t"] = (row["median"], row["unit"])
        elif test == "latency_random_chase" and not row.get("dit"):
            if largest is None or row.get("size_KiB", 0) > largest.get("size_KiB", 0):
                largest = row
    if largest:
        found[f"mem latency {largest['size_KiB'] // 1024}MiB"] = (largest["best"], largest["unit"])
    for row in lines(run / "gpu-gl.jsonl"):
        if row.get("bench") == "glbench":
            found[f"gl {row['test']}"] = (row["value"], row["unit"])
        elif row.get("bench") == "glbench-info":
            found["gl renderer"] = (row.get("renderer", "?"), "")
    samples = {}
    for row in lines(run / "power.jsonl"):
        if row.get("label") in POWER_PHASES and isinstance(row.get("system_mw"), (int, float)):
            samples.setdefault(row["label"], []).append((row["t"], row["system_mw"]))
    for label, values in samples.items():
        end = max(t for t, _ in values)
        tail = [mw for t, mw in values if t > end - POWER_TAIL_S] or [mw for _, mw in values]
        found[POWER_PHASES[label]] = (round(sum(tail) / len(tail) / 1000, 2), "W")
    return found


def parity(name, mac, linux):
    if not isinstance(mac, (int, float)) or not isinstance(linux, (int, float)) or not mac or not linux:
        return None
    if name.startswith("power"):
        return None  # power is reported side by side, not as a parity score
    lower = any(word in name for word in LOWER_IS_BETTER)
    return 100.0 * (mac / linux if lower else linux / mac)


def table(mac, linux=None):
    """Every metric of one run, or each Linux result beside macOS's (headline rows first)."""
    shown = mac if linux is None else linux
    names = [n for n in HEADLINE if n in shown]
    names += sorted(n for n in shown if n not in names and n != "gl renderer")
    out = []
    for name in names:
        m = mac.get(name, (None, ""))
        if linux is None:
            out.append(f"{name:24} {m[0]!s:>10} {m[1]}")
            continue
        l = linux.get(name, (None, ""))
        score = parity(name, m[0], l[0])
        out.append(f"{name:24} macOS {m[0]!s:>9}  Linux {l[0]!s:>9} {l[1] or m[1]:8} "
                   + (f"{score:5.0f}%" if score is not None else ""))
    if linux and "gl renderer" in linux:
        out.append("Linux GL renderer: " + str(linux["gl renderer"][0]))
    return "\n".join(out)


def main(argv):
    if len(argv) == 3 and argv[1] == "--reference":
        print(json.dumps({k: list(v) for k, v in metrics(argv[2]).items()}, indent=1, sort_keys=True))
        return 0
    if len(argv) not in (2, 3):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    mac = metrics(argv[1])
    print(table(mac, metrics(argv[2]) if len(argv) == 3 else None))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
