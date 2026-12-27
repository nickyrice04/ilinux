#!/usr/bin/env python3
"""Offline comparison of ways to give up background tabs before RAM runs out.

Synthetic tabs and jobs only. Reads nothing from the running system.
Facts taken from source are marked SRC, saved readings SAVED, guesses ASSUMED.
"""
import json
import sys

TOTAL = 125023              # SAVED headroom sample, MiB
BASE = 125023 - 113050      # SAVED used memory in that sample, held constant
ADJ_USER = 200              # SAVED every user process, limits/v1/AUDIT.md
ADJ_TAB = 300               # SRC content_constants.cc kLowestRendererOomScore
LOW = TOTAL * 5 // 100      # headroom.py's proposed 5% line
STALL = 1024                # ASSUMED free memory at which stalls start
STEP = 1                    # seconds
FASTEST = 2000              # ASSUMED growth in MiB/s that the relaxed checks must still catch
HORIZON = 15                # growth-aware plan: act this many seconds before RAM would run out
RENOTIFY = 5                # SRC kRenotifyVotePeriod, one tab per notice
SAVER = 4 * 3600            # SRC Memory Saver, medium


def badness(rss, adj, total=TOTAL):
    """SRC mm/oom_kill.c oom_badness, in MiB instead of pages, no swap."""
    return rss + adj * total / 1000


def tabs():
    """40 made-up tabs, 60 to 1,400 MiB, last used 0 s to about 9.8 h ago."""
    out = []
    for i in range(40):
        out.append({"id": i, "mib": 60 + (i * 137) % 640, "age": i * 900,
                    "active": i == 0, "audible": i in (3, 17),
                    "form": i in (8, 22, 35), "pinned": i in (5, 11, 30),
                    "state": "live"})
    out[0]["mib"] = 1400
    return out


BROWSER = sum(t["mib"] for t in tabs())
ROOM = TOTAL - BASE - BROWSER

# procs: separate processes sharing the growth. peak None: never stops.
CASES = {
    "healthy": {"procs": 1, "rate": 0, "peak": 0, "secs": 3600},
    "slow, 10 programs": {"procs": 10, "rate": 40, "peak": ROOM + 3000, "secs": 3600},
    "quick, 10 programs": {"procs": 10, "rate": 1000, "peak": ROOM + 3000, "secs": 600},
    "one large job": {"procs": 1, "rate": 300, "peak": ROOM + 3000, "secs": 900},
    "nearly full, fits": {"procs": 10, "rate": 300, "peak": ROOM - 5000, "secs": 900},
    "quick, fits": {"procs": 10, "rate": 1000, "peak": ROOM - 8000, "secs": 600},
    "incident speed": {"procs": 1, "rate": 5900, "peak": None, "secs": 60},
}
PLANS = ("as shipped", "memory saver", "extension", "mac-style notice", "target",
         "target on stall", "growth-aware", "target, relaxed")


def guarded(t):
    """SRC URGENT and PROACTIVE refuse these. EXTERNAL refuses none of them."""
    return t["active"] or t["audible"] or t["form"] or t["pinned"]


