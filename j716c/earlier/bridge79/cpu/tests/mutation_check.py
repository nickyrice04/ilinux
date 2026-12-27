"""False-pass check: break one guard at a time in a copy and require a behaviour test to fail.

    nice -n 19 taskset -c 0 python3 -IB summit/bridge79/cpu/tests/mutation_check.py   # ~3 min

Each mutation is applied to a copy under scratch/ (the copy is removed afterwards). A mutation
counts as caught only when a behaviour test fails; the candidate's reproducibility test fails
on any edit and is not counted. Exit 0 when every mutation is caught.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CPU = Path(__file__).resolve().parent.parent
LIGHT_OFF = "            # Stage A: no single-thread level above 2964 (see ADMITTED).\n"
LIGHT_ON = ("            if target==2964 and code==b'H':\n"
            "                target=self.light.limit(CLOCK(),self.policy,target,code,busy,top,max(temperature,raw),self.hot)\n")
ADMITTED_A = "ADMITTED = frozenset((1344, 1644, BASE, 2304, 2652, 2964))"
ADMITTED_58 = "ADMITTED = frozenset((1344, 1644, BASE, 2304, 2652, 2964, 3240, 3696, 4044, 4308, 4608))"
REQ = "candidate/eyelinux-cpu79.py"
MUTATIONS = [  # label, file, [(old, new)], suite
    ("probe never reports a regression", "probe.py", [('elif "fail" in statuses:', "elif False:")], "test_probe.py"),
    ("probe: kernel cooling never fails", "probe.py",
     [('status = "pass" if not throttled else ("warn" if die is not None and die >= 80 else "fail")',
       'status = "pass" if not throttled else "warn"')], "test_probe.py"),
    ("probe: module build-ids ignored", "probe.py", [('mods == prof["modules"] else "fail"', 'True else "fail"')],
     "test_probe.py"),
    ("probe: zone drift ignored", "probe.py", [('"pass" if drift <= 2 else "fail", drift, "<= 2 C"',
                                                '"pass", drift, "<= 2 C"')], "test_probe.py"),
    ("probe: fan target permissions ignored", "probe.py", [('self.check("hwmon.fans", "pass" if ok else "fail"',
                                                            'self.check("hwmon.fans", "pass"')], "test_probe.py"),
    ("probe: stage A request bound ignored", "probe.py", [("if isinstance(own_req, int) and own_req > STAGE_A_MAX_KHZ:",
                                                           "if False:")], "test_probe.py"),
    ("candidate: kernel cooling and mTPL gate removed", REQ,
     [("if not kernel_quiet(self.cdevs,self.hot):", "if False:")], "test_candidate.py"),
    ("candidate: kernel limit gate removed", REQ, [("if kernel_limited(s['cap_khz']):", "if False:")],
     "test_candidate.py"),
    ("candidate: zone drift check removed", REQ, [("            zone_drift(self.zone,raw)\n", "")], "test_candidate.py"),
    ("candidate: module build-ids unchecked", REQ,
     [("all(gnu_id(Path(f'/sys/module/{m}/notes/.note.gnu.build-id').read_bytes())==b\n"
       "              for m,b in K79['modules'].items())", "True")], "test_candidate.py"),
    ("candidate: zone hysteresis unchecked", REQ, [("int((z/'trip_point_0_hyst').read_text())==20000 and", "")],
     "test_candidate.py"),
    ("candidate: Light.limit call restored", REQ, [(LIGHT_OFF, LIGHT_ON)], "test_candidate.py"),
    ("candidate: Light.limit and light levels restored", REQ, [(LIGHT_OFF, LIGHT_ON), (ADMITTED_A, ADMITTED_58)],
     "test_candidate.py"),
]


def run(label, rel, edits, suite):
    (CPU / "scratch").mkdir(exist_ok=True)
    d = Path(tempfile.mkdtemp(dir=CPU / "scratch", prefix="mut-"))
    try:
        for sub in ("probe.py", "tests", "sim", "candidate", "evidence"):
            src = CPU / sub
            (shutil.copytree if src.is_dir() else shutil.copy2)(src, d / sub)
        f = d / rel
        text = f.read_text()
        for old, new in edits:
            assert text.count(old) == 1, (label, old[:60], text.count(old))
            text = text.replace(old, new)
        f.write_text(text)
        r = subprocess.run([sys.executable, "-IB", str(d / "tests" / suite)], capture_output=True, text=True,
                           timeout=900, check=False)
        fails = sorted({ln.split(" (")[0].split(": ", 1)[1] for ln in r.stderr.splitlines()
                        if ln.startswith(("FAIL:", "ERROR:"))} - {"test_candidate_build_is_reproducible"})
        return fails
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    missed = 0
    for label, rel, edits, suite in MUTATIONS:
        fails = run(label, rel, edits, suite)
        missed += not fails
        print(f"{'caught' if fails else 'MISSED'}  {label}: {', '.join(fails[:3]) or '-'}", flush=True)
    print(f"{len(MUTATIONS) - missed}/{len(MUTATIONS)} mutations caught")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
