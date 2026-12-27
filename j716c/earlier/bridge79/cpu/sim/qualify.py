"""Closed-loop qualification runs of the real service code on 58 and 79 fixtures.

    python3 -IB summit/bridge79/cpu/sim/qualify.py [--out evidence/qualify.json] [--quick]

Every number here comes from the modelled kernel and plant in world.py (see its docstring); the
programs are the real files. The output is evidence for relative behaviour (which layer acts first,
whether a fallback holds, what stage A gives up), not a hardware measurement.
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CPU = HERE.parent
sys.path.insert(0, str(HERE))
import world as W  # noqa: E402

SCRATCH = CPU / "scratch"
BASE = 2100000
STACKS = {  # label: (build, thermal program, requester program)
    "58 installed": ("58", W.WRAPPER58, W.REQUESTER58),
    "79 stage A": ("79", W.VENDOR, W.REQUESTER79),
    "79 current plan": ("79", W.VENDOR, None),
}


def make(build, thermal, requester, settle=3, **kw):
    SCRATCH.mkdir(exist_ok=True)
    w = W.World(tempfile.mkdtemp(dir=SCRATCH, prefix="q-"), build, **kw)
    W.start_thermal(w, thermal)
    if requester:
        W.start_requester(w, requester)
    w.run(settle)
    return w


def close(w):
    for name in list(w.sched.actors):
        w.sched.stop(name)
    w.cleanup()


class Meter:
    """Samples once per simulated second: effective ceilings, die, request, cooling and fast-die."""

    def __init__(self, w):
        self.w, self.rows, self.work = w, [], 0.0

    def __call__(self, w, t):
        eff = {p: int(w.pol(p, "scaling_max_freq").read_text()) for p in W.POLICIES}
        busy = {p: sum(w.load[c] for c in cpus) for p, (cpus, _) in W.POLICIES.items()}
        self.work += sum(busy[p] * eff[p] for p in eff) / 1e6  # GHz x busy cores x 1 s
        st = w.state() or {}
        self.rows.append({"t": round(t, 1), "die": round(w.t_die, 2), "eff": [eff[0], eff[6], eff[12]],
                          "cap": st.get("cap_khz"), "req": st.get("requested_khz"),
                          "cool": [w.cool_state[p] for p in W.POLICIES],
                          "fast": [w.fast_limit[p] for p in W.POLICIES], "fan": list(w.fan_target)})


def summary(w, meter, seconds):
    m = w.metrics
    rows = meter.rows
    st = w.state() or {}
    first = lambda pred: next((r["t"] for r in rows if pred(r)), None)  # noqa: E731
    return {"seconds": seconds, "max_die_c": round(m["max_die"], 2),
            "time_over_c": {str(k): round(v, 1) for k, v in m["over"].items()},
            "max_request_khz": m["max_request"],
            "mean_eff_khz": [round(sum(r["eff"][i] for r in rows) / max(len(rows), 1)) for i in range(3)],
            "work_ghz_core_s": round(meter.work, 1),
            "max_cooling_state": m["max_cool"], "first_cooling_t": m["max_cool_t"],
            "min_fast_die_khz": m["min_fast"],
            "first_manager_down_t": first(lambda r: r["cap"] is not None and r["cap"] < 1992000),
            "max_fan_target_rpm": m["max_fan_target"],
            "manager_events": st.get("events"), "final_cap_khz": st.get("cap_khz"),
            "cap_violations": m["violations"], "program_errors": {k: str(v[0]) for k, v in w.sched.errors.items()},
            "requester_states": sorted({r for _, r in w.states})}


def sustained(seconds):
    """18 busy threads for `seconds` on each stack."""
    out = {}
    for label, (build, thermal, req) in STACKS.items():
        w = make(build, thermal, req)
        try:
            meter = Meter(w)
            w.set_load(range(18))
            w.run(seconds, meter)
            out[label] = summary(w, meter, seconds)
        finally:
            close(w)
    return out


def bursts(cycles):
    """A single busy thread, 3 s on and 4 s off: where light levels matter."""
    out = {}
    for label, (build, thermal, req) in STACKS.items():
        if req is None:
            continue
        w = make(build, thermal, req)
        try:
            meter = Meter(w)
            for _ in range(cycles):
                w.set_load([3], 1.0)
                w.run(3, meter)
                w.set_load([], 0)
                w.run(4, meter)
            s = summary(w, meter, cycles * 7)
            out[label] = {k: s[k] for k in ("max_request_khz", "work_ghz_core_s", "max_die_c", "program_errors",
                                            "requester_states")}
        finally:
            close(w)
    return out


def full_ceiling(seconds):
    """`ilinux-cpu 4608` (an explicit full request, as the vendor tool allows) with 18 busy threads.
    Shows which layer acts first on 79: the kernel zone at 100 C, the manager at 106 C or the PMP.
    Warm start (die 92 C, heat sink 84 C), as after sustained use: from cold the plant needs more
    than 300 s to pass 101 C, below which the macsmc trend rule never reports "raising"."""
    out = {}
    for label, build in (("58 manager only", "58"), ("79 manager + kernel zone", "79")):
        w = make(build, W.WRAPPER58 if build == "58" else W.VENDOR, None, settle=5, die=92.0)
        try:
            meter = Meter(w)
            w.f("/run/ilinux-cpu/request").write_text("4608000\n")
            w.set_load(range(18))
            w.run(seconds, meter)
            out[label] = summary(w, meter, seconds)
            out[label]["start"] = "warm: die 92 C, heat sink 84 C"
            out[label]["trace_every_10s"] = meter.rows[::10]
        finally:
            close(w)
    return out


def boot_window():
    """79 boot: the fast-die QoS before the PMP runs, as logged at 1.88 s, then the stock ceiling."""
    out = {}
    for build in ("58", "79"):
        SCRATCH.mkdir(exist_ok=True)
        w = W.World(tempfile.mkdtemp(dir=SCRATCH, prefix="q-"), build, start=1.0, pmp_start=3.105)
        try:
            w.run(0.99)  # the vendor manager started at 1.99 s in the 79 journal
            W.start_thermal(w, W.WRAPPER58 if build == "58" else W.VENDOR)
            series = []
            for _ in range(80):
                w.run(0.1)
                eff = [int(w.pol(p, "scaling_max_freq").read_text()) for p in W.POLICIES]
                if not series or series[-1][1] != eff:
                    series.append((round(w.clock.t, 2), eff))
            out[build] = {"ceiling_changes": series, "final": series[-1][1],
                          "cap_khz": (w.state() or {}).get("cap_khz")}
        finally:
            close(w)
    out["recorded_79_journal"] = {"t_1.878_s": "ilinux-cpu ceilings 1344/1308/1344 MHz (policy0/12/6)",
                                  "t_3.105_s": "PMP running", "source": "evidence/journal-cpu-thermal.json"}
    return out


def faults():
    """Sensor drift, mTPL pressure, sensor loss and a stuck PMP while stage A is raising."""
    out = {}
    cases = (("zone drift +4 C", {"zone_drift": 4.0}), ("mTPL pressure 1", {"pressure": 1}),
             ("TCMb sensor lost", {"sensor_lost": True}), ("cooling stuck at 3", {"cooling_stuck": 3}))
    for label, fault in cases:
        w = make("79", W.VENDOR, W.REQUESTER79)
        try:
            w.set_load(range(18))
            w.run(6)
            before = int(w.f("/run/ilinux-cpu/request").read_text())
            t0 = w.clock.t
            w.faults.update(fault)
            back = None
            for _ in range(80):
                w.run(0.1)
                if back is None and int(w.f("/run/ilinux-cpu/request").read_text()) == BASE:
                    back = round(w.clock.t - t0, 1)
            w.run(4)
            st = w.state() or {}
            out[label] = {"request_before_khz": before, "seconds_to_stock_request": back,
                          "request_after_khz": int(w.f("/run/ilinux-cpu/request").read_text()),
                          "cap_after_khz": st.get("cap_khz"), "manager_events": st.get("events"),
                          "requester_states_after": [r for t, r in w.states if t >= t0],
                          "program_errors": {k: str(v[0]) for k, v in w.sched.errors.items()}}
        finally:
            close(w)
    w = make("79", W.VENDOR, W.REQUESTER79, pmp_start=1e9)
    try:
        w.set_load(range(18))
        w.run(20)
        out["PMP never starts"] = {"max_request_khz": w.metrics["max_request"],
                                   "ceiling_khz": [int(w.pol(p, "scaling_max_freq").read_text()) for p in W.POLICIES],
                                   "requester_states": sorted({r for _, r in w.states})}
    finally:
        close(w)
    return out


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--out", default=str(CPU / "evidence" / "qualify.json"))
    a.add_argument("--quick", action="store_true", help="60 s runs instead of 300 s")
    args = a.parse_args(argv)
    seconds = 60 if args.quick else 300
    doc = {"schema": "eyelinux.bridge79.cpu.qualify/1",
           "label": "SIMULATED: real programs, modelled kernel (cpufreq QoS, step_wise zone, PMP fast-die) "
                    "and qualitative two-node plant; relative evidence only, not a hardware measurement",
           "programs": {**{p: W.sha(p) for p in (W.VENDOR, W.WRAPPER58, W.REQUESTER58)},
                        "candidate/eyelinux-cpu79.py": W.sha(W.REQUESTER79)},  # no home path in evidence
           "boot_window": boot_window(), "faults": faults(), "sustained_18_threads": sustained(seconds),
           "single_thread_bursts": bursts(12), "full_ceiling_request": full_ceiling(seconds)}
    Path(args.out).write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    s = doc["sustained_18_threads"]
    for label, r in s.items():
        print(f"sustained {label:16} max {r['max_die_c']:6.1f} C  work {r['work_ghz_core_s']:8.1f}  "
              f"max req {r['max_request_khz']}  errors {r['program_errors'] or 'none'}")
    for label, r in doc["full_ceiling_request"].items():
        print(f"full {label:26} max {r['max_die_c']:6.1f} C  over100 {r['time_over_c']['100']:5.1f} s  "
              f"over106 {r['time_over_c']['106']:5.1f} s  cool {r['max_cooling_state']} at {r['first_cooling_t']}  "
              f"manager down at {r['first_manager_down_t']}")
    for label, r in doc["faults"].items():
        print(f"fault {label:20} -> {r}")
    print("boot 79", doc["boot_window"]["79"]["ceiling_changes"])
    print("bursts", {k: v["max_request_khz"] for k, v in doc["single_thread_bursts"].items()})
    print("wrote", os.path.relpath(args.out, CPU))
    return 0


if __name__ == "__main__":
    sys.exit(main())
