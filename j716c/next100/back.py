#!/usr/bin/env python3
"""Is the Mac really back on 58, and is nothing waiting for the next start? Reads only.
   back.py STATUS.txt RAW.txt     the saved output of the tool's `status` and `raw-esp`, taken in this start
"raw-esp" ending without an error is not enough: it also does so while a start of kernel 100 is still waiting.
Exit 0: proven by these records. 1: they contradict it, touch nothing and read them. 2: not enough to say."""
import json, re, sys
from pathlib import Path
N = Path(__file__).resolve().parent; sys.path.insert(0, str(N / "kt"))


def judge(plan, status, raw, release, measured, boot, visits):
    """(contradictions, gaps). visits: the names of the files that visit.sh saved, BOOT-KERNEL.txt."""
    wrong, gap = [], []
    lines = status.splitlines(); one = {l.split(": ", 1)[0]: l.split(": ", 1)[1] for l in lines if ": " in l and not l.startswith(("efi ", "note", "problem", "OK", "WARN", "FAIL", "BLOCK"))}
    def must(ok, text, missing=False): (None if ok else (gap if missing else wrong).append(text))
    must(release == plan["base"]["release"], f"the running kernel is {release}")
    must(measured == plan["base"]["measurements"], "this start did not use 58's own start files" if measured else "no record of the files this start used", not measured)
    for key, want in (("state", "consumed"), ("running", "default"), ("default Stage 2 unchanged", "True"), ("v10 payload unchanged", "True"), ("modules", "complete"), ("marker temp file", "False")):
        must(one.get(key) == want, f"status: {key} is {one.get(key, 'missing')}, expected {want}", key not in one)
    must(one.get("marker", "") == f"spent {plan['efi']['stage2']['path']} (this trial)", f"status: marker is {one.get('marker', 'missing')}", "marker" not in one)
    wrong += [l for l in lines if l.startswith("problem: ")]
    rows = [l for l in raw.splitlines() if re.match(r"(OK|WARN|BLOCK|FAIL)\b", l.strip())]
    must(re.search(r"; state consumed$", raw, re.M), "raw-esp does not say: state consumed", "; state " not in raw)
    must(len(rows) >= 4, "raw-esp has fewer lines than expected", True); wrong += [f"raw-esp: {l.strip()}" for l in rows if not l.strip().startswith("OK")]
    trial = [v.split("-")[0] for v in visits if v.endswith("-100.txt")]
    must(trial, "no saved visit.sh from kernel 100, so nothing shows that it ever ran", True); must(boot[:8] not in trial, "this is still the start in which kernel 100 ran")
    return wrong, gap


def main(argv):
    from ktrial import system as S
    if len(argv) != 3: print(__doc__); return 2
    plan = json.loads(next((N / "kt/plans").glob("*-guarded-sep.json")).read_text()); p = S.live().probe
    wrong, gap = judge(plan, Path(argv[1]).read_text(), Path(argv[2]).read_text(), p.uname(), p.measurements(), Path("/proc/sys/kernel/random/boot_id").read_text().strip(), [f.name for f in (N / "visits").glob("*.txt")])
    for w in wrong: print("CONTRADICTS ", w)
    for g in gap: print("NOT PROVEN  ", g)
    if not wrong and not gap: print("BACK ON 58: this start used 58's own files, the one-time start is used up, nothing is waiting")
    return 1 if wrong else 2 if gap else 0


if __name__ == "__main__": sys.exit(main(sys.argv))
