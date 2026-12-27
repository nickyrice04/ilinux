"""Where one cycle's CPU time goes, and what each candidate removes. Synthetic files only.

    measure.py parts KEYS           each part of a cycle, then whole cycles back to back
    measure.py paced KEYS ROTATION  whole cycles one real second apart, about 26 s

KEYS is the number of SMC temperature channels, which no saved record gives for this Mac.
"""
import json
from pathlib import Path
import statistics
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
import world


def loop(source, temps, others, ticks):
    """CPU per cycle of the whole loop, waits removed."""
    w = world.World(source, temps=temps, others=others, record=False)
    try:
        w.request(2100000)
        w.run(20)
        w.limit = 10**9
        w.space["ey_wake"].close() if w.pipe else None
        start = time.thread_time_ns()
        w.run(ticks)
        return (time.thread_time_ns() - start) / ticks / 1000
    finally:
        w.close()


def phases(source, temps, others, n):
    """CPU per call for each part of an ordinary cool cycle."""
    w = world.World(source, temps=temps, others=others, record=False)
    try:
        w.request(2100000)
        w.run(20)
        s = w.space
        assist = s["FanAssist"]()
        assist.scan()
        cfg = s["config"]()
        paths, sensor = s["policies"](), s["die_sensor"]()
        state = {"t": 1.0, "die_c": 44.0, "cap_khz": 1992000, "requested_khz": 2100000, "fans_rpm": [0, 0],
                 "fan_assist": assist.state(), "events": {"up": 5}, "sensor": str(sensor), "config": cfg}

        def publish():
            tmp = s["STATE"].with_suffix(".tmp")
            tmp.write_text(json.dumps(state) + "\n")
            tmp.replace(s["STATE"])

        parts = {"fans() for the report": s["fans"], "limit check, 3 clusters": lambda: s["apply"](paths, 1992000),
                 "fan assist, 6 reads": lambda: assist.step(44.0, cfg), "settings file": s["config"],
                 "status file": publish, "hotspot": lambda: s["read"](sensor),
                 "request": lambda: s["read"](s["REQUEST"]), "wake switch": s["ey_enabled"]}
        out = {}
        for name, call in parts.items():
            runs = []
            for _ in range(5):
                start = time.thread_time_ns()
                for _ in range(n):
                    call()
                runs.append((time.thread_time_ns() - start) / n / 1000)
            out[name] = round(statistics.median(runs), 1)
        return out
    finally:
        w.close()


def paced(sources, order, temps, others, cycles):
    """CPU per cycle with a real one second wait between cycles, every version interleaved."""
    out = {name: [] for name in order}

    def one(i, name):
        w = world.World(sources[name], temps=temps, others=others, record=False)
        virtual, mark = w.clock.advance, [None]

        def advance(until, watch=False):
            now = time.thread_time_ns()
            if until > w.clock.now:
                if mark[0] is not None:
                    out[name].append((now - mark[0]) / 1000)
                time.sleep(until - w.clock.now)
                mark[0] = time.thread_time_ns()
            return virtual(until, watch)
        try:
            w.request(2100000)
            w.clock.advance = advance
            time.sleep(i / len(order))
            w.run(cycles + 3)
        finally:
            w.close()
    threads = [threading.Thread(target=one, args=item) for item in enumerate(order)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return {name: [round(x) for x in sorted(v[2:])] for name, v in out.items()}


def quartiles(values):
    a, b, c = statistics.quantiles(values, n=4)
    return {"median_us": round(b), "quartiles_us": [round(a), round(c)], "cycles": len(values)}


if __name__ == "__main__":
    sources, kind, temps = build.variants(), sys.argv[1], int(sys.argv[2])
    names = ["base", "listing", "cache", "cache+raw"]
    result = {"temperature_keys": temps, "other_devices": 14}
    if kind == "parts":
        result["us_per_call"] = phases(sources["base"], temps, 14, 20)
        runs = {n: [] for n in names}
        for turn in range(6):
            for n in names if turn % 2 else names[::-1]:
                runs[n].append(loop(sources[n], temps, 14, 40))
        result["us_per_cycle_without_waits"] = {n: round(statistics.median(v)) for n, v in runs.items()}
    else:
        shift = int(sys.argv[3])
        order = names[shift:] + names[:shift]
        result["order"] = order
        result["paced"] = {n: quartiles(v) for n, v in paced(sources, order, temps, 14, 22).items()}
    print(json.dumps(result))
