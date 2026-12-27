"""Should a project build use Ninja's --log-priority? Offline, reads one file.

python3 -IBS check.py BUILD_DIR/.ninja_log [--same-work] [--memory-measured]

Says "ordinary" unless every condition holds. It never runs or changes a build.
  --same-work        you confirm that neither the logged builds nor the next one
                     take results from a compiler cache, and that the next one
                     is a full build with the same settings
  --memory-measured  you measured a priority build at the planned job count and
                     its peak fits the memory budget
"""
import sys

TOLERANCE_MS = 100   # one build's entries agree within 2 ms in 42 real logs
FULL = 0.90          # share of known outputs that makes a build "full"
IDLE = 0.10          # least avoidable time in that build
AGREE = 1.5          # repeated times may differ by this factor
CONFLICT = 0.10      # share of work that may break AGREE
QUICK = 0.10         # an object this far below the average looks like a
QUICK_SHARE = 0.05   # cache hit; this share of them is too many
MAX_BYTES = 8 << 20


class Entry:
    __slots__ = ("start", "end", "origin", "output", "hash", "build")

    def __init__(self, line):
        start, end, mtime, self.output, self.hash = line.split("\t")
        self.start, self.end = int(start), int(end)
        if self.end < self.start or self.start < 0 or int(mtime) <= 0:
            raise ValueError("bad times")
        # 1.13.2 logs the clock time a command started, so this is when its
        # Ninja process started. Restat rules may log up to `ms` later.
        self.origin = int(mtime) / 1e6 - self.start
        self.build = None

    @property
    def ms(self):
        return self.end - self.start


def parse(text):
    lines = text.splitlines()
    if not lines or lines[0] != "# ninja log v7":
        raise ValueError("not a version 7 log")
    entries = [Entry(line) for line in lines[1:] if line]
    if not entries:
        raise ValueError("no entries")
    return entries


def split_builds(entries):
    """Group entries by the Ninja process that wrote them, oldest first."""
    builds = []
    for e in sorted(entries, key=lambda e: e.origin):
        for b in reversed(builds):
            late = e.origin - b[0].origin
            # Another process can only start after this build's last command.
            if late <= TOLERANCE_MS or (late <= e.ms + TOLERANCE_MS
                                        and late < max(x.end for x in b)):
                b.append(e)
                break
        else:
            builds.append([e])
    for b in builds:
        for e in b:
            e.build = b
    return builds


def commands(entries):
    """One entry per command. Its outputs share times and command hash."""
    return list({(e.origin, e.start, e.end, e.hash): e
                 for e in entries}.values())


def idle(build):
    """Avoidable share of a build: its length against the least possible for
    that work on the most jobs it had running. An upper limit on any gain."""
    run = commands(build)
    span = max(e.end for e in run) - min(e.start for e in run)
    points = sorted([(e.start, 1) for e in run] + [(e.end, -1) for e in run])
    jobs = now = 0
    for _, step in points:
        now += step
        jobs = max(jobs, now)
    least = max(sum(e.ms for e in run) / max(jobs, 1), max(e.ms for e in run))
    return (1 - least / span if span else 0.0), jobs


def quick(run):
    """Share of object files made in a small fraction of the average time."""
    times = [e.ms for e in run if e.output.endswith((".o", ".obj"))]
    limit = QUICK * sum(times) / max(len(times), 1)
    return sum(t < limit for t in times) / max(len(times), 1)


def study(text):
    """Facts from the log that the rules use."""
    entries = parse(text)
    builds = split_builds(entries)
    latest = {e.output: e for e in entries}      # later lines win, as in Ninja
    full = [b for b in builds
            if len({e.output for e in b}) >= FULL * len(latest)]
    facts = {"builds": len(builds), "full_builds": len(full),
             "outputs": len(latest), "idle": 0.0, "jobs": 0,
             "from_newest_full": 0.0, "conflict": 1.0, "confirmed": 0.0,
             "quick": quick(commands(latest.values()))}
    if not full:
        return facts
    facts["idle"], facts["jobs"] = idle(full[-1])
    older = {}
    for e in entries:
        older.setdefault(e.output, []).append(e)
    total = conflict = confirmed = same = 0
    for now in commands(latest.values()):
        past = [e for e in older[now.output] if e.build is not now.build]
        work = max(e.ms for e in [now, *past])
        close = [e.hash == now.hash
                 and max(e.ms, 1) <= AGREE * max(now.ms, 1)
                 and max(now.ms, 1) <= AGREE * max(e.ms, 1) for e in past]
        total += work
        conflict += work * (not all(close))
        confirmed += work * (bool(close) and all(close))
        same += work * (now.build is full[-1])
    if total:
        facts.update(conflict=conflict / total, confirmed=confirmed / total,
                     from_newest_full=same / total)
    return facts


def decide(text, same_work=False, memory_measured=False):
    try:
        facts = study(text)
    except (ValueError, OverflowError) as err:
        return "ordinary", ["the log cannot be used: %s" % err], {}
    why = []
    if not facts["full_builds"]:
        why.append("no single build in the log covers the project")
    elif facts["idle"] < IDLE:
        why.append("that build left little idle time, or was already "
                   "prioritized")
    if facts["full_builds"] and facts["conflict"] > CONFLICT:
        why.append("repeated commands changed or took very different times")
    if facts["quick"] > QUICK_SHARE:
        why.append("many objects were made very quickly, as cache hits are")
    if not same_work:
        why.append("nobody confirmed that the work is the same and uncached")
    if not memory_measured:
        why.append("no measured memory peak for a priority build")
    return ("ordinary" if why else "offer"), why, facts


def main(args):
    paths = [a for a in args if not a.startswith("--")]
    flags = set(args) - set(paths)
    if len(paths) != 1 or flags - {"--same-work", "--memory-measured"}:
        sys.exit(__doc__)
    with open(paths[0], "rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        print("ordinary\n- the log is too large for this check")
        return
    answer, why, facts = decide(data.decode("utf-8", "replace"),
                                "--same-work" in flags,
                                "--memory-measured" in flags)
    print("\n- ".join([answer, *why]))
    if facts:
        print("  " + ", ".join("%s %s" % (k, round(v, 3))
                               for k, v in facts.items()))


if __name__ == "__main__":
    main(sys.argv[1:])
