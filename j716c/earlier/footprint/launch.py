#!/usr/bin/env python3
"""Benchmark the app cache loader on private CoW copies of the same binaries."""
import fcntl
import json
import mmap
import os
from pathlib import Path
import resource
import statistics
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "rollout/launch/readahead"
CURRENT = BASE / "launch-readahead"
ORIGINAL = BASE / "before-dec27/launch-readahead"
ALLOWED = ("/usr/", "/etc/fonts/", "/etc/gtk", "~/.local/opt/orca/")


def clone_inputs(folder):
    files = {}
    paths = {}
    entries = 0
    for src in sorted((BASE / "lists").glob("*.list")):
        manifest = []
        for line in src.read_text().splitlines():
            if not line.startswith(ALLOWED):
                continue
            source = Path(line).expanduser()
            info = source.stat()
            key = (info.st_dev, info.st_ino)
            if key not in files:
                copy = folder / f"asset-{len(files)}"
                with source.open("rb") as asset, copy.open("xb") as output:
                    fcntl.ioctl(output, fcntl.FICLONE, asset.fileno())
                if copy.stat().st_size != info.st_size:
                    raise ValueError("bad clone size")
                files[key] = copy
            if line not in paths:
                paths[line] = folder / f"link-{len(paths)}"
                paths[line].hardlink_to(files[key])
            manifest.append(str(paths[line]))
            entries += 1
        (folder / src.name).write_text("\n".join(manifest) + "\n")
    return list(files.values()), entries


def residency(files):
    raw = subprocess.check_output(["fincore", "-brn", "-o", "PAGES,SIZE", *files], text=True)
    values = [tuple(map(int, row.split())) for row in raw.splitlines()]
    if len(values) != len(files):
        raise ValueError("incomplete residency data")
    return {"resident": sum(v[0] for v in values),
            "total": sum((v[1] + mmap.PAGESIZE - 1) // mmap.PAGESIZE for v in values)}


def cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def test(program):
    with tempfile.TemporaryDirectory(dir=HERE) as scratch:
        files, entries = clone_inputs(Path(scratch))
        cold = residency(files)
        if cold["resident"] != 0:
            raise ValueError("inputs already cached")
        timings = {}
        for phase in ("cold", "warm"):
            t, c = time.monotonic(), cpu()
            p = subprocess.run([program, scratch], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, check=True, timeout=30)
            timings[phase] = {"wall_ms": round((time.monotonic() - t) * 1000, 3),
                              "cpu_ms": round((cpu() - c) * 1000, 3)}
            if p.stderr or not p.stdout.startswith(f"{len(files)} files, "):
                raise ValueError((p.stdout, p.stderr))
            state = residency(files)
            if state["resident"] != cold["total"]:
                raise ValueError(f"missing pages {state}")
        return {"files": len(files), "entries": entries, "pages": cold["total"],
                "output": p.stdout.strip(), **timings}


def compare():
    samples = {"before": [], "after": []}
    for i in range(6):
        for key in (["before", "after"] if i % 2 == 0 else ["after", "before"]):
            samples[key].append(test(ORIGINAL if key == "before" else CURRENT))
    medians = {key: {phase: {field: round(statistics.median(s[phase][field] for s in rows), 3)
                             for field in ("wall_ms", "cpu_ms")} for phase in ("cold", "warm")}
               for key, rows in samples.items()}
    return {"page_bytes": mmap.PAGESIZE, "medians": medians, "samples": samples}


if __name__ == "__main__":
    with (HERE.parent / "rollout/lab.lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        print(json.dumps(compare(), indent=2))
