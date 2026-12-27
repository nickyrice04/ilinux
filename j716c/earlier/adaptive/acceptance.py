"""Check and summarize the selected AC profile using only saved lab measurements.

Run audit.py --save first to replay the raw reports. No live reads, CPU
commands or workloads are needed here. This is a record of a single visit.
"""
import itertools
import json
import os
from pathlib import Path
import statistics as st
import sys
import tempfile

D = Path(__file__).resolve().parent
sys.path.insert(0, str(D))
from audit import ROOT, need, read, rows, sha
import daily
import desk_report

EXTRA = dict(long="default-5w7zj1bs", bandwidth="match-bandwidth-nsaul5eg",
             export="steady-efficient-w01t9zrz", spaced="spaced-p0l5dilb", fixed="gated-bp2_gdxr")
IDLE = "idle-1z1k1cnx"
TTY = {1: "prompt-1797223638514527522.json", 6: "prompt-1797223651651514422.json"}
ORIGINAL = [1992, 1992, 1980]


def memory(first, extra):
    need([x["plan"]["kind"] for x in (first, extra)] == ["memory", "bandwidth"] and
         first["plan"]["hashes"] == extra["plan"]["hashes"], "different memory inputs")
    result = {}
    for op in ("copy", "scale", "add", "triad"):
        a, b = [x["metrics"]["18T " + op] for x in (first, extra)]
        need(a["unit"] == b["unit"] == "GB/s" and a["mac"] == b["mac"] > 0, "memory units")
        data = {}
        for mode in "SH":
            fore, more = [x["observations"][mode] for x in (a, b)]
            need((len(fore), len(more)) == (3, 7), "missing pair")
            data[mode] = fore + more
        actual = st.median(data["H"])
        result[op] = dict(stock=st.median(data["S"]), adaptive=actual, mac=a["mac"],
                          pct_mac=100*actual/a["mac"],
                          wins=sum(y > x for x, y in zip(data["S"], data["H"], strict=True)))
    return result


def prompt(record, workers):
    s, samples = record["summary"], record["trace"]
    stages = [k for k, _ in itertools.groupby(samples, key=lambda t: t["stage"])]
    need(stages == ["loading", "waiting", "answer", "done"] and
         all(a["t"] < b["t"] for a, b in zip(samples, samples[1:])), "prompt order")
    need(s["profile"] == "adaptive" and s["selected_single_mhz"] == 3696 and s["timing"] == "short"
         and s["workers"] == workers and s["exit"] == 0 and s["answer_checked"]
         and s["profile_resumed"] and s["original_before_answer"], "client result")
    peak = max(max(q["high"]) for q in samples if q["stage"] == "waiting")
    need(1992 < peak == s["peak_wait_mhz"] <= 3696 and
         any(t["stage"] == "loading" and t["state"] == "inhibited" for t in samples), "prompt wait")
    answer = [q for q in samples if q["stage"] == "answer"]
    last = answer[-1]
    need(last["state"] == "inhibited" and last["request"] == last["applied"] == 2100 and
         last["high"] == ORIGINAL and samples[-1]["state"] == "ready", "prompt recovery")
    return dict(workers=workers, max_wait_mhz=peak, answer_checked=True, resumed=True)


def validate_run(path, audit, service):
    need(path.name in audit and not path.is_symlink(), "missing run")
    info = audit[path.name]
    need(sha(path/"report.json") == info["summary_sha256"], "changed report")
    data = read(path/"report.json")
    hashes = data.get("hashes", data.get("sources"))
    need(set(hashes) == {"events.jsonl", "data.jsonl", "complete"} and
         all(sha(path/k) == h for k, h in hashes.items()), "changed raw data")
    first, *_, last = rows(path/"events.jsonl")
    need((first["original"], first["timing"], first["level"], first["wake"]) ==
         ("adaptive", "short", 3696, "1") and last["mode"] == "adaptive" and
         all(first["service"][k] == service[k] for k in ("MainPID", "NRestarts")), "wrong controller")
    return data


