"""Blind comparison of four rules on invented logs, and a replay of the
published receipts. python3 -IBS evaluate.py > results.json

The rules see only log text. The truth comes from the ordering model in
../ninjareview using the real durations of the NEXT build. Invented workloads:
these are model estimates. Receipts are read, never changed.
"""
import hashlib
import json
import pathlib
import random
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "ninjareview/model")]
import check  # noqa: E402
import study as shapes  # noqa: E402
from plan import Graph, proposed, run, stock  # noqa: E402

USEFUL = 5.0         # percent; the project's own acceptance limit
JOBS = 12


def write(entries_by_build, clock=1_797_930_000_000):
    """Log text for builds given as lists of (start, end, output, hash)."""
    lines = ["# ninja log v7"]
    for build in entries_by_build:
        for start, end, output, digest in sorted(build, key=lambda x: x[1]):
            lines.append("%d\t%d\t%d\t%s\t%s" % (
                start, end, (clock + start) * 1_000_000, output, digest))
        clock += max(x[1] for x in build) + 60_000
    return "\n".join(lines) + "\n"


def make_graph(seed, times, log=None, only=None):
    """The seeded workload with this build's times. Same graph every call."""
    r = random.Random(seed)
    kind = seed % 3
    if kind == 0:
        g = shapes.flat(r, shapes.exact)
    elif kind == 1:
        g = shapes.project(r, shapes.exact)
    else:                                    # even work, little to gain
        g = Graph()
        names = ["o%d" % i for i in range(60)]
        for n in names:
            g.add(n, dur=r.randint(900, 1100))
        g.add("all", names, phony=True)
    for e in g.edges:
        e.log = None if log is None else log.get(e.name)
        if not e.phony:
            e.dur = max(1, int(times(e.name, e.dur)))
            e.touched = only is None or e.name in only
    return g


def rows(plan, digest="a"):
    return [(a, b, e.name, digest) for a, b, e in plan.trace]


def scenario(name, seed):
    """Return the log text, whether a truthful user would confirm the work is
    the same and uncached, and the real gain of priority in the next build."""
    r = random.Random("%s/%d" % (name, seed))
    fixed = {}

    def noise(n, d):
        return d * r.uniform(.85, 1.2)

    hits = r.choice((.03, .1, .5, .9))

    def cached(n, d):                        # a hit costs a few milliseconds
        if fixed.setdefault(n, r.random() < hits):
            return r.randint(3, 40)
        return d * r.uniform(.85, 1.2)

    def changed(n, d):                       # new code or flags, same names
        return d * fixed.setdefault(n, r.choice((1, 1, 1, .3, 2, 3)))

    def full(times):
        return rows(run(lambda: make_graph(seed, times), stock, JOBS))

    def part(times, share=.15):
        names = [e.name for e in make_graph(seed, times).edges if not e.phony]
        only = set(r.sample(names, max(1, int(share * len(names)))))
        return rows(run(lambda: make_graph(seed, times, only=only), stock, JOBS))
    same, truth = True, noise
    if name == "one full build":
        builds = [full(noise)]
    elif name == "two full builds":
        builds = [full(noise), full(noise)]
    elif name == "full, then small edits":
        builds = [full(noise)] + [part(noise) for _ in range(r.randint(2, 6))]
    elif name == "only partial builds":
        builds = [part(noise, .5) for _ in range(3)]
    elif name == "last build partly cached":
        builds, same = [full(noise), full(cached)], False
    elif name == "only a cached build":
        builds, same = [full(cached)], False
    elif name == "two cached builds":
        builds, same = [full(cached), full(cached)], False
    elif name == "project changed since":
        builds, same, truth = [full(noise)], False, changed
    elif name == "user wrong about cache":   # hits nobody noticed
        builds = [full(cached)]
    # one draw of the next build's times, shared by both orders
    base = {e.name: e.dur for e in make_graph(seed, lambda n, d: d).edges}
    actual = {n: truth(n, d) for n, d in base.items()}
    builds = [[(a, b, n if n.startswith(("gen", "lib", "exe", "link"))
                else n + ".o", h) for a, b, n, h in x] for x in builds]
    text = write(builds)
    log = {x[2].removesuffix(".o"): x[1] - x[0] for b in builds for x in b}

    def finish(weigh):
        return run(lambda: make_graph(seed, lambda n, d: actual[n], log),
                   weigh, JOBS).makespan
    return text, same, 100 * (1 - finish(proposed) / finish(stock))


SCENARIOS = ("one full build", "two full builds", "full, then small edits",
             "only partial builds", "last build partly cached",
             "only a cached build", "two cached builds",
             "project changed since", "user wrong about cache")


