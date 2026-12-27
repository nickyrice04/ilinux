"""Offline cross-check for a single, cold add128 report. No hardware entry point."""
import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_add as pkg
from check_add import must

FIELDS = frozenset("""abi3_node_ready ac_online ane_t6021_loaded
    cold_probe_verified_no_writes driver_bound dt_compatible_t6050_ane
    dt_firmware_preloaded dt_reserved_ane_firmware firmware_code_pin_matches_driver
    firmware_stage_known journal_readable kernel_build_58 loader_handoff_verified
    module_hashes_match_build_58 no_ane_errors_or_warnings no_visible_holder
    node_is_char_device not_quarantined""".split())


def unique(pairs):
    parsed = dict(pairs)
    must(len(parsed) == len(pairs), "duplicate key")
    return parsed


def invalid(_):
    raise ValueError("non-finite value")


def read(path):
    return json.loads(pkg.data(path), object_pairs_hook=unique, parse_constant=invalid)


def equal(got, expected, key):
    def canon(v):
        return json.dumps(v, sort_keys=True, allow_nan=False)
    must(canon(got) == canon(expected), key)


def inspect_output(stdout, sdk):
    _, ids, refs, tasks = sdk.sections_module().build(pkg.data(pkg.PKG / "program.hwx"))
    rows = stdout.split("\n")
    must(len(rows) == 7 and rows[-2:] == ["PASS", ""], "incomplete or repeated output")
    must(rows[0] == f"sections built: buffer IDs {ids}, BAR refs {refs}, tasks {tasks}",
         "section builder")
    must(rows[1] == f"device {sdk.NODE}, H17", "device or chip")
    loaded = re.fullmatch(r"loaded in (\d{1,6}\.\d) ms: 3 surfaces, sizes "
                          r"\[256, 256, 256\], directions \[1, 1, 2\]", rows[2])
    must(loaded is not None, "surface sizes or directions")
    must(rows[3] == "case 0 run 0: 128/128 exact, max 0 ulp", "incomplete or inexact output")
    latency = re.fullmatch(r"host latency over 1 runs: p50 (\d{1,9}\.\d) us, "
                           r"p90 \1 us, p99 \1 us, mean \1 us", rows[4])
    must(latency is not None and float(latency[1]) > 0, "latency")
    return float(loaded[1]), float(latency[1])


def inspect(r):
    sdk = pkg.sdk()
    must(set(r) == {"started_unix", "stage", "result", "package", "steps", "preflight"}
         and r["stage"] == "q2" and r["result"] == "PASS", "wrong or aborted stage")
    started = r["started_unix"]
    must(type(started) in (float, int) and math.isfinite(started) and started > 0, "start")
    equal(r["package"], pkg.verify(), "package changed")
    f = r["preflight"]
    must(f["release"] == "7.3.0-1-58-ARCH" and f["board"][:2] == ["apple,j716c", "apple,t6050"]
         and f["ac_online"] is True and f["opened_device"] is False
         and f["state"] == "pre-bring-up" and f["node"]["visible_holders"] == []
         and f["failures"] == [], "preflight")
    equal(f["writes"], 0, "prior writes")
    must(set(f["checks"]) == FIELDS and all(c["ok"] is True for c in f["checks"].values()),
         "missing check")
    before = {"firmware_stage": "probe", "wedged": "0", "runtime_status": "suspended",
              "jobs": 0, "busy_ns": 0}
    fields = f["sysfs"]
    must(all(fields[k] == before[k] for k in ("firmware_stage", "wedged", "runtime_status"))
         and fields["ane_stats"] == {"jobs": "0", "busy_ns": "0"}, "not a cold report")
    must(type(r["steps"]) is list and len(r["steps"]) == 1, "one step required")
    s = r["steps"][0]
    must(s["name"] == "q2 first load+execute" and s["stderr"] == "", "step")
    equal(s["rc"], 0, "nonzero exit")
    equal(s["argv"], sdk.ane_run_argv(pkg.PKG, 1), "helper command or package path")
    equal(s["before"], before, "unexpected starting state")
    a = s["after"]
    equal(a["jobs"], 1, "expected exactly one job")
    must(a["firmware_stage"] == "program" and a["wedged"] == "0" and
         a["runtime_status"] in ("active", "suspended") and
         type(a["busy_ns"]) is int and a["busy_ns"] > 0, "no unambiguous completion")
    lines = s["kernel_log"]
    must(type(lines) is list and all(type(l) is str and sdk.ANE.search(l) and "\n" not in l
                                     and not sdk.BAD.search(l) for l in lines), "review kernel log")
    load_ms, exec_us = inspect_output(s["stdout"], sdk)
    t = s["seconds"]
    must(type(t) in (int, float) and 0 < t <= 180 and t + .001 >= load_ms / 1e3 + exec_us / 1e6
         and a["busy_ns"] <= (t + .001) * 1e9, "elapsed time")
    return {"status": "internally consistent", "scored": 128, "exact": 128,
            "load_ms": load_ms, "single_host_us": exec_us, "busy_ns": a["busy_ns"],
            "evidence": "unsigned Q2 report, no proof of origin or subsequent suspend"}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("saved_report", type=Path)
    try:
        print(json.dumps(inspect(read(ap.parse_args().saved_report))))
    except (TypeError, KeyError, AttributeError, IndexError, OverflowError, OSError,
            ValueError, RecursionError, RuntimeError) as err:
        sys.exit("Needs review (" + type(err).__name__ + ")")
