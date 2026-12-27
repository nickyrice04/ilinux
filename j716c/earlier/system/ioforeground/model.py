#!/usr/bin/python3 -IBS
# SPDX-License-Identifier: GPL-2.0-only
"""How long does a foreground save wait while a long copy runs?

The throttling functions are ported from mm/page-writeback.c in the build-58
source (commit 84734bd0). The device, the copy and the save around them are
simple assumptions, listed in ASSUME. This runs no I/O and reads no system state.
"""
import json
import sys

HZ = 1000
PAGE_SHIFT = 14                      # receipts report 16384-byte pages
PAGE = 1 << PAGE_SHIFT
CPUS = 18
SHIFT = 10                           # RATELIMIT_CALC_SHIFT
GiB = 1 << 30


def mb(n):                           # MB_TO_PAGES
    return n << (20 - PAGE_SHIFT)


# Recorded in parity/runs/drive-*/report.json and parity/reports/m5-inventory.json
DIRTY_BYTES = 268435456
BG_BYTES = 67108864
THRESH = DIRTY_BYTES >> PAGE_SHIFT
BG = BG_BYTES >> PAGE_SHIFT
FREERUN = (THRESH + BG) // 2
BANDWIDTH_INTERVAL = max(HZ // 5, 1)
FAST_INTERVAL = max(BANDWIDTH_INTERVAL // 4, 1)
FAST_MIN = mb(8)
IDLE_MIN = mb(4)
INIT_BW = mb(100)
POLL_THRESH = 128 >> (PAGE_SHIFT - 10)
STAT_ERROR = CPUS * 8 * (1 + CPUS.bit_length() - 1)
RATELIMIT_PAGES = max(THRESH // (CPUS * 32), 16)
FLUSH = 2 * HZ                       # memory cgroup statistics refresh

ASSUME = dict(
    avail_gib=111,                   # resilience/README.md, after the restart
    internal_mb_s=3154,              # median 256 MiB buffered write plus fsync, drive-buffered
    user_mb_s=5900,                  # same receipt: 256 MiB written in total_ms - sync_ms
    inflight_mib=16,                 # assumed device plus Btrfs worker queue per copy
    sharing='equal share of a device between writers with dirty data',
)


def pages_ms(mb_s):
    return mb_s * 1e6 / PAGE / 1000


def ilog2(n):
    return max(int(n), 1).bit_length() - 1


def roundup_pow2(n):
    return 1 << (int(n) - 1).bit_length()


def trunc(a, b):
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def polynom(setpoint, dirty, limit):
    x = trunc((setpoint - dirty) << SHIFT, (limit - setpoint) | 1)
    r = x
    r = r * x >> SHIFT
    r = r * x >> SHIFT
    return min(max(r + (1 << SHIFT), 0), 2 << SHIFT)


class Domain:
    """A wb_domain: the system, or one memory cgroup."""
    def __init__(self, high=None, stale=True):
        self.high = high             # memory.high in pages, None for max
        self.stale = stale
        self.limit = THRESH if high is None else 0
        self.stamp = 0
        self.events = 0.0
        self.dirty_seen = self.file_seen = 0


class Writer:
    """One process, its cgroup and that cgroup's bdi_writeback on one device."""
    def __init__(self, name, device, rate, total=None, high=None, stale=True, window=None):
        self.name, self.device, self.rate = name, device, rate
        self.left = total
        self.memcg = Domain(high, stale)
        self.window = window         # sync_file_range window in pages
        self.coarse = 0              # the copy is checked every 1 MiB to keep the model fast
        self.again = False
        self.dirty = 0.0             # dirty plus writeback
        self.file = 0.0              # page cache charged to the cgroup
        self.written = self.dirtied = 0.0
        self.active = False
        self.bw = self.avg = self.ratelimit = self.balanced = INIT_BW
        self.bw_stamp = self.written_stamp = self.dirtied_stamp = 0
        self.gevents = 0.0
        self.nr_dirtied = self.on_cpu = 0
        self.pause_pages = 128 >> (PAGE_SHIFT - 10)
        self.paused_when = 0
        self.ready = 0
        self.exceeded = False
        self.slept = 0
        self.first = self.end = None

    def written_step(self, n):
        self.dirty -= n
        self.written += n
        self.gevents += n
        self.memcg.events += n


class Sim:
    def __init__(self, devices, avail_gib=ASSUME['avail_gib']):
        self.t = 0
        self.dev = {k: pages_ms(v) for k, v in devices.items()}
        self.w = []
        self.glob = Domain()
        self.avail = int(avail_gib * GiB) >> PAGE_SHIFT
        self.inflight = mb(ASSUME['inflight_mib'])

    # --- domain state -----------------------------------------------------
    def total_dirty(self):
        return int(sum(w.dirty for w in self.w))

    def total_reclaimable(self):
        return int(sum(max(w.dirty - self.inflight, 0) if w.active else w.dirty for w in self.w))

    def limits(self, w):
        """domain_dirty_limits for @w's memory cgroup, with mdtc_calc_avail."""
        m = w.memcg
        dirty, file = (m.dirty_seen, m.file_seen) if m.stale else (int(w.dirty), int(w.file))
        used = int(w.file)
        head = 1 << 60 if m.high is None else m.high - min(m.high, used)
        clean = file - min(file, dirty)
        gclean = self.avail - min(self.avail, self.total_dirty())
        avail = file + min(head, gclean - min(gclean, clean))
        ratio = min(-(-DIRTY_BYTES // self.avail), PAGE)
        bgr = min(-(-BG_BYTES // self.avail), PAGE)
        thresh = ratio * avail // PAGE
        bg = bgr * avail // PAGE
        return thresh, (bg if bg < thresh else thresh // 2), dirty

    def share(self, w, dom, events, thresh, dirty):
        """__wb_calc_thresh with the default 0/100 min and max ratios."""
        v = int(thresh * events / dom.events) if dom.events else 0
        if thresh > dirty:
            v = max(v, (thresh - dirty) // 8)
        return min(v, thresh)

    # --- balance_dirty_pages ----------------------------------------------
    def position(self, w, dom, events, thresh, bg, dirty):
        limit = max(thresh, dom.limit)
        wt = self.share(w, dom, events, thresh, dirty)
        wdirty = int(w.dirty)
        if dirty >= limit:
            return 0, wt, wdirty
        setpoint = ((thresh + bg) // 2 + limit) // 2
        pos = polynom(setpoint, dirty, limit)
        wt = min(wt, thresh)
        x = (wt << 16) // (thresh | 1)
        wset = setpoint * x >> 16
        span = (thresh - wt + 8 * w.avg) * x >> 16
        icpt = wset + span
        if wdirty < icpt - span // 4:
            pos = pos * (icpt - wdirty) // ((icpt - wset) | 1)
        else:
            pos //= 4
        reserve = wt // 2
        if wdirty < reserve:
            pos = pos * reserve // wdirty if wdirty > reserve // 8 else pos * 8
        return pos, wt, wdirty

    def update_domain_limit(self, dom, thresh, dirty):
        if self.t < dom.stamp + BANDWIDTH_INTERVAL and dom.stamp:
            return
        if dom.limit < thresh:
            dom.limit = thresh
        else:
            target = max(thresh, dirty)
            if dom.limit > target:
                dom.limit -= (dom.limit - target) >> 5
        dom.stamp = self.t

    def update_bandwidth(self, w, elapsed):
        period = roundup_pow2(3 * HZ)
        delta = max(int(w.written) - w.written_stamp, 0)
        old, avg = w.bw, w.avg
        bw = delta * HZ
        if elapsed > period:
            if delta < IDLE_MIN:
                return
            w.bw = w.avg = max(bw // elapsed, 1)
            return
        if delta >= FAST_MIN and bw // elapsed > old:
            inst = bw // elapsed
            up = inst - ((inst - old) >> 2)
            if avg < up:
                avg = up - ((up - avg) >> 2)
            w.bw, w.avg = up, max(avg, 1)
            return
        bw = (bw + old * (period - elapsed)) >> ilog2(period)
        if avg > old and old >= bw:
            avg -= (avg - old) >> 3
        if avg < old and old <= bw:
            avg += (old - avg) >> 3
        w.bw, w.avg = bw, max(avg, 1)

    def update_ratelimit(self, w, pos, thresh, bg, dirty, dom, elapsed):
        rate = w.ratelimit
        limit = max(thresh, dom.limit)
        setpoint = ((thresh + bg) // 2 + limit) // 2
        drate = max(int(w.dirtied) - w.dirtied_stamp, 0) * HZ // elapsed
        task = (rate * pos >> SHIFT) + 1
        bal = min(task * w.avg // (drate | 1), w.avg)
        step = 0
        if dirty < setpoint:
            if rate < bal and rate < bal >> 1:
                gap = bal - rate
                w.ratelimit = max(rate + max(gap - (gap >> 2), 1), 1)
                w.balanced = bal
                return
            x = min(w.balanced, bal, task)
            if rate < x:
                step = x - rate
        else:
            x = max(w.balanced, bal, task)
            if rate > x:
                step = rate - x
        sh = rate // (2 * step + 1)
        step = -(-(step >> sh) // 8) if sh < 64 else 0
        if dirty < setpoint and rate < bal:
            step = max(step, (bal - rate) >> 1)
        w.ratelimit = max(rate + step if rate < bal else rate - step, 1)
        w.balanced = bal

    def balance(self, w, n):
        """One balance_dirty_pages call. Returns a sleep in jiffies."""
        now = self.t
        gd = self.total_dirty()
        mt, mb_, md = self.limits(w)
        gfree = gd <= FREERUN
        mfree = md <= (mt + mb_) // 2
        if not w.active and self.total_reclaimable() > BG:
            w.active = True
        if gfree and mfree:
            w.paused_when, w.nr_dirtied = now, 0
            gi = 1 << (ilog2(THRESH - gd) >> 1) if THRESH > gd else 1
            mi = 1 << (ilog2(mt - md) >> 1) if mt > md else 1
            w.pause_pages = min(gi, mi)
            return 0
        w.active = True
        gpos, gwt, wd = self.position(w, self.glob, w.gevents, THRESH, BG, gd)
        mpos, mwt, _ = self.position(w, w.memcg, w.memcg.events, mt, mb_, md)
        pos = min(gpos, mpos)
        w.exceeded = (wd > gwt and gd > THRESH) or (wd > mwt and md > mt)
        el = now - w.bw_stamp
        wrote = max(int(w.written) - w.written_stamp, 0)
        if el > BANDWIDTH_INTERVAL or (el >= FAST_INTERVAL and wrote >= FAST_MIN
                                       and wrote * HZ // max(el, 1) > w.avg):
            el = max(el, 1)
            self.update_bandwidth(w, el)
            self.update_domain_limit(self.glob, THRESH, gd)
            self.update_ratelimit(w, gpos, THRESH, BG, gd, self.glob, el)
            self.update_domain_limit(w.memcg, mt, md)
            self.update_ratelimit(w, mpos, mt, mb_, md, w.memcg, el)
            w.dirtied_stamp, w.written_stamp, w.bw_stamp = int(w.dirtied), int(w.written), now
        rate = w.ratelimit
        task = rate * pos >> SHIFT
        maxp = min(wd // (1 + w.avg // roundup_pow2(1 + HZ // 8)) + 1, max(HZ // 5, 1))
        minp, npages = self.min_pause(w, maxp, task, rate)
        if task == 0:
            pause = maxp
        else:
            period = HZ * n // task
            pause = period - (now - w.paused_when if w.paused_when else 0)
            if pause < minp:
                if pause < -HZ:
                    w.paused_when, w.nr_dirtied = now, 0
                elif period:
                    w.paused_when += period
                    w.nr_dirtied = 0
                elif w.pause_pages <= n:
                    w.pause_pages += n
                return 0
            if pause > maxp:
                now += min(pause - maxp, maxp)
                pause = maxp
        w.paused_when, w.nr_dirtied, w.pause_pages = now + pause, 0, max(npages, 1)
        # A zero rate repeats the wait until this writer's own backlog is small.
        w.again = task == 0 and wd > STAT_ERROR
        return pause

    def min_pause(self, w, maxp, task, rate):
        t = max(1, HZ // 100)
        hi, lo = ilog2(w.avg), ilog2(w.ratelimit)
        if hi > lo:
            t += (hi - lo) * (10 * HZ) // 1024
        t = min(t, 1 + maxp // 2)
        two = roundup_pow2(HZ)
        pages = rate * t // two
        if pages < POLL_THRESH:
            t = maxp
            pages = rate * t // two
            if pages > POLL_THRESH:
                pages = POLL_THRESH
                t = HZ * POLL_THRESH // rate
        if HZ * pages // (task + 1) > maxp:
            t = maxp
            pages = task * t // two
        return (1 + t // 2 if pages >= POLL_THRESH else t), pages

    # --- time ---------------------------------------------------------------
    def run_writer(self, w):
        if w.ready > self.t or w.left == 0:
            return
        budget = w.rate
        if w.again:
            w.again = False
            p = self.balance(w, w.nr_dirtied)
            if p:
                w.slept += p
                w.ready = self.t + p
                return
        while budget > 0 and w.left != 0:
            if w.window:             # keep at most the current and previous windows
                room = 2 * w.window - w.dirty
                if room <= 0:
                    return
                budget = min(budget, room)
            # The task limit and the per-CPU limit are separate counters.
            lim = min(w.pause_pages, 2) if w.exceeded else w.pause_pages
            n = max(min(lim - w.nr_dirtied, RATELIMIT_PAGES - w.on_cpu), 1)
            n = min(budget, max(n, w.coarse))
            if w.left is not None:
                n = min(n, w.left)
                w.left -= n
            if w.first is None:
                w.first = self.t
            w.dirty += n
            w.dirtied += n
            w.file += n
            if w.memcg.high is not None:
                w.file = max(min(w.file, w.memcg.high), w.dirty)
            w.nr_dirtied += n
            w.on_cpu += n
            budget -= n
            if w.nr_dirtied >= lim or w.on_cpu >= RATELIMIT_PAGES:
                w.on_cpu = 0
                p = self.balance(w, int(w.nr_dirtied))
                if p:
                    w.slept += p
                    w.ready = self.t + p
                    if w.left == 0:
                        w.end = w.ready
                    return
        if w.left == 0:
            w.end = self.t + 1 - budget / w.rate

    def tick(self):
        for w in self.w:
            self.run_writer(w)
        rec = self.total_reclaimable()
        for w in self.w:
            if w.window and w.dirty:
                w.active = True      # the job started this writeback itself
            elif w.active:
                mt, mb_, md = self.limits(w)
                own = max(w.dirty - self.inflight, 0)
                w.active = w.dirty > 0 and (rec > BG or md > mb_ or own > self.share(
                    w, self.glob, w.gevents, BG, rec))
        for dev, speed in self.dev.items():
            busy = sorted((w for w in self.w if w.device == dev and w.active and w.dirty > 0),
                          key=lambda w: w.dirty)
            for i, w in enumerate(busy):
                n = min(w.dirty, speed / (len(busy) - i))
                speed -= n
                w.written_step(n)
                self.glob.events += n
        self.t += 1
        if self.t % FLUSH == 0:
            for w in self.w:
                w.memcg.dirty_seen, w.memcg.file_seen = int(w.dirty), int(w.file)
        if self.t % (3 * HZ) == 0:   # fprop period: halve old completions
            self.glob.events /= 2
            for w in self.w:
                w.gevents /= 2
                w.memcg.events /= 2


POLICIES = {
    'ordinary': dict(),
    'MemoryHigh=16G': dict(high=16),
    'MemoryHigh=8G': dict(high=8),
    'MemoryHigh=4G': dict(high=4),
    'MemoryHigh=8G, fresh counters': dict(high=8, stale=False),
    '8 MiB write window': dict(window=8),
}
TARGETS = {'internal SSD': 3154, '1 GB/s external': 1000, '100 MB/s external': 100}


SETTLE = 2500                        # ms before the first save
EVERY = 900                          # ms between saves, so they fall at different counter ages


def scenario(policy, target_mb_s, save_mib, seconds=11, avail=ASSUME['avail_gib'], source_mb_s=None,
             coarse=mb(1)):
    opt = POLICIES[policy]
    same = target_mb_s == ASSUME['internal_mb_s']
    devs = {'ssd': ASSUME['internal_mb_s']}
    if not same:
        devs['ext'] = target_mb_s
    sim = Sim(devs, avail)
    high = opt.get('high')
    copy = Writer('copy', 'ssd' if same else 'ext', pages_ms(source_mb_s or ASSUME['user_mb_s']),
                  high=high and high * GiB >> PAGE_SHIFT, stale=opt.get('stale', True),
                  window=opt.get('window') and mb(opt['window']))
    copy.coarse = coarse
    sim.w.append(copy)
    saves, over = [], 0
    next_at = SETTLE + 300
    start_written = 0
    while sim.t < seconds * HZ:
        if sim.t == SETTLE:
            start_written = copy.written
        if sim.t == next_at and sim.t < seconds * HZ - 1000:
            # A separate, newly active cgroup, as when an app has not written lately.
            s = Writer('save', 'ssd', pages_ms(ASSUME['user_mb_s']), total=mb(save_mib))
            sim.w.append(s)
            saves.append(s)
            next_at += EVERY
        sim.tick()
        if sim.t > SETTLE:
            over += sim.total_dirty() > FREERUN
        sim.w = [w for w in sim.w if w is copy or w.left or w.dirty > 0.5]
    done = sorted(s.end - s.first for s in saves if s.end is not None)
    return dict(policy=policy, target=target_mb_s, source_mb_s=source_mb_s or ASSUME['user_mb_s'],
                save_mib=save_mib, avail_gib=avail,
                saves=len(done), unfinished=len(saves) - len(done),
                alone_ms=round(save_mib * 1.048576 / ASSUME['user_mb_s'] * 1000, 1),
                median_ms=round(done[len(done) // 2], 1) if done else None,
                worst_ms=round(done[-1], 1) if done else None,
                over_freerun=round(over / (seconds * HZ - SETTLE), 3),
                copy_mb_s=round((copy.written - start_written) * PAGE / 1e6 / (seconds - SETTLE / HZ)))


def memcg_limit_mib(high_gib, avail_gib):
    """Dirty limit of a job at its memory.high with little anonymous memory."""
    avail = int(avail_gib * GiB) >> PAGE_SHIFT
    pages = int(min(high_gib, avail_gib) * GiB) >> PAGE_SHIFT
    return round(min(-(-DIRTY_BYTES // avail), PAGE) * pages // PAGE * PAGE / (1 << 20), 1)


def main():
    out = dict(assume=ASSUME, freerun_mib=FREERUN * PAGE >> 20, limit_mib=THRESH * PAGE >> 20,
               memcg_dirty_limit_mib={f'high {h} GiB': {f'avail {a} GiB': memcg_limit_mib(h, a)
                                                        for a in (20, 40, 80, 111)}
                                      for h in (4, 8, 16)}, runs=[])
    grid = [(p, speed, save, None) for speed in TARGETS.values() for p in POLICIES for save in (1, 64)]
    # An unpack or download that produces data more slowly than the SSD can store it.
    grid += [('ordinary', TARGETS['internal SSD'], save, 1500) for save in (1, 64)]
    for policy, speed, save, source in grid:
        r = scenario(policy, speed, save, source_mb_s=source)
        out['runs'].append(r)
    r = scenario('ordinary', TARGETS['internal SSD'], 64, coarse=0)
    out['fine_step_check'] = {k: r[k] for k in ('median_ms', 'worst_ms', 'over_freerun')}
    return out


if __name__ == '__main__':
    json.dump(main(), sys.stdout, indent=1)
    print()
