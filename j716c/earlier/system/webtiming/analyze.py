#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Why did the recorded browser video clips drop frames? Offline analysis of saved results.

  analyze.py BUILD_DIR [--out results.json]

Reads summit/webapps/evidence/*/results.json (never writes there) and replays the frame clock
with the compiled wlroots output code from test/build.sh. Everything under "recorded" was measured
on December 21. Everything under "replay" is a model.
"""
import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay as R                                              # noqa: E402

EVIDENCE = HERE.parent.parent / "webapps/evidence"
PERIOD = 1000 / 30
N = 60                                                          # replayed clips per setting


def route(m):
    s = m.get("surface")
    if not s:
        return "headless"
    comp = m.get("compositor") or "pixman"
    if comp == "gles2" and not str((m.get("class") or {}).get("gpu_compositing")).startswith("enabled"):
        comp = "gles2, browser on CPU"
    hz = "" if m.get("refresh", 60) == 60 else f" {m['refresh']} Hz"
    return f"{'wayland' if s == 'xdg_shell' else 'x11'} {comp}{hz}"


def load():
    clips, raf, decode, inputs = [], [], [], {}
    for f in sorted(EVIDENCE.glob("trial-*/results.json")):
        raw = f.read_bytes()
        inputs[f.parent.name] = hashlib.sha256(raw).hexdigest()
        for m in json.loads(raw)["modes"]:
            where = {"trial": f.parent.name[6:], "mode": m["mode"], "route": route(m)}
            for page, p in m["pages"].items():
                for tag, v in (p.get("metrics") or {}).items():
                    if not isinstance(v, dict):
                        continue
                    if "presentation_interval_ms" in v:
                        clips.append({**where, "page": page, "clip": tag, "seen": v["presented"],
                                      "dropped": v["dropped"], **v["presentation_interval_ms"]})
                    elif tag == "raf_interval_ms":
                        raf.append({**where, "page": page, **v})
                    elif "decode_ms" in v:
                        decode.append({**where, "codec": tag.split()[0], "ms": v["decode_ms"], "frames": v["frames"]})
    return clips, raf, decode, inputs


def mean(xs):
    xs = list(xs)
    return round(sum(xs) / len(xs), 2) if xs else None


def by_route(clips):
    out = {}
    for r in sorted({c["route"] for c in clips}):
        cs = [c for c in clips if c["route"] == r]
        lost = sum(c["n"] * (c["mean"] - PERIOD) for c in cs)
        hitch = sum(c["janks"] * (c["max"] - PERIOD) for c in cs)       # upper bound from the saved max
        out[r] = {"clips": len(cs), "over_two_drops": sum(c["dropped"] > 2 for c in cs),
                  "dropped_per_clip": mean(c["dropped"] for c in cs),
                  "median_ms": mean(c["median"] for c in cs), "mean_ms": mean(c["mean"] for c in cs),
                  "p95_ms": mean(c["p95"] for c in cs), "min_ms": mean(c["min"] for c in cs),
                  "max_ms": mean(c["max"] for c in cs),
                  "time_lost_ms_per_clip": round(lost / len(cs), 1),
                  "share_from_long_hitches_at_most": round(hitch / lost, 3) if lost > 5 * len(cs) else None,
                  "callbacks_missed_per_clip": mean(c["seen"] - 1 - c["n"] for c in cs)}
    return out


def split(clips, key):
    return {k: {"clips": len(cs), "dropped_per_clip": mean(c["dropped"] for c in cs), "median_ms": mean(c["median"] for c in cs)}
            for k in sorted({key(c) for c in clips}) for cs in [[c for c in clips if key(c) == k]]}


def replay_clips(make, n=N, **kw):
    rs = [R.video(make(random.Random(k)), phase=(k % 20) / 20, seed=k, **kw) for k in range(n)]
    s = {f"{k}_ms": mean(r["submit"][k] for r in rs) for k in ("median", "mean", "p95", "min", "max")}
    return {"dropped_per_clip": mean(r["dropped"] for r in rs), "over_two_drops": sum(r["dropped"] > 2 for r in rs), "clips": n, **s}


def replay_raf(make, n=20, **kw):
    out = {}
    for name, kick in (("smooth start", 0.0), ("late first frames", 20.0)):
        rs = [R.animation(make(random.Random(k)), kick=kick, seed=k, **kw) for k in range(n)]
        out[name] = {f"{k}_ms": mean(r[k] for r in rs) for k in ("min", "median", "p95", "mean")}
    return out


