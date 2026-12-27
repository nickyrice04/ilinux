#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Opt-in Neural Engine qualification for the J716c (M5 Max, T6050), kernel build 58.

OWNER-RUN ONLY. The tooling author never ran q1-q3. Every live stage needs
--owner-opt-in, and q2 and q3 also need --allow-first-bringup. Nothing retries:
the first failure stops the run, prints the rollback and writes the report.

  q0  offline: read-only preflight, plus program package validation (--package).
  q1  open, DRM_IOCTL_VERSION, GET_CAPS, close (q1_probe.py). Per the build-58
      source this starts no firmware; checked after: stage, jobs and log unchanged.
  q2  one LOAD and one EXECUTE of a pinned H17 program package through the
      kernel's own selftest ane-run.py (sha256-pinned). The LOAD runs the first
      firmware bring-up. The output must match exactly (--max-ulp 0).
  q3  20 EXECUTEs of the same package (ane-run.py compares the first and last
      outputs). Afterwards the engine must return to runtime-suspended and the
      kernel log must stay clean.

Abort criteria for any stage: a step fails or times out; a new ANE kernel line
looks like a warning, error, failure, timeout, hang, refusal, quarantine or
wedge; wedged != 0; firmware_stage is quarantined or unexpected; or an output
mismatches. Rollback: reboot. The ANE returns to the probe stage, and nothing
persistent is written (reports go to a new file).
Never write sysfs firmware_stage: its store() drives the bring-up itself.

Usage:
  ane_qualify.py --stage q0 [--package DIR]
  ane_qualify.py --stage q1 --owner-opt-in --report OUT.json
  ane_qualify.py --stage q2 --owner-opt-in --allow-first-bringup --package DIR --report OUT.json
  ane_qualify.py --stage q3 --owner-opt-in --allow-first-bringup --package DIR --report OUT.json
  ane_qualify.py --offline-selftest WORKDIR     (no device; for CI and review)
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PREFLIGHT = ROOT / "tools" / "preflight.py"
Q1_PROBE = HERE / "q1_probe.py"
SELFTESTS = ROOT / "upstream" / "linux-58" / "tools" / "testing" / "selftests" / "drivers" / "ane"
PINNED = {  # aurora-silicon/linux 84734bd09c79, GPL-2.0-only, run unmodified
    "ane-run.py": "1ac2ab9b9ad9c6e6ac1fe56cde2835303fa459f7daca4b1b5c95f9551fb8a933",
    "h16-sections.py": "2728ecb53e0baf8654bb16149c07d38a2d7d199234e3b96af804dfb1bac206e7",
}
NODE = "/dev/accel/accel0"
SYSDEV = Path("/sys/class/accel/accel0/device")
HWX_MAX = 0x10000000 + 0x100000  # ANE_H16_HWX_MAX, build 58
AUX_MIN, AUX_MAX = 0x28, 0x10000  # ANE_H16_AUX_MIN / ANE_H16_AUX_MAX, build 58
SUBTYPE_H17 = 9
Q3_RUNS = 20
ANE = re.compile(r"508000000\.neural-processor|ane_t6021|\] ane |ane-firmware|\bANE\b|H17 accel")
BAD = re.compile(r"quarantin|hung|timed? ?out|refus|fail|error|oops|warn|abort|wedge|bug:|call trace", re.I)


class Abort(Exception):
    pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def pinned(name):
    path = SELFTESTS / name
    got = sha256(path) if path.is_file() else None
    if got != PINNED[name]:
        raise Abort(f"{path} is not the pinned build-58 selftest (sha256 {got})")
    return path


def bad_lines(lines):
    return [l for l in lines if ANE.search(l) and BAD.search(l.split(": ", 1)[-1])]