def build():
    receipts = read(ROOT/"audit.json")["verified"]
    names = read(ROOT/"daily-short.json")
    selected = read(ROOT/"selected-timing.json")
    need(selected["selection"] == "adaptive" and selected["timing"] == "short"
         and selected["single_mhz"] == 3696 and selected["wake"] and selected["balanced"]
         and selected["power"] == "AC" and selected["animations"] == "false", "settings")
    services = selected["services"]
    controller = services["eyelinux-cpu.service"]
    main = daily.compile_results(names, receipts)
    need(main == read(ROOT/"daily-short.report.json"), "daily report changed")
    all_names = {**names, **EXTRA}
    need(len(set(all_names.values())) == len(names) + len(EXTRA), "reused trial")
    runs = {k: validate_run(ROOT/v, receipts, controller) for k, v in all_names.items()}

    path = ROOT/IDLE
    idle = desk_report.compute(path)
    need(idle == read(path/"summary.json") and sha(path/"summary.json") == receipts[IDLE]["summary_sha256"]
         and idle["window_sec"] == 52 and idle["order"] == "SHHSHSSH" and idle["screen_level"] == 240,
         "idle windows")
    config = idle["settings"]
    need((config["timing"], config["single_mhz"], config["wake"]) == ("short", 3696, True), "idle choices")
    counters = read(path/"accounting.json")["cases"][0]["before"]["services"]
    need(all(str(v[k]) == services[n+".service"][k] for n, v in counters.items()
             for k in ("MainPID", "NRestarts")), "idle service mismatch")
    proof = runs["long"]
    start = proof["initial"]
    need(start["services"] == {k:[v["MainPID"], v["NRestarts"]] for k, v in services.items()} and
         all(start[k] == selected[k] for k in ("display", "animations", "portal")), "session mismatch")
    r = proof["recovery"]
    need(r["jobs"] == r["rose_and_returned"] == 34 and min(proof["separation"].values()) > 1800
         and r["stock_tail_pct"] == 100 and proof["max_sample_gap"] < .1 and not proof["reductions"]["count"],
         "unattended check")
    matched = [o for key in ("one", "many", "confidence", "memory") for o in runs[key]["observations"]["H"]]
    raised = [o["restored_s"] for o in matched if o["raised_s"] is not None]
    no_rise = [list(o["rates"]) for o in matched if o["raised_s"] is None]
    need(len(matched) == 124 and all(x is not None for x in raised), "missing observations")
    ef = runs["export"]
    need(ef["order"] == "SHHSHSSH" and len(ef["cases"]) == 8 and
         all(c["jobs"] == 6 for c in ef["cases"]), "export count")
    trials = {**all_names, "idle": IDLE}
    return dict(profile="adaptive", timing="short", single_mhz=3696,
                runs={k:dict(name=v, digest=receipts[v]["summary_sha256"]) for k,v in trials.items()},
                idle_W={k:v["W"] for k,v in idle["means"].items()},
                unchanged_seconds=proof["unchanged_seconds"], returns=r, mixed=proof["comparison"],
                mixed_totals=proof["metrics"]["H1"]["totals"],
                short_commands=dict(attempts=len(matched), raised=len(raised), missed=no_rise,
                                    median_return_s=st.median(raised), max_return_s=max(raised)),
                fma=main["fma"], fixed_change={k:v["change"] for k,v in main["fixed"].items()},
                bandwidth_GB_s=memory(runs["memory"],runs["bandwidth"]),
                fixed_integer_ms={k:v["131072 blocks"] for k,v in runs["fixed"]["metrics"].items()},
                build_s={k:v["total_s"] for k,v in runs["spaced"]["metrics"].items()},
                optional_encoder_pct=ef["pct_change"]["H"],
                prompt=[prompt(read(ROOT/name), n) | dict(digest=sha(ROOT/name)) for n,name in TTY.items()])


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--save"]):
        raise SystemExit("Run without arguments to verify or with --save to update the local summary.")
    result = build()
    dest = ROOT/"acceptance.json"
    if sys.argv[1:]:
        os.umask(0o077)
        with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, delete=False) as tmp:
            print(json.dumps(result, allow_nan=False, indent=2), file=tmp)
        os.replace(tmp.name, dest)
    else:
        need(result == read(dest), "saved summary differs")
    print("Verified the daily profile across", len(result["runs"]), "trials and two interactive checks.")
    print("Quiet system watts", result["idle_W"])
    print("Unattended results", result["returns"])
