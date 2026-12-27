#!/usr/bin/env python3
"""Sample the graphics worker, timer, GPU mailbox and clocks without opening the GPU."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import stat
import statistics
import sys
import time

SUMMIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SUMMIT / "qwen4"))
import event_cost  # Only the existing read-only /proc accounting functions.

SYS = Path("/sys")
PROC = Path("/proc")
CPU = SYS / "devices/system/cpu"
POWER = SYS / "class/power_supply"
ENGINES = ("vertex", "fragment", "compute")
NEW_ENGINES = ("tiling", "render", "compute")


def client_counters(lines):
    """Return canonical vertex, fragment, compute times for either M5 driver."""
    fields = {}
    for line in lines:
        key, _, value = line.partition(":")
        if key in fields and (key.startswith("drm-engine-") or key == "drm-client-id"):
            raise ValueError("duplicate DRM counter")
        fields[key] = value.strip()
    driver = fields.get("drm-driver")
    if driver not in ("aurora", "aurora-agx", "drm_aurora", "asahi"):
        return None
    names = NEW_ENGINES if driver == "aurora-agx" else ENGINES
    times = []
    for engine in names:
        value, unit = fields["drm-engine-" + engine].split()
        if unit != "ns" or not value.isdecimal():
            raise ValueError("invalid engine time")
        times.append(int(value))
    return int(fields["drm-client-id"]), tuple(times)


def client_totals():
    """Do not retain process names or paths. Deduplicate shared DRM descriptions."""
    rows = {}
    for p in PROC.iterdir():
        if not p.name.isdecimal():
            continue
        try:
            if p.stat().st_uid != os.getuid():
                continue
            for fd in (p / "fd").iterdir():
                try:
                    meta = fd.stat()
                    if not stat.S_ISCHR(meta.st_mode) or os.major(meta.st_rdev) != 226:
                        continue
                    lines = (p / "fdinfo" / fd.name).read_text().splitlines()
                    record = client_counters(lines)
                    if record is not None:
                        rows[record[0]] = record[1]
                except (KeyError, IndexError, OSError, ValueError):
                    continue
        except OSError:
            continue
    return rows


def interrupts(data):
    lines = data.splitlines()
    count = len(lines[0].split())
    result = {}
    for name in ("arch_timer", "2302600000.mailbox-recv"):
        matches = [line for line in lines if line.rstrip().endswith(" " + name)]
        if len(matches) == 1:
            result[name] = sum(int(x) for x in matches[0].split(":", 1)[1].split()[:count])
    return result


def snapshot(path, token, stats):
    clients = client_totals()
    freq = {d.name: dict(tuple(map(int, line.split())) for line in
                         (d / "stats/time_in_state").read_text().splitlines())
            for d in (CPU / "cpufreq").glob("policy*") if (d / "stats/time_in_state").is_file()}
    switches = int(next(x.split()[1] for x in (path / "status").read_text().splitlines()
                        if x.startswith("voluntary_ctxt_switches:")))
    irq = interrupts((PROC / "interrupts").read_text())
    ticks = list(map(int, (PROC / "stat").read_text().splitlines()[0].split()[1:9]))
    return dict(clients=clients, freq=freq, switches=switches, irq=irq, ticks=ticks,
                worker=event_cost.sample(path, token, stats))


def summary(first, last):
    measurement = event_cost.measure(first["worker"], last["worker"])
    elapsed = last["worker"]["t"] - first["worker"]["t"]
    measurement["voluntary_per_s"] = round((last["switches"] - first["switches"]) / elapsed, 2)
    measurement["interrupts_per_s"] = {name: round((last["irq"][name] - value) / elapsed, 2)
                                        for name, value in first["irq"].items() if name in last["irq"]}
    a, b = first["clients"], last["clients"]
    keys = a.keys() & b.keys()
    delta = [[b[k][i] - a[k][i] for i in range(len(ENGINES))] for k in keys]
    measurement["common_drm_clients"] = len(keys)
    measurement["client_set_changed"] = a.keys() != b.keys()
    measurement["visible_engine_ms_per_s"] = None
    if delta and min(map(min, delta)) >= 0:
        measurement["visible_engine_ms_per_s"] = {
            e: round(sum(d[i] for d in delta) / 1e6 / elapsed, 4) for i, e in enumerate(ENGINES)}
    ticks = [y - x for x, y in zip(first["ticks"], last["ticks"])]
    measurement["all_cpus_busy_ms_per_s"] = round(
        (sum(ticks) - ticks[3] - ticks[4]) * 1000 / os.sysconf("SC_CLK_TCK") / elapsed, 2)
    clocks = {}
    for policy, states in first["freq"].items():
        if states and states.keys() == last["freq"].get(policy, {}).keys():
            diffs = {rate: last["freq"][policy][rate] - count for rate, count in states.items()}
            if min(diffs.values()) >= 0 and sum(diffs.values()):
                clocks[policy] = dict(max_khz=max(diffs),
                                      time_at_max_pct=round(100 * diffs[max(diffs)] / sum(diffs.values()), 2))
    measurement["cpufreq"] = clocks
    return measurement


def conditions():
    return (int((POWER / "macsmc-ac/online").read_text()),
            int((SYS / "class/backlight/apple-panel-bl/actual_brightness").read_text()),
            int((SYS / "class/leds/kbd_backlight/brightness").read_text()))


def observe(seconds):
    path, token = event_cost.find_worker()
    stats = next((d / "device/agx_stats" for d in (SYS / "class/drm").glob("renderD*")
                  if (d / "device/agx_stats").is_file()), None)
    if not stats:
        raise RuntimeError("no readable graphics statistics")
    fixed = conditions()
    start = snapshot(path, token, stats)
    power = []
    for i in range(seconds):
        time.sleep(max(0, start["worker"]["t"] + i + 1 - time.monotonic()))
        if conditions() != fixed:
            raise ValueError("power source or backlight changed")
        supply = "macsmc-ac" if fixed[0] else "macsmc-battery"
        power.append(abs(int((POWER / supply / "power_now").read_text())) / 1e6)
    end = snapshot(path, token, stats)
    return dict(kernel=os.uname().release, thread=token[2], ac=bool(fixed[0]),
                screen=fixed[1], keyboard=fixed[2], median_supply_w=round(statistics.median(power), 3),
                measurement=summary(start, end))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, choices=range(1, 121), metavar="1..120", default=30)
    with (SUMMIT / "rollout/lab.lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        print(json.dumps(observe(parser.parse_args().seconds), indent=2))
