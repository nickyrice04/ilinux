"""Bounded model of refresh policies. Synthetic timelines, measured power levels, no device access.

Unknown and therefore swept: what share of the 120 Hz cost a 60 Hz pace removes (0 to one half),
and what a pair of rate changes costs (0 to 5 J). Nothing here is a measured saving."""
import json, sys
from math import ceil

MS = 1e-3
FAST, SLOW, TICK, LEAD = 1 / 120, 1 / 60, 1 / 240, 2 * MS


class Panel:
    """iomfb_pace_hold() of build 58, plus the panel rule stated in dcp-refresh.h."""
    def __init__(self):
        self.next = self.last = None

    def show(self, now, pace):
        """Swap handed over at `now`. pace is 0 at 120 Hz. Returns the time it is shown."""
        start = now
        if not pace:
            self.next = None
        else:
            due = self.next
            if due is None or due + pace < now:
                due = self.last + pace if self.last is not None else now
            if now < due - LEAD:
                start = due - LEAD
            self.next = due + pace
        shown = ceil(start / TICK - 1e-6) * TICK
        if self.last is not None:
            shown = max(shown, self.last + FAST)
        self.last = shown
        return shown


def response(pace, touch, busy, draw=2 * MS):
    """Seconds from a touch to its picture. busy: something was already moving."""
    panel, begin = Panel(), 0.0
    if not busy:
        panel.show(0.0, pace)
        return panel.show(1.0 + touch + draw, pace) - (1.0 + touch)
    while True:                       # the compositor draws again as soon as a frame is shown
        shown = panel.show(begin + draw, pace)
        if begin >= 0.5 + touch:
            return shown - (0.5 + touch)
        begin = shown


def latency(pace, busy, n=400):
    v = [response(pace, i / n * SLOW, busy) * 1000 for i in range(n)]
    return dict(mean_ms=round(sum(v) / n, 1), worst_ms=round(max(v), 1))


# Half an hour each: does something move at time t, and when is the Mac touched?
def every(gap, length=1800):
    return [float(t) for t in range(0, length, gap)]


SCENES = {
    'reading, scroll 2 s every 20 s': (lambda t: t % 20 < 2, [t + s for t in every(20) for s in (0, 1)]),
    'watching a reply, touch once a minute': (lambda t: True, every(60)),
    'busy hands, always moving': (lambda t: True, every(1)),
    'nobody there, still picture': (lambda t: False, []),
    'nobody there, something moving': (lambda t: True, []),
}


def saving(scene, policy, extra, share, pair_J, hold=2.0, length=1800):
    """Mean watts saved against staying at 120 Hz. extra: watts that motion adds at 120 Hz."""
    moving, touches = SCENES[scene]
    saved, changes, fast, i, last = 0.0, 0, None, 0, None
    for t in range(length):
        while i < len(touches) and touches[i] <= t:
            last, i = touches[i], i + 1
        recent = last is not None and t - last < hold
        if policy == 'output' and recent != fast:
            changes += fast is not None      # the starting state is free
            fast = recent
        if moving(t):
            saved += {'none': 0, 'sixty': share, 'output': share * (not recent),
                      'window': share * (not recent), 'stop': float(not recent)}[policy] * extra
    return (saved - changes * pair_J / 2) / length + 0.0


def report(small=5.4, large=15.2):
    table = {}
    for scene in SCENES:
        row = table[scene] = {}
        for policy in ('sixty', 'output', 'window', 'stop'):
            low = saving(scene, policy, small, 0.0, 5.0)
            high = saving(scene, policy, small, 0.5, 0.0)
            row[policy] = [round(low, 2) + 0.0, round(high, 2) + 0.0]
    pays = {f'{w} W motion, {int(k * 100)}% removed': [round(j / (w * k), 1) for j in (1, 5)]
            for w in (small, large) for k in (0.1, 0.25, 0.5)}
    return dict(assumed=dict(motion_adds_W=small, share_of_that_removed_at_60Hz=[0, 0.5], pair_of_rate_changes_J=[0, 5],
                             back_to_fast_for_s=2),
                watts_saved_low_high=table, seconds_untouched_to_repay_1J_and_5J=pays,
                touch_to_picture=dict(still_120=latency(0, False), still_60=latency(SLOW, False),
                                      moving_120=latency(0, True), moving_60=latency(SLOW, True)))


if __name__ == '__main__':
    json.dump(report(), sys.stdout, indent=1)
    print()
