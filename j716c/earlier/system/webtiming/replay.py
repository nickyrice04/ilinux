#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline replay of the browser's frame clock against different output clocks.

A model, not a measurement. No browser, decoder, display or GPU is used. It ports the
timing rules (not the code) of the exact versions that ran in summit/webapps:

  Chromium 153.0.8010.36  delay_based_time_source.cc   next tick, 0.5 ms judder allowance
                          begin_frame_source.cc        half-interval double tick filter
                          compositor_frame_sink_support.cc, frame_sink_throttler.cc
                                                       skips ticks under 25 ms apart (30 fps clip, 60 Hz)
                          skia_output_surface_impl.cc  timebase := presentation time,
                                                       zero refresh becomes 60 Hz
                          video_frame_submitter.cc     deadline = one interval after the tick
                          video_renderer_algorithm.cc  cadence, coverage, drift, drop counting
  wlroots 0.20.3          backend/headless/output.c    whole-ms timer started by each commit,
                                                       software timestamp, refresh 0

All times are milliseconds.
"""
import math
import random
import subprocess

DEFAULT_I = 1000 / 60          # BeginFrameArgs::DefaultInterval()
JUDDER = 0.5                   # kMaxJudderAllowed


def snap(now, base, interval):
    """TimeTicks::SnappedToNextTick: first base + n*interval at or after now."""
    return base + math.ceil((now - base) / interval - 1e-9) * interval


def pct(xs, p):
    """Same index rule as stats() in summit/webapps/pages/common.js."""
    s = sorted(xs)
    return s[min(len(s) - 1, math.floor(p * (len(s) - 1) + 0.5))]


def stats(xs):
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "min": min(xs), "median": pct(xs, .5), "p95": pct(xs, .95),
            "max": max(xs), "mean": sum(xs) / len(xs)}


# ---------------- output clocks ----------------
# present(c) takes a client commit time and returns (timestamp reported, time the report was sent).

class CommitTimer:
    """wlroots 0.20.3 headless. Idle: repaint now. Busy: wait for the timer the last commit started.
    The timestamp is a clock read after the commit and the refresh is unknown (0)."""
    refresh = 0.0

    def __init__(self, hz=60, repaint=0.2, slack=0.1, rng=None):
        self.delay = float(1000000 // (hz * 1000))      # whole ms: 16 at 60 Hz, 8 at 120 Hz
        self.repaint, self.slack, self.rng = repaint, slack, rng or random.Random(0)
        self.last = -1e9

    def present(self, c):
        ready = self.last + self.delay + self.rng.random() * self.slack
        self.last = max(c, ready) + self.repaint
        return self.last, self.last


class Grid:
    """A display that shows commits on a fixed grid and reports it. `lead` is how long before the
    refresh a commit must arrive, `noise` a timestamp error (standard deviation)."""

    def __init__(self, hz=60.0, phase=3.0, lead=1.0, noise=0.0, rng=None):
        self.period, self.phase, self.lead, self.noise = 1000 / hz, phase, lead, noise
        self.refresh, self.rng, self.last = self.period, rng or random.Random(0), -1e9

    def present(self, c):
        self.last = snap(max(c + self.lead, self.last + self.period / 2), self.phase, self.period)
        return self.last + (self.rng.gauss(0, self.noise) if self.noise else 0.0), self.last


class Compiled:
    """wlroots' own output.c, original or patched, under a virtual clock (test/driver.c)."""

    def __init__(self, path, repaint=0.2, slack=0.1, limits=()):
        self.p = subprocess.Popen([*limits, str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.repaint, self.slack, self.rng, self.refresh = repaint, slack, random.Random(0), 0.0

    def ask(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        r = self.p.stdout.readline().split()
        if not r:
            raise RuntimeError("driver stopped")
        return r

    def new(self, hz=60, rng=None):
        self.zero = int(self.ask(f"n {round(hz * 1000)}")[1])
        self.rng = rng or random.Random(0)
        return self

    def present(self, c):
        ns = 1e6
        w, s, r, _ = self.ask(f"p {self.zero + round(c * ns)} {round(self.repaint * ns)} "
                              f"{round(self.rng.random() * self.slack * ns)}")
        self.refresh = int(r) / ns
        return (int(w) - self.zero) / ns, (int(s) - self.zero) / ns

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=5)
        self.p.stdout.close()


# ---------------- Chromium's begin frame clock ----------------

class Clock:
    def __init__(self, start=0.0, rebase=True, late=0.05, rng=None):
        self.i, self.base, self.rebase = DEFAULT_I, start, rebase
        self.next = start + self.i
        self.late, self.rng = late, rng or random.Random(0)
        self.seen = -1e9                # frame_time of the last begin frame an observer took
        self.queue = []                 # (arrival, timestamp, refresh)
        self.suppressed = 0

    def feedback(self, arrival, stamp, refresh):
        if self.rebase:
            self.queue.append((arrival, stamp, refresh))

    def tick(self, content=None):
        """Run to the next begin frame the observer receives: (now, frame_time, interval).

        `content` is a video's frame period. Chromium then drops begin frames until a whole period
        less half a display interval has passed, and tells the video the longer interval."""
        while True:
            now = self.next + self.rng.random() * 2 * self.late
            while self.queue and self.queue[0][0] <= now:
                _, self.base, r = self.queue.pop(0)
                self.i = r or DEFAULT_I
            last = self.next
            self.next = snap(now, self.base, self.i)
            if now + JUDDER >= self.next:
                self.next += self.i
            frame_time = max(last, self.next - self.i)
            throttle = content if content and cadence_for(self.i, content, self.i, simple=True) else None
            gap = max(self.i / 2, throttle - self.i / 2) if throttle else self.i / 2
            if frame_time > self.seen + gap:
                self.seen = frame_time
                return now, frame_time, throttle or self.i
            self.suppressed += 1


# ---------------- video frame selection ----------------

def make_cadence(k, n):
    q, out, target, actual = k // n, [], 0, 0
    for i in range(n):
        target += k
        cur = target - actual
        v = q + 1 if (i == 0 and k < n) or cur * 2 >= n * (q * 2 + 1) else q
        out.append(v)
        actual += v * n
    return out


def cadence_for(render, duration, drift, min_time=8000.0, simple=False):
    perfect = duration / render
    if simple:                      # HasSimpleCadence with kMaxTimeUntilNextGlitch, 3 s
        k = max(1, round(perfect))
        err = abs(1 - perfect / k)
        return [k] if err == 0 or drift / err >= 3000.0 else []
    ratio = drift / min_time
    lo, hi, best = perfect / (1 + ratio), perfect / (1 - ratio), None
    for n in range(1, 6):
        if math.floor(lo * n) < math.floor(hi * n):
            k = round(perfect * n)
            err = abs(1 - perfect * n / k)
            if best is None or err < best[0] * 0.99:
                best = (err, k, n)
    if best:
        return make_cadence(best[1], best[2])
    k = max(1, round(perfect))
    err = abs(1 - perfect / k)
    return [k] if err == 0 or drift / err >= min_time else []


class Frame:
    __slots__ = ("n", "start", "end", "ideal", "shown")

    def __init__(self, n, start, end):
        self.n, self.start, self.end, self.ideal, self.shown = n, start, end, 0, 0


class Selector:
    """VideoRendererAlgorithm::Render for constant frame rate video whose decoder keeps up."""

    def __init__(self, times, end, depth=4):
        self.pending = [Frame(i, t, times[i + 1] if i + 1 < len(times) else end) for i, t in enumerate(times)]
        self.duration = (end - times[0]) / len(times)
        self.drift_max = min(max(self.duration / 2, 1000 / 60), 125.0)
        self.q, self.depth = [], depth
        self.cadence, self.pend_cadence, self.held, self.counter = [], None, 0, 0
        self.last_max, self.last_render, self.dropped = None, None, 0
        self.refill()

    def refill(self):
        while self.pending and len(self.q) < self.depth:
            self.q.append(self.pending.pop(0))
        self.set_ideals()

    def set_ideals(self):
        for i, f in enumerate(self.q):
            f.ideal = self.cadence[(self.counter + i) % len(self.cadence)] if self.cadence else 0

    def update_cadence(self, r):
        changed = self.last_render is not None and abs(self.last_render - r) > 0.1 * self.last_render
        self.last_render = r
        new = cadence_for(r, self.duration, self.drift_max)
        if new == self.cadence:
            self.held = 0
            return
        if not changed:
            if new != self.pend_cadence:
                self.pend_cadence, self.held = new, 1
                return
            self.held += 1
            if self.held * r < 100:
                return
        self.cadence, self.counter = new, 0
        self.set_ideals()

    def drift(self, f, t):
        return t - f.end if f.end < t else max(0.0, f.start - t)

    def render(self, dmin, dmax):
        q, r = self.q, dmax - dmin
        if self.last_max is not None and dmin > self.last_max and q[0].shown:
            q[0].shown += int((dmin - self.last_max) / r)          # missed intervals
        self.last_max = dmax
        self.update_cadence(r)
        pick = -1
        if self.cadence:
            if q[0].shown < q[0].ideal:
                pick = 0
            else:
                pick = next((i for i in range(1, len(q)) if q[i].ideal > 0), -1)
        by_cadence = pick
        if pick < 0 or self.drift(q[pick], dmin) > self.drift_max:
            cover = [max(0.0, min(dmax, f.end) - max(dmin, f.start)) if f.end >= dmin and f.start <= dmax else 0.0
                     for f in q]
            best = max(range(len(q)), key=lambda i: (cover[i], -i))
            best = best if cover[best] > 0 else -1
            second = -1
            if best >= 0:
                rest = [0.0 if i == best else c for i, c in enumerate(cover)]
                s = max(range(len(q)), key=lambda i: (rest[i], -i))
                second = s if rest[s] > 0 else -1
                if second >= 0 and best > second and abs(cover[best] - cover[second]) <= 0.5:
                    best, second = second, best
            if pick == best and second >= 0 and self.drift(q[second], dmin) <= self.drift(q[pick], dmin):
                pick = second
            else:
                pick = best
        if pick < 0 or self.drift(q[pick], dmin) > self.drift_max:
            pick = min(range(len(q)), key=lambda i: (self.drift(q[i], dmin), -i))
        for f in q[:pick]:
            if not f.shown and not (self.cadence and not f.ideal):
                self.dropped += 1
        self.counter += pick
        del q[:pick]
        q[0].shown += 1
        if by_cadence >= 0 and pick != by_cadence:
            self.counter = 0
        self.refill()
        return q[0].n


# ---------------- the two page workloads ----------------

class Pipeline:
    """Begin frame to client commit, plus feedback delivery. `delivery` is 'next' (sent with the
    following submission, as wayland_frame_manager.cc does) or 'now' (sent at once)."""

    def __init__(self, clock, out, latency, jitter, delivery, rng):
        self.clock, self.out, self.latency, self.jitter = clock, out, latency, jitter
        self.delivery, self.rng, self.prev = delivery, rng, None
        self.lags = []

    def submit(self, now):
        c = now + max(0.1, self.rng.gauss(self.latency, self.jitter))
        stamp, sent = self.out.present(c)
        self.lags.append(stamp - now)
        if self.delivery == "now":
            self.clock.feedback(sent + 0.1, stamp, self.out.refresh)
        elif self.prev is not None:
            self.clock.feedback(sent + 0.1, self.prev, self.out.refresh)
        self.prev = stamp
        return stamp


def video(out, latency=1.0, jitter=0.0, delivery="next", rebase=True, fps=30.0, frames=60,
          phase=0.0, seed=0, ms_stamps=False, throttle=True):
    """One clip. Returns what pages/video.html would have summarised."""
    rng = random.Random(seed)
    clock = Clock(rebase=rebase, rng=random.Random(seed + 1))
    pipe = Pipeline(clock, out, latency, jitter, delivery, rng)
    per = 1000 / fps
    t0 = 50.0 + phase * DEFAULT_I + DEFAULT_I            # media time zero on the wall clock
    times = [t0 + (round(i * per) if ms_stamps else i * per) for i in range(frames)]
    sel = Selector(times, t0 + frames * per)
    shown, last = [], -1
    while True:
        now, ft, i = clock.tick(per if shown and throttle else None)
        if ft + i < t0:
            continue
        n = sel.render(ft + i, ft + 2 * i)
        if n != last:
            shown.append((now, n, pipe.submit(now), ft + i))
            last = n
        if now > times[-1] + 2 * per:
            break
    sub = [b[0] - a[0] for a, b in zip(shown, shown[1:])]
    vis = [b[2] - a[2] for a, b in zip(shown, shown[1:])]
    return {"presented": len(shown), "dropped": sel.dropped, "last": shown[-1][1], "submit": stats(sub),
            "visible": stats(vis), "expected": [b[3] for b in shown], "frames": [b[1] for b in shown],
            "lag": sum(pipe.lags) / len(pipe.lags)}


def animation(out, latency=1.0, jitter=0.0, delivery="next", rebase=True, frames=120, seed=0,
              kick=0.0, max_pending=1):
    """requestAnimationFrame with new content every frame. `kick` delays the first commits, as page
    start-up work does, and `max_pending` is how many presents may be outstanding."""
    rng = random.Random(seed)
    clock = Clock(rebase=rebase, rng=random.Random(seed + 1))
    pipe = Pipeline(clock, out, latency, jitter, delivery, rng)
    stamps, busy = [], []
    while len(stamps) < frames:
        now, ft, _ = clock.tick()
        busy = [b for b in busy if b > now]
        if len(busy) > max_pending:
            continue
        stamps.append(ft)
        extra = kick if len(stamps) <= 3 else 0.0
        busy.append(pipe.submit(now + extra))
    return stats([b - a for a, b in zip(stamps, stamps[1:])])
