# SPDX-License-Identifier: MIT
"""Offline self-test of ane_qualify.py. Touches no device: run it under
tools/sandbox.sh, where /dev/accel does not exist and sysfs is hidden.

  python3 -I -B qualify/ane_qualify.py --offline-selftest work/qualify-selftest
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def make_package(q, root, name, hwx_src, **override):
    pkg = Path(root) / name
    pkg.mkdir(parents=True)
    shutil.copyfile(hwx_src, pkg / "program.hwx")
    (pkg / "in0.bin").write_bytes(bytes(64))
    (pkg / "expected.bin").write_bytes(bytes(64))
    manifest = {"hwx": "program.hwx", "hwx_sha256": hashlib.sha256((pkg / "program.hwx").read_bytes()).hexdigest(),
                "cases": [{"inputs": ["in0.bin"], "expected": "expected.bin"}],
                "provenance": "kernel fixture skeleton (weights zeroed); offline self-test only",
                "license": "GPL-2.0-only OR MIT"}
    manifest.update(override)
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    return pkg


def run(q, workdir):
    root = Path(workdir).resolve()
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    os.umask(0o022)
    fixtures = q.ROOT / "work" / "fixtures-58"
    h17 = fixtures / "h17-mobilenet-skeleton" / "program.hwx"
    h16 = fixtures / "h16g-add128" / "program.hwx"
    results = []

    def check(name, fn, expect_abort=None):
        try:
            value = fn()
            ok = expect_abort is None
            detail = value
        except q.Abort as e:
            ok = expect_abort is not None and expect_abort in str(e)
            detail = str(e)
        results.append({"test": name, "ok": ok, "detail": detail})
        print(("PASS " if ok else "FAIL ") + name)

    def expect(cond, detail):
        if not cond:
            raise q.Abort(f"expectation failed: {detail}")
        return True

    check("device absent in this sandbox", lambda: expect(not os.path.exists(q.NODE), "device node present"))
    check("pinned ane-run.py", lambda: str(q.pinned("ane-run.py")))
    check("pinned h16-sections.py", lambda: str(q.pinned("h16-sections.py")))
    good = make_package(q, root, "good", h17)
    check("valid H17 package", lambda: q.validate_package(good))
    check("tampered sha256 refused", lambda: q.validate_package(make_package(q, root, "sha", h17, hwx_sha256="0" * 64)),
          "sha256 does not match")
    check("H16G subtype refused", lambda: q.validate_package(make_package(q, root, "h16", h16)), "not an H17 HWX")
    trav = make_package(q, root, "trav", h17)
    (trav / "manifest.json").write_text(json.dumps(dict(json.loads((trav / "manifest.json").read_text()),
                                                         cases=[{"inputs": ["../in0.bin"], "expected": "expected.bin"}])))
    check("path traversal refused", lambda: q.validate_package(trav), "not allowed")
    link = make_package(q, root, "link", h17)
    (link / "in0.bin").unlink()
    (link / "in0.bin").symlink_to(link / "expected.bin")
    check("symlink refused", lambda: q.validate_package(link), "not a non-empty regular file")
    ww = make_package(q, root, "ww", h17)
    os.chmod(ww / "in0.bin", 0o666)
    check("world-writable refused", lambda: q.validate_package(ww), "writable")
    check("empty cases refused", lambda: q.validate_package(make_package(q, root, "nocase", h17, cases=[])),
          "at least one case")

    clean = json.loads(sorted((q.ROOT / "evidence").glob("preflight-*.json"))[-1].read_text())["kernel_log"]
    check("recorded build-58 probe log is clean", lambda: expect(q.bad_lines(clean) == [], q.bad_lines(clean)))
    bad = ["[  12.0] ane_t6021 508000000.neural-processor: firmware startup timed out",
           "[  13.0] ane 508000000.neural-processor: H17 ANE: session quarantined",
           "[  14.0] ane_t6021 508000000.neural-processor: LOAD refused 22"]
    check("bad ANE lines flagged", lambda: expect(len(q.bad_lines(bad)) == 3, q.bad_lines(bad)))
    check("non-ANE errors ignored", lambda: expect(q.bad_lines(["[ 1.0] usb 1-1: device descriptor read/64, error -71"]) == [], "flagged"))

    def gate(argv, want):
        args = argparse.Namespace(stage=None, package=None, owner_opt_in=False, allow_first_bringup=False,
                                  report=None, offline_selftest=None)
        for k, v in argv.items():
            setattr(args, k, v)
        report = {"steps": []}
        try:
            q.run_stage(args, report)
        except q.Abort as e:
            if want not in str(e) or report["steps"]:
                raise q.Abort(f"unexpected: {e}; steps {len(report['steps'])}")
            raise
        return report

    check("q1 needs owner opt-in", lambda: gate({"stage": "q1"}, "--owner-opt-in"), "--owner-opt-in")
    check("q2 needs first-bringup consent", lambda: gate({"stage": "q2", "owner_opt_in": True}, "--allow-first-bringup"),
          "--allow-first-bringup")
    check("q3 needs a package", lambda: gate({"stage": "q3", "owner_opt_in": True, "allow_first_bringup": True},
                                             "need --package"), "need --package")
    check("q1 stops at preflight without the board", lambda: gate({"stage": "q1", "owner_opt_in": True},
                                                                 "preflight failed"), "preflight failed")
    check("q2 stops at preflight without the board", lambda: gate({"stage": "q2", "owner_opt_in": True,
                                                                  "allow_first_bringup": True, "package": good},
                                                                 "preflight failed"), "preflight failed")
    argv = q.ane_run_argv(good, q.Q3_RUNS)
    check("q3 command pins node, runs and exactness",
          lambda: expect(argv[argv.index("--device") + 1] == q.NODE and argv[argv.index("--runs") + 1] == "20"
                         and argv[argv.index("--max-ulp") + 1] == "0", argv))
    probe = subprocess.run([sys.executable, "-I", "-B", str(q.Q1_PROBE)], capture_output=True, text=True, timeout=30)
    check("q1_probe refuses without opt-in flag", lambda: expect(probe.returncode != 0 and "refusing" in probe.stderr, probe.stderr))

    failed = [r["test"] for r in results if not r["ok"]]
    (root / "selftest-report.json").write_text(json.dumps({"results": results, "failed": failed}, indent=1, default=str))
    print(f"{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0