def rules(text, same):
    f = check.study(text)
    busy = f["full_builds"] > 0 and f["idle"] >= check.IDLE
    return {
        "any log": True,
        "one build": busy and f["from_newest_full"] >= check.FULL,
        "two builds agree": busy and f["confirmed"] >= check.FULL,
        "log checks only": check.decide(text, True, True)[0] == "offer",
        "log checks and user": check.decide(text, same, True)[0] == "offer"}


def score(seeds):
    table = {}
    for name in SCENARIOS:
        for seed in seeds:
            text, same, gain = scenario(name, seed)
            for rule, offer in rules(text, same).items():
                t = table.setdefault(rule, {}).setdefault(name, dict.fromkeys(
                    ("cases", "useful", "offers", "false_offers", "slower",
                     "missed"), 0))
                t["cases"] += 1
                t["useful"] += gain >= USEFUL
                t["offers"] += offer
                t["false_offers"] += offer and gain < USEFUL
                t["slower"] += offer and gain < -0.5
                t["missed"] += (not offer) and gain >= USEFUL
    for rule in table.values():
        rule["total"] = {k: sum(t[k] for t in rule.values())
                         for k in next(iter(rule.values()))}
    return table


# --- published receipts: real logs, real times, real memory peaks ---

def receipts():
    root = HERE.parent / "qos/ninja"
    sets = {}

    def load(path):
        d = json.loads(path.read_text())
        job = d["run"]["jobs"][0]
        return {"log": job["result"]["log"], "s": job["result"]["seconds"],
                "mib": job["finished"]["usage"]["memory.peak"] / 2**20,
                "file": str(path.relative_to(root))}
    skip = "20261222-041322-AC-846df1"       # rejected by the owner's audit
    for title, train, folder, pattern, off, on in (
            ("48 kernel objects", "evidence/20261222-034049-train-P-c4d5ff",
             "evidence", "*-compare-*", "D", "L"),
            ("Ninja project", "project/evidence/20261222-040904-P-a8a4ac",
             "project/evidence", "*-[AC][AC]-*", "A", "C"),
            ("Ninja project, budget", "project/evidence/20261222-040904-P-a8a4ac",
             "project/budget/evidence", "*-[ABCD]*-*", "A", "BDC")):
        history = load(root / train / "0-P.json")
        blocks = []
        for folder_ in sorted((root / folder).glob(pattern)):
            if folder_.name != skip:
                blocks.append({f.stem[-1]: load(f)
                               for f in folder_.glob("[0-9]-*.json")})
        sets[title] = (history, blocks, off, on)
    return sets


def replay():
    out = {}
    for title, (history, blocks, off, on) in receipts().items():
        first = check.study(history["log"])
        texts = [r["log"] for b in blocks for r in b.values()]
        spread = max(max(e.origin for e in x) - min(e.origin for e in x)
                     for x in map(check.parse, [history["log"], *texts]))
        ordinary = [check.study(r["log"])["idle"] for b in blocks
                    for arm, r in b.items() if arm not in on]
        # Training log followed by an ordinary run: two real full builds.
        # Each file kept its own clock, so this joins genuine lines only.
        pairs = [check.study(history["log"] + b[off]["log"].split("\n", 1)[1])
                 for b in blocks]
        arms = {}
        for arm in on:
            gain = [100 * (1 - b[arm]["s"] / b[off]["s"]) for b in blocks]
            mem = [100 * (b[arm]["mib"] / b[off]["mib"] - 1) for b in blocks]
            jobs = check.study(blocks[0][arm]["log"])["jobs"]
            arms["%s, %d jobs" % (arm, jobs)] = {
                "time_saved_percent": [round(x, 1) for x in gain],
                "build_peak_change_percent": [round(x, 1) for x in mem],
                "idle_in_its_log": [round(check.study(b[arm]["log"])["idle"], 3)
                                    for b in blocks],
                "rule_with_both_flags": check.decide(
                    history["log"], True,
                    memory_measured=max(mem) <= 0)[0]}
        out[title] = {
            "logs": 1 + len(texts),
            "training_idle": round(first["idle"], 3),
            "ordinary_idle": [round(x, 3) for x in ordinary],
            "origin_spread_ms": round(spread, 2),
            "most_quick_objects": max(check.study(t)["quick"] for t in texts),
            "two_build_confirmed": [round(p["confirmed"], 3) for p in pairs],
            "two_build_count": sorted({p["full_builds"] for p in pairs}),
            "arms": arms}
    return out


def main(first=10_000, count=150):
    digest = hashlib.sha256((HERE / "check.py").read_bytes()).hexdigest()
    return {"checker_sha256": digest, "seeds": [first, first + count],
            "useful_from_percent": USEFUL, "synthetic": score(
                range(first, first + count)), "receipts": replay()}


if __name__ == "__main__":
    print(json.dumps(main(*map(int, sys.argv[1:])), indent=1))