def fit(target, make, **kw):
    """Latency and jitter from the middle and upper interval only. Drops are not used."""
    best = None
    for lat in [x / 4 for x in range(1, 19)]:
        for jit in (0.25, 0.5, 1.0):
            r = replay_clips(make, 20, latency=lat, jitter=jit, **kw)
            e = abs(r["median_ms"] - target["median_ms"]) + 0.5 * abs(r["p95_ms"] - target["p95_ms"])
            if best is None or e < best[0]:
                best = (e, lat, jit)
    return {"latency": best[1], "jitter": best[2]}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("build", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    clips, raf, decode, inputs = load()
    routes = by_route(clips)
    gl = [c for c in clips if c["route"] == "wayland gles2"]
    slow = max(decode, key=lambda d: d["ms"] / d["frames"])
    recorded = {
        "by_route": routes,
        "wayland_gles2_by_codec": split(gl, lambda c: c["clip"].split("-")[0]),
        "wayland_gles2_by_source": split(gl, lambda c: c["clip"].split("-")[1]),
        "same_browser_with_and_without_readback": split([c for c in gl if c["trial"] == "20261221T115640Z"], lambda c: c["page"]),
        "wayland_gles2_shortest_interval": {"under_24_ms": sum(c["min"] < 24 for c in gl), "24_to_26_ms": sum(24 <= c["min"] < 26 for c in gl),
                                            "26_ms_or_more": sum(c["min"] >= 26 for c in gl)},
        "decode_ms_per_frame": {"median": round(R.pct([d["ms"] / d["frames"] for d in decode], .5), 3),
                                "slowest": round(slow["ms"] / slow["frames"], 3), "runs": len(decode)},
        "animation_by_route": {r: {"pages": len(xs), **{f"{k}_ms": [min(x[k] for x in xs), max(x[k] for x in xs)] for k in ("median", "p95", "mean")}}
                               for r in sorted({x["route"] for x in raf})
                               for xs in [[x for x in raf if x["route"] == r and x["page"] == "canvas2d"]] if xs},
    }
    procs = {v: R.Compiled(a.build / v) for v in ("0-original", "1-report-only", "2-vblank-grid")}
    try:
        def on(v, hz=60):
            return lambda rng: procs[v].new(hz, rng)
        fits = {r: fit(routes[r], on("0-original")) for r in ("wayland gles2", "wayland pixman")}
        p = fits["wayland gles2"]
        rep = {
            "settings": fits,
            "check_against_records": {
                "wayland gles2": replay_clips(on("0-original"), **p),
                "wayland gles2 120 Hz": replay_clips(on("0-original", 120), **p),
                "wayland pixman": replay_clips(on("0-original"), **fits["wayland pixman"]),
                "animation 60 Hz": replay_raf(on("0-original"), **p),
                "animation 120 Hz": replay_raf(on("0-original", 120), **p)},
            "candidates_same_latency": {f"{v} {hz} Hz": {**replay_clips(on(v, hz), **p), "animation": replay_raf(on(v, hz), **p)}
                                        for v in procs for hz in (60, 120)},
            "controls_same_latency": {
                "browser ignores feedback, original output": replay_clips(on("0-original"), rebase=False, **p),
                "ideal 60 Hz display": replay_clips(lambda r: R.Grid(60, rng=r), **p),
                "ideal 120 Hz display": replay_clips(lambda r: R.Grid(120, rng=r), **p),
                "59.94 Hz display": replay_clips(lambda r: R.Grid(59.94, rng=r), **p),
                "steady but slow 57.5 Hz display": {**replay_clips(lambda r: R.Grid(57.5, rng=r), **p),
                                                    "animation": replay_raf(lambda r: R.Grid(57.5, rng=r), **p)},
                "no per-video tick filter, original output": replay_clips(on("0-original"), throttle=False, **p)},
            "other_feedback_order_refitted": {**fit(routes["wayland gles2"], on("0-original"), delivery="now"),
                                              **replay_clips(on("0-original"), delivery="now", **fit(routes["wayland gles2"], on("0-original"), delivery="now"))},
            "real_display_with_noisy_timestamps": {f"{hz} Hz, {sd} ms": replay_clips(lambda r, hz=hz, sd=sd: R.Grid(hz, noise=sd, rng=r), **p)["dropped_per_clip"]
                                                   for hz in (60, 120) for sd in (0.25, 0.5, 1.0, 2.0)}}
    finally:
        for q in procs.values():
            q.close()
    res = {"schema": "webtiming/1", "note": "recorded = measured December 21 2026; replay = offline model",
           "inputs_sha256": inputs, "recorded": recorded, "replay": rep}
    if a.out:
        a.out.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({"recorded": recorded, "replay": rep}, indent=1))


if __name__ == "__main__":
    main()
