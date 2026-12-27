#!/usr/bin/env python3
"""Analyse an ftrace text dump of a suspend attempt.

Input is the "trace" file of a tracing instance that recorded the
power:suspend_resume, power:device_pm_callback_start/end and printk:console
events, typically the read-only copy of the previous boot's persistent buffer
(instances/eyeprev/trace). Reports the PM phases begun and never ended, every
device callback that started without an end (the hang candidates), the
slowest callbacks, and the last kernel messages, which printk:console keeps
even while consoles are suspended.

--sleepgraph FILE writes a copy with the stamp line the kernel's
tools/power/pm-graph/sleepgraph.py needs to draw an HTML timeline offline
(sleepgraph -ftrace FILE -o out.html).
"""
import argparse
import json
import re
import sys
import time

LINE = re.compile(r"^\s*(?P<task>.+?)-(?P<pid>\d+)\s+(?:\(\s*[-\d]+\)\s+)?\[(?P<cpu>\d+)\]\s+"
                  r"(?P<flags>\S{4,5})\s+(?P<ts>\d+\.\d+): (?P<event>[\w:]+): (?P<rest>.*)$")
START = re.compile(r"^(?P<drv>\S*) (?P<dev>.+?), parent: (?P<parent>.*?), "
                   r"(?P<ops>.*?)\[(?P<verb>\w+)\]$")
END = re.compile(r"^(?P<drv>\S*) (?P<dev>.+?), err=(?P<err>-?\d+)$")
PHASE = re.compile(r"^(?P<action>\S+)\[(?P<val>\d+)\] (?P<what>begin|end)$")
DPM_PHASES = {"dpm_prepare", "dpm_suspend", "dpm_suspend_late", "dpm_suspend_noirq",
              "dpm_resume_noirq", "dpm_resume_early", "dpm_resume", "dpm_complete"}


def parse(lines):
    """Yield (ts, cpu, pid, event, fields) for the events we understand."""
    for line in lines:
        if line.startswith("#"):
            continue
        m = LINE.match(line.rstrip("\n"))
        if not m:
            continue
        ev, rest = m["event"], m["rest"]
        base = (float(m["ts"]), int(m["cpu"]), int(m["pid"]))
        if ev == "device_pm_callback_start":
            f = START.match(rest)
            if f:
                yield (*base, "start", f.groupdict())
        elif ev == "device_pm_callback_end":
            f = END.match(rest)
            if f:
                yield (*base, "end", f.groupdict())
        elif ev == "suspend_resume":
            f = PHASE.match(rest)
            if f:
                yield (*base, "phase", f.groupdict())
        elif ev == "console":
            yield (*base, "console", {"text": rest})


def analyze(lines, tail=25):
    open_cb = {}          # (drv, dev) -> start record
    done = []
    phases = []           # stack of open phases
    phase_log = []
    console = []
    last_ts = 0.0
    n_start = n_end = orphans = 0
    for ts, cpu, pid, kind, f in parse(lines):
        last_ts = max(last_ts, ts)
        cur = next((p["action"] for p in reversed(phases) if p["action"] in DPM_PHASES), None)
        if kind == "start":
            n_start += 1
            open_cb[(f["drv"], f["dev"])] = {**f, "ts": ts, "cpu": cpu, "pid": pid, "phase": cur}
        elif kind == "end":
            n_end += 1
            s = open_cb.pop((f["drv"], f["dev"]), None)
            if s is None:
                orphans += 1
                continue
            done.append({**s, "err": int(f["err"]), "dur_ms": round((ts - s["ts"]) * 1000, 3)})
        elif kind == "phase":
            phase_log.append((ts, f["action"], f["what"]))
            if f["what"] == "begin":
                phases.append({"action": f["action"], "ts": ts})
            else:
                for i in range(len(phases) - 1, -1, -1):
                    if phases[i]["action"] == f["action"]:
                        del phases[i]
                        break
        else:
            console.append((ts, f["text"]))
    res = {
        "events": {"start": n_start, "end": n_end, "orphan_ends": orphans,
                   "phases": len(phase_log), "console": len(console)},
        "last_ts": last_ts,
        "open_phases": [{"action": p["action"], "since_s": round(last_ts - p["ts"], 3)}
                        for p in phases],
        "open_callbacks": [{"drv": s["drv"], "dev": s["dev"], "parent": s["parent"],
                            "ops": s["ops"].strip(), "verb": s["verb"], "phase": s["phase"],
                            "pid": s["pid"], "cpu": s["cpu"],
                            "age_s": round(last_ts - s["ts"], 3)}
                           for s in sorted(open_cb.values(), key=lambda s: s["ts"])],
        "errors": [{"drv": d["drv"], "dev": d["dev"], "verb": d["verb"], "err": d["err"]}
                   for d in done if d["err"]],
        "slowest": [{"drv": d["drv"], "dev": d["dev"], "phase": d["phase"],
                     "ops": d["ops"].strip(), "verb": d["verb"], "dur_ms": d["dur_ms"]}
                    for d in sorted(done, key=lambda d: -d["dur_ms"])[:15]],
        "last_phases": [f"{t:.6f} {a} {w}" for t, a, w in phase_log[-12:]],
        "console_tail": [f"{t:.6f} {x}" for t, x in console[-tail:]],
    }
    return res


def report(r):
    out = [f"{r['events']['start']} callback starts, {r['events']['end']} ends, "
           f"{r['events']['phases']} phase events, {r['events']['console']} console lines; "
           f"last event at {r['last_ts']:.6f}"]
    if r["open_phases"]:
        out.append("phases begun and never ended: " + ", ".join(
            f"{p['action']} ({p['since_s']} s)" for p in r["open_phases"]))
    if r["open_callbacks"]:
        out.append("callbacks that never returned:")
        out += [f"  {c['drv']} {c['dev']} (parent {c['parent']}) {c['phase']} {c['ops']} "
                f"[{c['verb']}] pid {c['pid']} cpu{c['cpu']}, {c['age_s']} s before the end of the trace"
                for c in r["open_callbacks"]]
    else:
        out.append("no callback left open")
    if r["errors"]:
        out.append("callbacks that returned errors:")
        out += [f"  {e['drv']} {e['dev']} [{e['verb']}] err={e['err']}" for e in r["errors"]]
    out.append("slowest callbacks:")
    out += [f"  {d['dur_ms']:10.3f} ms {d['drv']} {d['dev']} {d['phase']} {d['ops']} [{d['verb']}]"
            for d in r["slowest"]]
    out.append("last phase events:")
    out += ["  " + x for x in r["last_phases"]]
    out.append("last kernel messages (printk:console):")
    out += ["  " + x for x in r["console_tail"]]
    return "\n".join(out)


def sleepgraph_copy(src_lines, dst, host="j716c", mode="freeze", kernel="unknown"):
    stamp = time.strftime("%m%d%y-%H%M%S")
    with open(dst, "w") as f:
        f.write(f"# suspend-{stamp} {host} {mode} {kernel}\n")
        f.writelines(src_lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("trace")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--tail", type=int, default=25)
    ap.add_argument("--sleepgraph", metavar="FILE")
    ap.add_argument("--kernel", default="unknown")
    a = ap.parse_args()
    with open(a.trace, errors="replace") as f:
        lines = f.readlines()
    r = analyze(lines, a.tail)
    if a.sleepgraph:
        sleepgraph_copy(lines, a.sleepgraph, kernel=a.kernel)
    print(json.dumps(r, indent=1) if a.json else report(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
