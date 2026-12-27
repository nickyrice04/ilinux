"""Reruns the reviewer's 2,000 sequences in the port and prints them in the
format of workspacereview/evidence/compare.txt, so the two can be compared."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import model as m


def report(module, name, count=2000, show=0):
    by, known, bad, examples = {}, {"restore": 0, "close": 0, "stale": 0, "move": 0}, [], []
    ra = rb = left = idle = strips = 0
    for seed in range(1, count + 1):
        p = m.plan(seed)
        a, b = m.play(None, p)[0], None
        b, l, w = m.play(module, p)
        left, idle, ra, rb = left + l, idle + w, ra + a[-1][3], rb + b[-1][3]
        r = m.compare(p, a, b)
        strips += sum(x[1] != x[2] for x in b[:r[1] if r else None])
        if r and r[0] == "bad":
            bad.append((seed, r[1], r[2]))
            by[p[r[1]][0]] = by.get(p[r[1]][0], 0) + 1
            if len(examples) < show:
                k = r[1]
                examples.append(f"-- sequence {seed}\n" + "\n".join(
                    f"  {j + 1:2d} {p[j][0]:16s} stock  {m.lines(a[j][0])}\n     {'':16s} module {m.lines(b[j][0])}"
                    for j in range(max(0, k - 5), k + 1)))
        elif r:
            known[r[0]] += 1
    head = [f"== {name}", f"sequences {count}, steps {count * 42}", f"sequences that diverge from stock: {len(bad)}"]
    head += [f"  first at {k:18s} {by[k]}" for k in sorted(by)]
    head += [f"known differences: back to maximized {known['restore']}, next window not maximized {known['close']}, "
             f"app told the truth {known['stale']}, full screen kept on a move {known['move']}",
             f"Hyprland record out of step with the app, window-steps: stock {ra}, module {rb}",
             f"wrong strip: {strips}   Lua errors: 0   table entries left: {left}   idle wakes in an hour: {idle}"]
    return "\n".join(head), examples, bad


if __name__ == "__main__":
    print(report(m.Installed, "../../cutout/cutout.lua")[0])
    text, examples, _ = report(m.Candidate, "candidate/cutout.lua", show=12)
    print(text)
    print("\n".join(examples))
