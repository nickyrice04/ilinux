#!/usr/bin/env python3
"""Count loads that put different code at a device address the firmware already read.

A model of the driver's memory reuse, not a measurement. It follows h16_map(),
h16_take_spare(), h16_give_back(), h16_spares_trim() and the address search of
the chosen build, whose limits it reads from the saved source. An exposed load
puts code where the firmware read other code, weights or sections since it
booted, which linux PR 7437 found can make H17 firmware assert. It is not a
predicted failure: on hardware only some exposed loads failed. Two milder cases
are counted apart: sections that moved over other sections (57 such loads passed
there) and code over a former input or output, which nobody has reported on.

  python3 -I -B reuse_model.py [--build 58]
"""
import random
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import anelimits  # noqa: E402

PAGE = 16 << 10
IDLE_GAP_S = 2.6  # the pause that avoided the fault in PR 7437's report


class Engine:
    def __init__(self, limits, fixed):
        self.window = limits["window_bytes"][0]
        self.slots, self.keep, self.keep_bytes = limits["spares"][0]
        self.records = limits["records"][0]
        self.fixed = fixed  # PR 7437: match contents, search onwards from the last address
        self.used = []      # sorted (start, size) of mapped ranges
        self.spares = []    # (start, size, write, content), oldest first
        self.seen = {}      # page address -> code, weights or section the firmware read there
        self.data = set()   # page addresses that held a surface
        self.next = 0
        self.loaded = 0

    def _search(self, size, start):
        at = start
        for s, n in self.used:
            if s + n <= at:
                continue
            if s - at >= size:
                break
            at = s + n
        return at if at + size <= self.window else None

    def _map(self, size):
        at = self._search(size, self.next if self.fixed else 0)
        if at is None and self.fixed:
            at = self._search(size, 0)
        if at is None:
            raise MemoryError("the address window is full")
        self.used = sorted(self.used + [(at, size)])
        self.next = at + size
        return at

    def _take(self, size, write, content):
        for i, (at, n, w, held) in enumerate(self.spares):
            if n == size and w == write and not (self.fixed and content and held != content):
                del self.spares[i]
                return at
        return self._map(size)

    def load(self, program):
        """program: (kind, size, write, content) regions in mapping order.

        Returns (handle, effect): "exposed", "sections", "over surface" or None.
        """
        if self.loaded >= self.records:
            raise MemoryError("no free program record")
        self.loaded += 1
        found, regions = set(), []
        for kind, size, write, content in program:
            at = self._take(size, write, content)
            regions.append((kind, (at, size, write, content)))
            for page in range(at, at + size, PAGE):
                if kind == "surface":
                    self.data.add(page)
                    continue
                now = (content, page - at)
                if self.seen.get(page, now) != now:
                    found.add("exposed" if kind == "code" else "sections")
                elif kind == "code" and page in self.data and page not in self.seen:
                    found.add("over surface")
                self.seen[page] = now
        return regions, next((e for e in ("exposed", "over surface", "sections") if e in found), None)

    def close(self, regions, mapped=False):
        """Mapped or exported surfaces come back last, from h16_export_work()."""
        self.loaded -= 1
        late = [r for kind, r in regions if mapped and kind == "surface"]
        for region in [r for kind, r in regions if not (mapped and kind == "surface")] + late:
            if len(self.spares) < self.slots:
                self.spares.append(region)
            else:
                self.used.remove(region[:2])
        while self.spares and (len(self.spares) > self.keep or
                               sum(s[1] for s in self.spares) > self.keep_bytes):
            self.used.remove(self.spares.pop(0)[:2])

    def idle(self):
        """The engine powers off, so the firmware restarts and remembers nothing."""
        self.seen.clear()
        self.data.clear()


def program(name, code_pages, surface_pages=2):
    """Input, output, input, code, then the four sections: the order of the kernel's add128 fixture."""
    size = surface_pages * PAGE
    return [("surface", size, False, None), ("surface", size, True, None), ("surface", size, False, None),
            ("code", code_pages * PAGE, False, name + ":code")] + \
        [("section", PAGE, False, f"{name}:section{i}") for i in range(4)]


def run(limits, trace, policy, fixed=False, mapped=False):
    e = Engine(limits, fixed)
    held, loads, wait, most = {}, 0, 0.0, 0
    effects = dict.fromkeys(("exposed", "over surface", "sections"), 0)
    for i, (name, prog) in enumerate(trace):
        if policy == "keep loaded" and name in held:
            continue
        if policy == "pause" and i:
            e.idle()
            wait += IDLE_GAP_S
        handle, bad = e.load(prog)
        loads, most = loads + 1, max(most, e.loaded)
        if bad:
            effects[bad] += 1
        if policy == "keep loaded":
            held[name] = handle
        else:
            e.close(handle, mapped)
    return {"uses": len(trace), "loads": loads, "added_wait_s": round(wait, 1), "held": most, **effects}


def traces():
    rng = random.Random(7437)
    same = [(f"p{i}", program(f"p{i}", 8)) for i in range(4)]
    # Up to 64 MiB of code and weights each, so the 128 MiB pool overflows and addresses are freed.
    mixed = [(f"m{i}", program(f"m{i}", int(2 ** rng.uniform(0, 12)), rng.randrange(1, 5))) for i in range(57)]
    return {"one addition, 20 uses": [("add", program("add", 2))] * 20,
            "one addition, all regions 16 KiB, 20 uses": [("tiny", program("tiny", 1, 1))] * 20,
            "4 programs in turn, 57 uses": [same[i % 4] for i in range(57)],
            "57 programs of mixed size, twice": mixed * 2}


def main(argv):
    label = argv[argv.index("--build") + 1] if "--build" in argv else "58"
    limits = anelimits.rules(anelimits.Source(anelimits.BUILDS / label))
    print(f"Model only, limits from build {label}\n")
    print("| Workload | Policy | Loads | Exposed | Code over a surface | Sections only | Added wait | Held |\n"
          "|---|---|---|---|---|---|---|---|")
    cases = (("load per use, copied buffers", "load per use", False, False),
             ("load per use, mapped buffers", "load per use", False, True),
             ("pause, mapped buffers", "pause", False, True), ("keep loaded", "keep loaded", False, True),
             ("load per use, mapped, PR 7437 driver", "load per use", True, True))
    for title, trace in traces().items():
        for name, policy, fixed, mapped in cases:
            r = run(limits, trace, policy, fixed, mapped)
            print(f"| {title} | {name} | {r['loads']} | {r['exposed']} | {r['over surface']} | "
                  f"{r['sections']} | {r['added_wait_s']} s | {r['held']} |")


if __name__ == "__main__":
    main(sys.argv)
