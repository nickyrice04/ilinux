#!/usr/bin/env python3
"""Offline replay of panel flip stamps on build 58 and of the browser clock fed by them.

Archived inputs: CPU wake delays (qos/confirm.json) and frame records (graphics/runs).
Everything else is a stated assumption. Nothing here touches a display, GPU or process.
"""
import csv, json, math, random, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
T = 1e6 / 120          # panel period, us
TICK = T / 2           # 240 Hz tick, dcp-refresh.h
POLICIES = ("stock", "receive", "receive_plain", "filtered")
RUNS = {
    "native_offscreen": "pace-sysnative-none-20261221-090826",
    "native_weston": "pace-sysnative-wayland-20261221-090812",
    "zink_offscreen": "pace-syszink-none-20261221-090819",
    "zink_weston": "pace-syszink-wayland-20261221-090805",
}


def correction(now, start):
    """dcp_crtc_send_page_flip_event(), us. start None is KTIME_MIN."""
    if start is None:
        return now
    delta = now - start
    if delta <= 500:
        return now
    if delta >= 2500:
        return now - 1000
    return now - (delta - 500) / 2


def shown_at(arrive, previous):
    """First 240 Hz tick after arrival, at least one 120 Hz period after the last."""
    tick = math.ceil(round(arrive / TICK, 6))
    return max(tick, round(previous / TICK) + 2) * TICK


def snapped(now, base, interval):
    """TimeTicks::SnappedToNextTick() and the 500 us rule in PostNextTickTask()."""
    tick = base + math.ceil(round((now - base) / interval, 9)) * interval
    if tick <= now:
        tick += interval
    return tick + interval if now + 500 >= tick else tick


def pct(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, int(len(values) * q))]


def frames(work, delays, seed, count=6000, offset=300, irq=20, ack=100, pause=0):
    """One animation. work(rng) is flip event to buffer ready, us. pause: rest every 240 frames."""
    rng = random.Random(seed)
    prev, event, out = 0.0, 0.0, []
    for k in range(count):
        ready = event + work(rng) + (pause if k % 240 == 239 else 0)
        shown = shown_at(ready, prev)
        rx = shown + offset + rng.uniform(0, irq)
        run = rx + rng.choice(delays)
        out.append((ready + ack, shown, rx, run))
        prev, event = shown, run
    return out


def stamps(trace, policy, ppm=0):
    """ppm: how far the filter's idea of the panel period is off."""
    out, last = [], None
    for start, _, rx, run in trace:
        if policy == "stock":
            value = correction(run, start)
        elif policy == "receive":
            value = correction(rx, start)
        elif policy == "receive_plain":
            value = rx
        elif policy == "filtered":
            if last is None:
                value = rx
            else:
                guess = last + max(2, round((rx - last) / TICK)) * TICK * (1 + ppm / 1e6)
                value = guess + (rx - guess) / 8
        else:
            raise ValueError(policy)
        out.append(value)
        last = value
    return out


def browser(trace, values):
    """Browser begin-frame times when each stamp arrives with its event."""
    ticks, i, base = [], 0, values[0]
    now = trace[0][3]
    end = trace[-1][3]
    while now < end:
        while i + 1 < len(trace) and trace[i + 1][3] <= now:
            i += 1
            base = values[i]
        now = snapped(now, base, T)
        ticks.append(now)
    return ticks


def score(trace, policy, ppm=0):
    values = stamps(trace, policy, ppm)
    error = [v - f[1] for v, f in zip(values, trace)]
    middle = pct(error, .5)
    error = [abs(e - middle) for e in error]
    ticks = browser(trace, values)
    step = [b - a for a, b in zip(ticks, ticks[1:])]
    # A half-period move is the panel's own. What is left is clock noise.
    noise = [abs(s - round(s / TICK) * TICK) for s in step]
    return {
        "stamp_error_p99_us": round(pct(error, .99)),
        "stamp_error_max_us": round(max(error)),
        "stamps_off_250us_pct": round(100 * sum(e > 250 for e in error) / len(error), 2),
        "browser_step_noise_p99_us": round(pct(noise, .99)),
        "browser_step_noise_max_us": round(max(noise)),
    }


