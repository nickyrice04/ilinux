# SPDX-License-Identifier: MIT
"""Time, processor time and whole-laptop power of the blur model, one arm after another in both orders.

cost.py OUT.json [--rate 30] [--seconds 13] [--passes 3] [--arms rest,engine,gpu,cpu,cpu-ort]    --rate 0: as fast as it goes
Power is the laptop's own "Total System Power" sensor. It refreshes about once a second and runs about 1.25 s behind, so the
first 4.5 s of every phase are left out (that also covers the two seconds until an unused engine is off).
"""
import argparse
import json
import statistics as st
import subprocess
import time
from pathlib import Path

import numpy as np

import arms
import pictures

HW = next(p for p in Path("/sys/class/hwmon").glob("hwmon*") if (p / "name").read_text().strip() == "macsmc_hwmon")
SETTLE = 4.5



def meter(label):
    p = next(p for p in HW.glob("power*_label") if p.read_text().strip() == label)
    return p.with_name(p.name.replace("_label", "_input"))


METERS = {"system": meter("Total System Power"), "heatpipe": meter("Heatpipe Power")}


def busy():
    """Processor seconds used by the whole laptop so far."""
    f = [int(x) for x in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:9]]
    return (sum(f) - f[3] - f[4]) / 100


def phase(name, arm, xs, rate, seconds):
    times, power, masks, n = [], [], {}, 0
    keys = list(xs)
    begin = time.perf_counter()
    mark = None
    next_read = 0.0
    while (now := time.perf_counter() - begin) < seconds:
        if mark is None and now >= SETTLE:
            mark = (now, time.process_time(), busy(), n)
        if now >= next_read:
            power.append((round(now, 3), *(int(p.read_text()) / 1e6 for p in METERS.values())))
            next_read += 0.25
        key = keys[n % len(keys)]
        start = time.perf_counter()
        out = arm.run(xs[key])
        times.append(1e3 * (time.perf_counter() - start))
        masks[key] = out
        n += 1
        if rate:
            wait = begin + n / rate - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
        elif out is None:
            time.sleep(0.03)
    end = (time.perf_counter() - begin, time.process_time(), busy(), n)
    if hasattr(arm, "check"):
        arm.check()
    span, own, everyone, count = (b - a for a, b in zip(mark, end))
    used = [p for p in power if p[0] >= SETTLE]
    changes = [t for (t, w, *_), (_, before, *_) in zip(power[1:], power) if w != before]
    gap = max(b - a for a, b in zip(changes, changes[1:])) if len(changes) > 2 else 99
    late = sorted(times[mark[3]:])
    return {"arm": name, "watts": round(st.mean(p[1] for p in used), 3), "heatpipe_watts": round(st.mean(p[2] for p in used), 3),
            "per_second": round(count / span, 2), "ms_median": round(st.median(late), 3), "ms_p99": round(late[int(.99 * (len(late) - 1))], 3),
            "own_cpu_ms_each": round(1e3 * own / count, 3), "own_cores": round(own / span, 4),
            "other_cores": round((everyone - own) / span, 3), "meter_gap_s": round(gap, 2), "power": power}, masks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--rate", type=float, default=30)
    ap.add_argument("--seconds", type=float, default=13)
    ap.add_argument("--passes", type=int, default=3)
    ap.add_argument("--reverse", action="store_true", help="start with the reversed order")
    ap.add_argument("--beside-call", action="store_true", help="with a 720p, 30 pictures a second video encoder running "
                    "in every phase, as in a call")
    ap.add_argument("--arms", default="rest,engine,gpu,cpu,cpu-ort")
    a = ap.parse_args()
    names = a.arms.split(",")
    xs = pictures.everything()
    made = {n: arms.MAKE[n]() for n in names}
    truth = arms.Ort()
    want = {k: truth.run(x).reshape(256, 256) for k, x in xs.items()}
    for n in names:
        for x in list(xs.values())[:5]:
            made[n].run(x)
    rows, exact, call = [], {}, None
    if a.beside_call:
        call = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "quiet", "-re", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30",
                                 "-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8", "-b:v", "1500k", "-threads", "2",
                                 "-t", "215", "-f", "null", "-"])
    for p in range(a.passes):
        for n in names if (p + a.reverse) % 2 == 0 else names[::-1]:
            row, masks = phase(n, made[n], xs, a.rate, a.seconds)
            rows.append({"pass": p} | row)
            print("  ".join(f"{k} {v}" for k, v in rows[-1].items() if k != "power"), flush=True)
            for k, m in masks.items():
                if m is not None:
                    m = np.asarray(m, np.float32).reshape(256, 256)
                    both, either = np.sum((m > .5) & (want[k] > .5)), np.sum((m > .5) | (want[k] > .5))
                    e = exact.setdefault(n, {}).setdefault(k, {})
                    e["iou"] = min(e.get("iou", 1), float(both / either))
                    e["largest"] = max(e.get("largest", 0), float(np.abs(m - want[k]).max()))
                    e["mean"] = max(e.get("mean", 0), float(np.abs(m - want[k]).mean()))
    if call:
        if call.poll() is not None:
            raise SystemExit("the video encoder ended early")
        call.terminate()
        call.wait()
    Path(a.out).write_text(json.dumps({"when": time.strftime("%Y-%m-%dT%H:%M:%S"), "args": vars(a), "rows": rows, "exact": exact}) + "\n")
    for n, e in exact.items():
        print(f"{n}: against the 32-bit model on {len(e)} photographs: overlap of the masks median {st.median(v['iou'] for v in e.values()):.4f}, "
              f"worst {min(v['iou'] for v in e.values()):.4f}; largest difference {max(v['largest'] for v in e.values()):.3f}, "
              f"mean at most {max(v['mean'] for v in e.values()):.5f}")
    if "engine" in made:
        made["engine"].m.close()


if __name__ == "__main__":
    main()
