"""Shrinks each remaining difference to the fewest actions that still show it."""
import pathlib
import re
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import model as m


def signature(module, p, **o):
    a, b = m.play(None, p, **o)[0], m.play(module, p, **o)[0]
    r = m.compare(p, a, b)
    if not r or r[0] != "bad":
        return None
    f = lambda t: re.match(r"([^/]+/app \w+)", t).group(1) if t else ""
    return f(a[r[1]][0].get(r[2])), f(b[r[1]][0].get(r[2])), p[r[1]][0], r[1], a[r[1]][0], b[r[1]][0]


def shrink(module, p, **o):
    want = signature(module, p, **o)
    if not want:
        return None
    p = p[:want[3] + 1]
    again = True
    while again:
        again = False
        for size in (4, 2, 1):
            i = 0
            while i < len(p):
                q = p[:i] + p[i + size:]
                s = signature(module, q, **o) if q else None
                if s and s[:3] == want[:3] and s[3] == len(q) - 1:
                    p, again = q, True
                else:
                    i += 1
    return p, signature(module, p, **o)


if __name__ == "__main__":
    for seed in (62, 72, 333, 612, 746, 856, 916, 1165, 1469, 1590, 1731, 1946):
        p, s = shrink(m.Candidate, m.plan(seed))
        print(seed, "|", " > ".join(f"{w}({n})" if w in ("Alt+Tab", "move") else w for w, n in p))
        print("     stock ", m.lines(s[4]))
        print("     module", m.lines(s[5]))