def wakes(arm):
    data = json.loads((ROOT / "summit/system/qos/confirm.json").read_text())
    return [w for b in data["blocks"] for a in b["arms"] if a["arm"] == arm for w in a["wake"]]


def archived():
    out = {}
    for name, run in RUNS.items():
        with open(ROOT / "summit/graphics/runs" / run / "frames.csv", newline="") as f:
            rows = [r for r in csv.DictReader(f)][30:]
        cpu = [(int(r["submit_ns"]) - int(r["start_ns"])) / 1e6 for r in rows]
        gpu = [int(r["gpu_ns"]) / 1e6 for r in rows]
        plain = [i for i, r in enumerate(rows) if r["event"] == "none"]
        late = [i for i in range(len(rows)) if max(cpu[i], gpu[i]) > T / 1000]
        item = {
            "frames": len(rows), "plain_frames": len(plain),
            "cpu_over_period": sum(c > T / 1000 for c in cpu),
            "gpu_over_period": sum(g > T / 1000 for g in gpu),
            "over_period_events": sorted(rows[i]["event"] for i in late),
            "cpu_max_ms": round(max(cpu), 2), "gpu_max_ms": round(max(gpu), 2),
            "plain_cpu_max_ms": round(max(cpu[i] for i in plain), 2),
            "plain_gpu_max_ms": round(max(gpu[i] for i in plain), 2),
        }
        if "offscreen" in name:
            done = [(int(r["done_ns"]) - int(r["start_ns"])) / 1e6 for r in rows]
            item["done_over_period"] = sorted(
                rows[i]["event"] for i in range(len(rows)) if done[i] > T / 1000)
            item["plain_done_max_ms"] = round(max(done[i] for i in plain), 2)
        out[name] = item
    return out


def scenarios():
    quiet, busy = [0], wakes("B")
    light = lambda r: r.uniform(1200, 1800)
    late = lambda r: r.uniform(4000, 7900)
    over = lambda r: r.uniform(4000, 9500)
    return {
        "light_quiet": (light, quiet), "light_cpu_busy": (light, busy),
        "gpu_late_quiet": (late, quiet), "gpu_late_cpu_busy": (late, busy),
        "gpu_over_cpu_busy": (over, busy),
    }


def build():
    out = {"archived_frames": archived(), "archived_wakes": {}, "replay": {}, "sensitivity": {}}
    for arm in "BRST":
        w = wakes(arm)
        out["archived_wakes"][arm] = {"n": len(w), "p50_us": pct(w, .5), "p99_us": pct(w, .99),
                                      "max_us": max(w), "over_500us": sum(x > 500 for x in w),
                                      "over_period": sum(x > T for x in w)}
    for name, (work, delays) in scenarios().items():
        trace = frames(work, delays, 58)
        gaps = [b[1] - a[1] for a, b in zip(trace, trace[1:])]
        out["replay"][name] = {
            "panel_late_pct": round(100 * sum(g > T + 1 for g in gaps) / len(gaps), 1),
            **{p: score(trace, p) for p in POLICIES}}
    work, delays = scenarios()["gpu_late_cpu_busy"]
    for offset in (0, 300, 1000, 2000):
        for irq in (5, 20, 100):
            trace = frames(work, delays, 59, 3000, offset, irq)
            out["sensitivity"][f"offset{offset}_irq{irq}"] = {
                p: score(trace, p)["stamp_error_p99_us"] for p in POLICIES}
    trace = frames(work, delays, 60, 6000, pause=1e6)
    out["rests_and_1000ppm"] = {p: score(trace, p, 1000) for p in ("receive_plain", "filtered")}
    return out


if __name__ == "__main__":
    json.dump(build(), sys.stdout, indent=1)
    print()
