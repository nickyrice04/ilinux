"""Shared arithmetic for saved supply readings. Works on lists in memory and opens nothing.

The adapter register shows the mean of the last second and changes once a second. Adding its
updates gives energy with no interpolation. Any skipped, repeated or irregular update is refused.
"""
from bisect import bisect_right
import math
import statistics as st

PERIODS = [.9975+i*.0005 for i in range(11)]    # seconds, spans the clocks in all 133 receipts
GAP = .5                                        # largest poll gap in the existing protocol
LINK_UW = 2000                                  # existing link tolerance
LAGS = [i/20 for i in range(-30,31)]


class Refuse(ValueError):
    """The readings cannot support a number."""


def need(ok, why):
    if not ok:
        raise Refuse(why)


def changes(rows, key):
    """(before, after, value) for each change of one register. The change fell between two polls."""
    out = []
    for p,q in zip(rows,rows[1:]):
        need(0 < q['t']-p['t'] <= GAP, 'poll gap')
        need(type(q[key]) is int and type(p[key]) is int, 'reading type')
        if p[key] != q[key]:
            out.append((p['t'],q['t'],q[key]))
    return out


def clock(found):
    """Fit one steady clock to every change. Returns update times in the order given."""
    need(len(found) >= 5, 'too few updates')
    best = None
    for period in PERIODS:
        lo = max(a-k*period for k,(a,_,_) in enumerate(found))
        hi = min(b-k*period for k,(_,b,_) in enumerate(found))
        if best is None or hi-lo > best[0]:
            best = hi-lo,period,(lo+hi)/2
    need(best[0] >= 0, 'skipped, repeated or irregular update')
    return [best[2]+k*best[1] for k in range(len(found))], best[1]


def updates(rows):
    """[(time, supply watts)] at the adapter register's own updates."""
    need(all(r['batt_uw'] == 0 for r in rows), 'battery flow')
    found = changes(rows,'in_uw')
    times,_ = clock(found)
    return [(t,v/1e6) for t,(_,_,v) in zip(times,found)]


def linked(rows):
    """Each system reading must equal the adapter less battery reading that was just replaced.

    The poll reads the system register first, so an update between the two reads shows up there
    one poll late. Returns the number of links and how many were split that way.
    """
    due = None
    count = split = 0
    for p,q in zip(rows,rows[1:]):
        late = due is not None
        if p['in_uw'] != q['in_uw']:
            need(not late, 'registers changed apart')
            due = p['in_uw']-p['batt_uw']
        if p['uw'] != q['uw']:
            need(due is not None and abs(q['uw']-due) <= LINK_UW, 'register link')
            due = None
            count += 1
            split += late
        else:
            need(not late, 'registers changed apart')
    return count,split


class Busy:
    """CPU seconds used by the whole machine, interpolated between polls."""
    def __init__(self, rows, hz):
        self.t = [r['t'] for r in rows]
        self.c = [sum(r['ticks'])/hz for r in rows]
        need(all(b >= a for a,b in zip(self.c,self.c[1:])), 'CPU count went backwards')

    def at(self, t):
        need(self.t[0] <= t <= self.t[-1], 'CPU coverage')
        i = min(bisect_right(self.t,t)-1,len(self.t)-2)
        return self.c[i]+(t-self.t[i])/(self.t[i+1]-self.t[i])*(self.c[i+1]-self.c[i])

    def between(self, a, b):
        return self.at(b)-self.at(a)


def fit(x, y):
    """Least squares slope, intercept, residual sum and correlation."""
    mx,my = st.fmean(x),st.fmean(y)
    sxx = sum((a-mx)**2 for a in x)
    syy = sum((b-my)**2 for b in y)
    need(sxx > 0 and syy > 0, 'flat trace')
    sxy = sum((a-mx)*(b-my) for a,b in zip(x,y))
    return sxy/sxx, my-sxy/sxx*mx, max(0.,syy-sxy*sxy/sxx), sxy/math.sqrt(sxx*syy)


def lag(ups, busy, a, b):
    """Delay in seconds that best lines up power with CPU use between a and b."""
    best = None
    for shift in LAGS:
        pairs = [(busy.between(t-1-shift,t-shift),w) for t,w in ups
                 if a < t < b and busy.t[0] <= t-1-shift and t-shift <= busy.t[-1]]
        need(len(pairs) >= 6, 'lag coverage')
        r = fit(*zip(*pairs))[3]
        if best is None or r > best[1]:
            best = shift,r
    return best


def window(ups, start, count):
    """Index of the first update after start, given count updates and spare ones on both sides."""
    first = next((i for i,(t,_) in enumerate(ups) if t > start),None)
    need(first is not None and first+count <= len(ups) and ups[first][0]-start <= 1.05, 'window coverage')
    return first
