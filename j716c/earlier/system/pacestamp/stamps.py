#!/usr/bin/env python3
"""Are the frame times in saved `pace` records possible? Offline. Opens only the files you name.

usage: stamps.py BUILD QUIET LATE LATE QUIET
Each run is a directory holding frames.csv and pace.json (or the lab's result.json).
"""
import csv, io, json, sys
from pathlib import Path

T = 1e6 / 120               # shortest time between two pictures on this screen, us
SHORT = T - 250             # closer than this is impossible
GUESS = T - 1100            # build 58 subtracts at most 1000 us; 100 us for jitter
LONG = 1.25 * T             # a frame that missed its slot appears at least half a period later
MIN_FRAMES, MIN_SHORT, MIN_MISSED = 1000, 10, 20
MAX_BYTES, MAX_ROWS = 4 << 20, 20000


def read(folder):
    """(rows, summary) with bounded reads."""
    def text(path):
        with open(path, "rb") as f:
            data = f.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError(f"{path.name} is over 4 MiB")
        return data.decode()
    folder = Path(folder)
    saved = folder / "pace.json"
    info = json.loads(text(saved)) if saved.exists() else json.loads(text(folder / "result.json"))["pace"]
    return parse(text(folder / "frames.csv")), info


def parse(text):
    rows = []
    for row in csv.DictReader(io.StringIO(text)):
        if len(rows) == MAX_ROWS:
            raise ValueError("too many frames")
        rows.append({k: v if k == "event" else int(v) for k, v in row.items()})
    return rows


def examine(rows, info, late):
    """Counts for one run, and every reason not to trust it."""
    why = []
    if info.get("status") != "ok" or info.get("present") != "wayland":
        why.append("not a clean window run")
    if info.get("clock_id") != 1:
        why.append("times are not on the desktop's clock")
    if abs(info.get("refresh_ms", 0) - T / 1000) > .01:
        why.append("the desktop did not report a fixed 120 Hz (variable refresh or another display)")
    rows = rows[info.get("warmup", 0):]
    shown = [r for r in rows if r["presented"]]
    # A driver flip has whole microseconds and a counter. Anything else is the desktop's own clock.
    real = [r for r in shown if r["present_ns"] % 1000 == 0 and r["msc"]]
    if len(real) < .95 * len(shown):
        why.append("times were made up by the desktop, not sent by the display driver")
    if len(real) < MIN_FRAMES:
        why.append(f"only {len(real)} usable frames")
    if any(r["present_ns"] < r["submit_ns"] for r in real):
        why.append("a frame was shown before it was sent")
    events = {r["event"] for r in rows} - {"none"}
    slowed = sum(r["event"] == "alloc" for r in rows)
    if not late and events:
        why.append("the quiet run has injected delays")
    if late and (events != {"alloc"} or not .2 * len(rows) < slowed < .3 * len(rows)):
        why.append("the late run needs a delay on every fourth frame")
    if late and not 0 < info.get("gpu_ms", {}).get("p50", 0) <= 5:
        why.append("GPU time is over 5 ms or missing, where the fault can hide")
    n = {"frames": len(real), "same_flip": 0, "fits": 0, "odd": 0, "missed": 0}
    uneven, repeat = 0, False
    for a, b in zip(real, real[1:]):
        gap, step = (b["present_ns"] - a["present_ns"]) / 1000, b["msc"] - a["msc"]
        if step == 0 and gap == 0:
            n["same_flip"] += 1         # one flip answered for two frames is not two times
        elif step <= 0 or gap <= 0:
            why.append("frame counter or time ran backwards")
            break
        elif gap < SHORT:
            n["fits" if step == 1 and gap >= GUESS else "odd"] += 1
        else:
            # Lost and repeated flips leave long gaps too, but nothing was late.
            n["missed"] += gap > LONG and b["frame"] == a["frame"] + 1 and not repeat
        uneven += abs(gap - T) > 150
        repeat = step == 0
    if not late and uneven > .01 * len(real):
        why.append("the quiet run was not steady")
    return n, why


def verdict(build, runs):
    """runs: quiet, late, late, quiet, each (rows, summary)."""
    if build >= 80:
        return "not needed: build 80 and later use the display firmware's time", []
    if len(runs) != 4:
        return "no verdict: need quiet, late, late, quiet", []
    seen = [examine(rows, info, i in (1, 2)) for i, (rows, info) in enumerate(runs)]
    counts, why = [n for n, _ in seen], [f"run {i + 1}: {w}" for i, (_, ws) in enumerate(seen) for w in ws]
    if any(n["fits"] + n["odd"] for n in (counts[0], counts[3])):
        why.append("a quiet run already has impossible gaps, so the late frames are not what causes them")
    if why:
        return "no verdict: " + "; ".join(why), counts
    late = counts[1:3]
    if all(n["fits"] + n["odd"] == 0 for n in late):
        if all(n["missed"] >= MIN_MISSED for n in late):
            return "not seen: no impossible gap, though frames did miss their slot", counts
        return "no verdict: too few frames missed their slot", counts
    if any(n["fits"] + n["odd"] < MIN_SHORT for n in late):
        return "unclear: a few isolated impossible gaps are not a pattern", counts
    if any(n["odd"] > .1 * (n["fits"] + n["odd"]) for n in late):
        return "unclear: impossible gaps, but not the size build 58's guess would make", counts
    return "wrong times reported: the gaps fit build 58's guess, but this does not prove the cause", counts


if __name__ == "__main__":
    if len(sys.argv) != 6 or not sys.argv[1].isdigit():
        sys.exit(__doc__)
    answer, counts = verdict(int(sys.argv[1]), [read(p) for p in sys.argv[2:]])
    print(answer)
    for name, n in zip(("quiet", "late", "late", "quiet"), counts):
        print(name, json.dumps(n))
