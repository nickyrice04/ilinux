#!/usr/bin/env python3
"""Made-up `pace` records: one window, a compositor that draws on the flip event, a 240 Hz-tick panel.

Every record here is synthetic. Times are in microseconds until they are written out.
"""
import random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "stutter"))
import model

T, TICK = model.T, model.TICK
HEADER = ("frame,event,start_ns,submit_ns,swap_ret_ns,done_ns,present_ns,msc,presented,discarded,"
          "gpu_ns,start_pc_ns")


def flips(gpu, frames=1230, every=0, hitch=(0, 0), jitter=.03, shared=False, offset=300, delays=(0,),
          policy="stock", seed=1, free=False):
    """(start, stamp, true time) per frame.

    gpu: the window's GPU time. every, hitch: one frame in `every` takes this much longer. shared: the compositor's drawing queues behind the window's next frame.
    offset: scanout to completion message. free: a panel without fixed ticks.
    """
    rng = random.Random(seed)
    job = lambda i: (gpu * rng.uniform(1 - jitter, 1 + jitter)
                     + (rng.uniform(*hitch) if every and i % every == every - 1 else 0))
    drawn = event = prev = 5e6
    ready, out = drawn + job(0), []
    for i in range(frames):
        start = drawn + 100                      # frame callback for the previous frame
        drawn = max(ready + 50, event + 100)     # buffer finished, and nothing in flight
        ready = max(ready, drawn + 160) + job(i + 1)  # the window starts its next frame
        sent = max(drawn + 300, ready if shared else 0) + 700
        prev = max(sent, prev + T) if free else model.shown_at(sent, prev)
        rx = prev + offset + rng.uniform(0, 20)
        event = rx + rng.choice(delays)
        stamp = {"stock": model.correction(event, sent), "late_clock": event, "firmware": prev}[policy]
        out.append((start, stamp, prev))
    return out


def sequence(stamps):
    """dcp_crtc_next_flip_seq(): the counter is worked out from the reported time itself."""
    seq, last, out = 100, None, []
    for s in stamps:
        seq += 1 if last is None else max(1, int((s - last) / T + .5))
        last = s
        out.append(seq)
    return out


def record(trace, gpu, refresh=8.3333):
    """(frames.csv text, JSON summary) in the format of pace 1.0."""
    lines, seqs = [HEADER], sequence([t[1] for t in trace])
    for i, ((start, stamp, _), seq) in enumerate(zip(trace, seqs)):
        s = int(start * 1000)
        lines.append(f"{i},none,{s},{s + 60000},{s + 8300000},0,{int(stamp) * 1000},{seq},1,0,"
                     f"{int(gpu * 1000)},{s + 40}")
    info = {"pace": "1.0", "status": "ok", "present": "wayland", "refresh_ms": refresh, "clock_id": 1,
            "warmup": 30, "frames": len(trace), "gpu_ms": {"p50": gpu / 1000}}
    return "\n".join(lines) + "\n", info