def sections_module():
    spec = importlib.util.spec_from_file_location("h16_sections", pinned("h16-sections.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def package_file(pkg, name):
    if not isinstance(name, str) or not name or "/" in name or name.startswith("."):
        raise Abort(f"package file name not allowed: {name!r}")
    path = pkg / name
    st = os.lstat(path)
    if not stat.S_ISREG(st.st_mode) or st.st_size == 0:
        raise Abort(f"{name}: not a non-empty regular file")
    if st.st_mode & 0o022:
        raise Abort(f"{name}: group or world writable")
    return path


def validate_package(pkg):
    """Offline checks a LOAD would apply before firmware sees the program."""
    pkg = Path(pkg)
    m = json.loads(package_file(pkg, "manifest.json").read_text())
    for key in ("hwx", "hwx_sha256", "cases", "provenance", "license"):
        if key not in m:
            raise Abort(f"manifest.json lacks {key}")
    hwx_path = package_file(pkg, m["hwx"])
    if sha256(hwx_path) != m["hwx_sha256"]:
        raise Abort("program sha256 does not match manifest")
    hwx = hwx_path.read_bytes()
    if not 32 <= len(hwx) <= HWX_MAX:
        raise Abort(f"program size {len(hwx)} outside [32, {HWX_MAX}]")
    magic, _, subtype = (int.from_bytes(hwx[o:o + 4], "little") for o in (0, 4, 8))
    if magic != 0xBEEFFACE or subtype != SUBTYPE_H17:
        raise Abort(f"not an H17 HWX (magic {magic:#x}, subtype {subtype}; T6050 needs 9)")
    built, ids, refs, tasks = sections_module().build(hwx)
    sizes = [len(b) for b in built]
    if len(built) != 4 or any(not AUX_MIN <= s <= AUX_MAX or s % 4 for s in sizes):
        raise Abort(f"LOAD sections out of the build-58 limits: {sizes}")
    cases = m["cases"]
    if not isinstance(cases, list) or not cases:
        raise Abort("manifest needs at least one case")
    for case in cases:
        if not case.get("inputs") or not case.get("expected"):
            raise Abort("each case needs inputs and expected")
        for name in list(case["inputs"]) + [case["expected"]]:
            package_file(pkg, name)
    return {"hwx_bytes": len(hwx), "subtype": subtype, "section_sizes": sizes, "tasks": tasks,
            "buffer_ids": ids, "cases": len(cases), "provenance": m["provenance"], "license": m["license"]}


def sysfs():
    def rd(name):
        return (SYSDEV / name).read_text().strip()
    stats = dict(line.split() for line in rd("ane_stats").splitlines())
    return {"firmware_stage": rd("firmware_stage"), "wedged": rd("wedged"),
            "runtime_status": rd("power/runtime_status"), "jobs": int(stats["jobs"]),
            "busy_ns": int(stats["busy_ns"])}


def journal_cursor():
    out = subprocess.run(["journalctl", "-k", "-b", "-n", "1", "--show-cursor", "-o", "cat", "--no-pager"],
                         capture_output=True, text=True, timeout=30)
    m = re.search(r"^-- cursor: (\S+)$", out.stdout, re.M)
    if not m:
        raise Abort("cannot read a kernel log cursor")
    return m.group(1)


def journal_since(cursor):
    out = subprocess.run(["journalctl", "-k", "-b", f"--after-cursor={cursor}", "-o", "short-monotonic",
                          "--no-pager"], capture_output=True, text=True, timeout=30)
    return [l for l in out.stdout.splitlines() if ANE.search(l)]


def preflight(report, want_states):
    p = subprocess.run([sys.executable, "-I", "-B", str(PREFLIGHT)], capture_output=True, text=True,
                       timeout=120)
    try:
        r = json.loads(p.stdout)
    except json.JSONDecodeError:
        r = None
    report["preflight"] = r if r else {"exit": p.returncode, "stdout": p.stdout[-2000:]}
    if p.returncode != 0 or not r or "state" not in r:
        raise Abort(f"preflight failed (exit {p.returncode})")
    if r["state"] not in want_states:
        raise Abort(f"state {r['state']} not in {want_states}")
    if r["node"]["visible_holders"]:
        raise Abort(f"another process holds {NODE}: {r['node']['visible_holders']}")
    return r


def text(x):
    return x.decode("utf-8", "replace") if isinstance(x, bytes) else (x or "")


def live_step(report, name, argv, timeout, stages, min_jobs=0, settle=1.0):
    before = sysfs()
    cursor = journal_cursor()
    start = time.monotonic()
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        rc, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        rc, out, err = "timeout", text(e.stdout), text(e.stderr)
    seconds = round(time.monotonic() - start, 3)
    time.sleep(settle)
    after = sysfs()
    lines = journal_since(cursor)
    step = {"name": name, "argv": argv, "rc": rc, "seconds": seconds, "stdout": out[-6000:],
            "stderr": err[-2000:], "before": before, "after": after, "kernel_log": lines}
    report["steps"].append(step)
    problems = []
    if rc != 0:
        problems.append(f"exit {rc}")
    if bad_lines(lines):
        problems.append(f"ANE kernel lines look bad: {bad_lines(lines)[:3]}")
    if after["wedged"] != "0":
        problems.append(f"wedged={after['wedged']}")
    if after["firmware_stage"] not in stages:
        problems.append(f"firmware_stage {after['firmware_stage']}, expected {stages}")
    if after["jobs"] - before["jobs"] < min_jobs:
        problems.append(f"jobs rose by {after['jobs'] - before['jobs']}, expected at least {min_jobs}")
    if problems:
        raise Abort(f"{name}: " + "; ".join(problems))
    return step


def ane_run_argv(pkg, runs):
    m = json.loads((Path(pkg) / "manifest.json").read_text())
    case = m["cases"][0]
    inputs = ",".join(str(Path(pkg) / n) for n in case["inputs"])
    return [sys.executable, "-I", "-B", str(pinned("ane-run.py")), "--device", NODE,
            "--hwx", str(Path(pkg) / m["hwx"]), "--case", f"{inputs}:{Path(pkg) / case['expected']}",
            "--runs", str(runs), "--max-ulp", "0"]


def run_stage(args, report):
    if args.stage == "q0":
        preflight(report, ("pre-bring-up", "brought-up"))
        if args.package:
            report["package"] = validate_package(args.package)
        return
    if not args.owner_opt_in:
        raise Abort("live stages need --owner-opt-in from the machine owner")
    if args.stage in ("q2", "q3") and not args.allow_first_bringup:
        raise Abort("q2 and q3 boot the ANE firmware; they need --allow-first-bringup")
    if args.stage == "q1":
        r = preflight(report, ("pre-bring-up", "brought-up"))
        stage = r["sysfs"]["firmware_stage"]
        live_step(report, "q1 open+version+caps", [sys.executable, "-I", "-B", str(Q1_PROBE), "--owner-opt-in"],
                  timeout=20, stages=(stage,))
        if report["steps"][-1]["after"]["jobs"] != report["steps"][-1]["before"]["jobs"]:
            raise Abort("q1 changed the job count")
        return
    if not args.package:
        raise Abort("q2 and q3 need --package")
    report["package"] = validate_package(args.package)
    if args.stage == "q2":
        preflight(report, ("pre-bring-up", "brought-up"))
        live_step(report, "q2 first load+execute", ane_run_argv(args.package, 1), timeout=180,
                  stages=("program",), min_jobs=1, settle=2.0)
        return
    preflight(report, ("brought-up",))
    live_step(report, "q3 repeat", ane_run_argv(args.package, Q3_RUNS), timeout=300,
              stages=("program",), min_jobs=Q3_RUNS, settle=2.0)
    for _ in range(30):  # autosuspend is about 2 s; allow 30 s
        if sysfs()["runtime_status"] == "suspended":
            break
        time.sleep(1)
    final = sysfs()
    report["final"] = final
    if final["runtime_status"] != "suspended":
        raise Abort(f"engine did not return to runtime-suspended: {final['runtime_status']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stage", choices=("q0", "q1", "q2", "q3"))
    ap.add_argument("--package", type=Path)
    ap.add_argument("--owner-opt-in", action="store_true")
    ap.add_argument("--allow-first-bringup", action="store_true")
    ap.add_argument("--report", type=Path, help="write the JSON report to this new file")
    ap.add_argument("--offline-selftest", type=Path, metavar="WORKDIR")
    args = ap.parse_args(argv)
    if args.offline_selftest:
        spec = importlib.util.spec_from_file_location("ane_qualify_selftest", HERE / "selftest.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.run(sys.modules[__name__], args.offline_selftest)
    if not args.stage:
        ap.error("--stage is required")
    report = {"stage": args.stage, "started_unix": time.time(), "steps": []}
    code = 0
    try:
        run_stage(args, report)
        report["result"] = "PASS"
    except (Abort, OSError, KeyError, ValueError, TypeError, AttributeError,
            subprocess.SubprocessError) as e:
        report["result"] = "ABORT"
        report["reason"] = f"{type(e).__name__}: {e}"
        report["rollback"] = "Stop here; do not retry. Reboot returns the ANE to the probe stage."
        code = 1
    out = json.dumps(report, indent=1, sort_keys=True, default=str)
    if args.report:
        with open(args.report, "x") as f:
            f.write(out + "\n")
    print(json.dumps({k: report.get(k) for k in ("stage", "result", "reason", "rollback") if k in report}))
    return code


if __name__ == "__main__":
    sys.exit(main())