def run(plan, case, phase=0, stall=STALL, over=None):
    """phase shifts the check times. over replaces the MiB by which a job exceeds the room."""
    c = dict(CASES[case])
    if over is not None:
        c["peak"] = ROOM + over
    last, due = None, phase
    ts = tabs()
    jobs = [0.0] * c["procs"]
    r = {"discarded": 0, "discarded_mib": 0, "forms_discarded": 0, "tabs_killed": 0,
         "forms_killed": 0, "active_killed": False, "jobs_killed": 0, "checks": 0,
         "first_discard_s": None, "min_free_mib": TOTAL}

    def live():
        return [t for t in ts if t["state"] == "live"]

    def free():
        return TOTAL - BASE - sum(t["mib"] for t in live()) - sum(j for j in jobs if j > 0)

    def drop(t, now):
        t["state"] = "discarded"
        r["discarded"] += 1
        r["discarded_mib"] += t["mib"]
        r["forms_discarded"] += t["form"]
        if r["first_discard_s"] is None:
            r["first_discard_s"] = now

    def oldest(allow):
        c2 = [t for t in live() if allow(t)]
        return max(c2, key=lambda t: t["age"]) if c2 else None

    for now in range(0, c["secs"], STEP):
        alive = [i for i, j in enumerate(jobs) if j >= 0]
        used = sum(jobs[i] for i in alive)
        if alive and (c["peak"] is None or used < c["peak"]):
            add = c["rate"] * STEP
            if c["peak"] is not None:
                add = min(add, c["peak"] - used)
            for i in alive:
                jobs[i] += add / len(alive)
        r["min_free_mib"] = min(r["min_free_mib"], max(0, round(free())))
        # The kernel acts first: memory requests do not wait for a browser timer.
        while free() <= 0:
            who = [(badness(t["mib"], ADJ_TAB), 1, t["id"]) for t in live()]
            who += [(badness(j, ADJ_USER), 0, i) for i, j in enumerate(jobs) if j > 0]
            if not who:
                break
            _, is_tab, i = max(who)
            if is_tab:
                t = ts[i]
                t["state"] = "killed"
                r["tabs_killed"] += 1
                r["forms_killed"] += t["form"]
                r["active_killed"] |= t["active"]
            else:
                jobs[i] = -1.0
                r["jobs_killed"] += 1
        for t in live():
            if not t["active"]:
                t["age"] += STEP
        if plan == "memory saver":
            for t in live():
                if t["age"] >= SAVER and not guarded(t):
                    drop(t, now)
        elif plan == "extension" and (now + phase) % 30 == 0:
            r["checks"] += 1
            while free() < LOW:
                t = oldest(lambda t: not (t["active"] or t["audible"] or t["pinned"]))
                if not t:
                    break
                drop(t, now)
        elif plan == "mac-style notice" and (now + phase) % RENOTIFY == 0:
            r["checks"] += 1
            if free() < LOW:
                t = oldest(lambda t: not guarded(t))
                if t:
                    drop(t, now)
        elif plan in ("target", "target on stall"):
            line = LOW if plan == "target" else stall
            if plan == "target":
                if (now + phase) % RENOTIFY:
                    continue
                r["checks"] += 1
            elif (now + phase) % 2:       # SRC psi.rst: 2 s window without privilege
                continue
            if free() < line:
                while free() < LOW:
                    t = oldest(lambda t: not guarded(t))
                    if not t:
                        break
                    drop(t, now)
        elif plan == "target, relaxed" and now >= due:
            r["checks"] += 1
            if free() < LOW:
                while free() < LOW:
                    t = oldest(lambda t: not guarded(t))
                    if not t:
                        break
                    drop(t, now)
            due = now + int(min(60, max(RENOTIFY, (free() - LOW) / FASTEST)))
        elif plan == "growth-aware" and (now + phase) % RENOTIFY == 0:
            r["checks"] += 1
            f = free()
            rate = max(0.0, (last - f) / RENOTIFY) if last is not None else 0.0
            if f < rate * HORIZON:
                while free() < max(LOW, rate * HORIZON):
                    t = oldest(lambda t: not guarded(t))
                    if not t:
                        break
                    drop(t, now)
            last = free()
    r["checks_per_hour"] = round(r.pop("checks") * 3600 / c["secs"])
    return r


def lost(r):
    """Count what the owner would notice as a failure, as opposed to a reload."""
    return r["tabs_killed"] + r["jobs_killed"] + r["forms_discarded"]


def sweep():
    """How far each result depends on check timing and on my own guesses."""
    out = {"check_timing": {}, "stall_line": {}, "overshoot": {}}
    for case in ("slow, 10 programs", "quick, 10 programs", "one large job"):
        for p, n in (("extension", 30), ("mac-style notice", 5), ("target", 5), ("growth-aware", 5),
                     ("target, relaxed", 60)):
            bad = [lost(run(p, case, phase=k)) for k in range(n)]
            out["check_timing"].setdefault(case, {})[p] = "%d of %d timings lose nothing" % (bad.count(0), n)
        out["stall_line"][case] = {str(m): lost(run("target on stall", case, stall=m))
                                   for m in (256, 1024, 2048, 4096)}
        out["overshoot"][case] = {p: max([o for o in range(1000, 16001, 1000)
                                          if lost(run(p, case, over=o)) == 0] or [0])
                                  for p in PLANS}
    return out


def table():
    return {case: {p: run(p, case) for p in PLANS} for case in CASES}


def main():
    out = {"inputs": {"total_mib": TOTAL, "base_mib": BASE, "tabs": 40, "browser_mib": BROWSER,
                      "low_line_mib": LOW, "stall_line_mib": STALL,
                      "tab_handicap_mib": round((ADJ_TAB - ADJ_USER) * TOTAL / 1000)},
           "results": table(), "sweep": sweep()}
    if len(sys.argv) == 3 and sys.argv[1] == "--save":
        with open(sys.argv[2], "w") as f:
            json.dump(out, f, indent=1)
    print(json.dumps(out["inputs"]))
    for case, rows in out["results"].items():
        print("\n" + case)
        for p, r in rows.items():
            print("  %-17s discard %2d (%5d MiB, forms %d, first %s) | killed tabs %2d forms %d active %s jobs %d | min free %d | checks/h %d" % (
                p, r["discarded"], r["discarded_mib"], r["forms_discarded"], r["first_discard_s"],
                r["tabs_killed"], r["forms_killed"], r["active_killed"], r["jobs_killed"],
                r["min_free_mib"], r["checks_per_hour"]))
    print(json.dumps(out["sweep"], indent=1))


if __name__ == "__main__":
    main()
