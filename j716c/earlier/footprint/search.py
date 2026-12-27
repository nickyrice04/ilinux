#!/usr/bin/env python3
"""Time the same Eyelinux queries on alternating passes. No file writes."""
import fcntl
import json
from pathlib import Path
import resource
import statistics
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
RG = "/usr/bin/rg"
LOCK = ROOT / "summit/rollout/lab.lock"
COMMON = [RG, "-j", "6", "-g", "!/summit/rollout/update/work/gpg/**"]
CASES = {
    "list": ["--files"],
    "references": ["-l", "-tpy", "-F", "eyelinux-clockd"],
    "docs": ["-l", "-g", "*.md", "-F", "eyelinux-kbdlight"],
}


def cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def search(case, before):
    # Disable nested .ignore files for both, then add just the two root files
    # explicitly. This isolates our filters without renaming anything live.
    command = COMMON + ["--no-ignore-dot"]
    if not before:
        command += ["--ignore-file", ".ignore", "--ignore-file", ".rgignore"]
    command += CASES[case] + ["."]
    start, cost = time.monotonic(), cpu()
    # Pipe stderr even for --files. With no pipes Popen.wait(timeout=...)
    # uses timed sleeps that can round short measurements up by 50 ms.
    p = subprocess.run(command, cwd=ROOT, stdin=subprocess.DEVNULL, check=True,
                       stdout=subprocess.DEVNULL if case == "list" else subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=90)
    row = {"wall_s": round(time.monotonic() - start, 6), "cpu_s": round(cpu() - cost, 6)}
    if p.stdout is not None:
        row["matches"] = sorted(p.stdout.decode().splitlines())
        if not row["matches"]:
            raise ValueError(f"no results for {case}")
    return row


def verify():
    paths = set(subprocess.check_output([RG, "--files", "-0", "."], cwd=ROOT).split(b"\0"))
    paths.discard(b"")
    for name in ("AGENTS.md", "summit/rollout/next100/kt/ktrial/services.py",
                 "summit/rollout/camera/kmod/patches", "summit/qwen4/variants",
                 "summit/qwen4/lab/seymour-app/src", "summit/qwen4/tests",
                 "summit/rollout/stats/src/stats.c", "summit/rollout/stats/test/test.py"):
        path = ("./" + name).encode()
        if path not in paths and not any(p.startswith(path + b"/") for p in paths):
            raise ValueError(f"missing {name}")
    for prefix in (b"./summit/rollout/camera/kmod/src/", b"./summit/dart/lab/linux/",
                   b"./summit/qwen4/lab/deskread/target/", b"./summit/qwen4/lab/seymour-app/venv/"):
        if any(p.startswith(prefix) for p in paths):
            raise ValueError(f"unfiltered {prefix!r}")
    return len(paths)


def run():
    result = {"version": subprocess.check_output([RG, "--version"], text=True).splitlines()[0],
              "commands": CASES, "files_after": verify(), "mode": "explicit root filters only"}
    for name in CASES:
        samples = {"before": [], "after": []}
        for i in range(4):
            for version in (["before", "after"] if i % 2 == 0 else ["after", "before"]):
                row = search(name, version == "before")
                samples[version].append(row)
                if row.get("matches") != samples["before"][0].get("matches"):
                    raise ValueError(f"different matches for {name}")
        medians = {key: {field: round(statistics.median(s[field] for s in values), 6)
                         for field in ("wall_s", "cpu_s")} for key, values in samples.items()}
        result[name] = {"median": medians, "samples": samples}
        if name != "list":
            actual = subprocess.check_output(COMMON + CASES[name] + ["."], cwd=ROOT)
            if sorted(actual.decode().splitlines()) != samples["after"][0]["matches"]:
                raise ValueError(f"unexpected default results for {name}")
    return result


if __name__ == "__main__":
    with LOCK.open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        print(json.dumps(run(), indent=2))
