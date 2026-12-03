#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host only: build the installed system's static storbench in the no-network project VM (SSD speed
against benchmarks/results/macos-2026-12-03-storage)."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SIBLING = ROOT.parent / "apple-silicon-linux-research"
OWNER = "ilinux-ssd-bench105"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory directly under build/")
    out = parser.parse_args().output.resolve()
    if out.parent != ROOT / "build" or out.exists():
        raise SystemExit("choose a new directory directly under build/")
    if subprocess.run(["/usr/bin/pgrep", "-x", "vzrun"], capture_output=True).returncode == 0:
        raise SystemExit("another VM is running")
    held = []
    try:
        for repo in (ROOT, SIBLING):
            for name in ("quiet", "vm"):
                subprocess.run(["/bin/sh", str(repo / "tools/lock.sh"), "acquire", name, OWNER,
                                "SSD benchmark build", "15"], check=True)
                held.append((repo, name))
        out.mkdir(mode=0o700)
        job, recipe = out / "job", out / "recipe"
        job.mkdir(mode=0o700)
        (job / "out").mkdir(mode=0o700)
        recipe.mkdir(mode=0o700)
        bound = {}
        for source in (HERE / "run.sh", ROOT / "benchmarks/src/storbench.c"):
            data = source.read_bytes()
            (recipe / source.name).write_bytes(data)
            bound[source.name] = hashlib.sha256(data).hexdigest()
        (job / "run.sh").write_text("#!/bin/bash\nset -e\nmkdir -p /mnt/recipe\n"
                                    "mountpoint -q /mnt/recipe || mount -t virtiofs recipe /mnt/recipe -o ro\n"
                                    "exec bash /mnt/recipe/run.sh\n")
        (job / "run.sh").chmod(0o700)
        command = ["/usr/bin/caffeinate", "-i", str(SIBLING / "virtualization/bin/vzrun"), "--cpus", "4",
                   "--mem", "8", "--no-net",
                   "--kernel", str(SIBLING / "virtualization/images/alarm/Image-7.1.6-vzrun2-pkg"),
                   "--cmdline", "console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3",
                   "--disk", str(SIBLING / "virtualization/images/alarm/root-btrfs.img"),
                   "--share", str(job) + ":job", "--share", str(recipe) + ":recipe:ro"]
        with (out / "console.log").open("wb") as console:
            child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=console,
                                     stderr=subprocess.STDOUT, start_new_session=True)
            try:
                code = child.wait(timeout=600)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGINT)
                child.wait()
                raise
        exit_path = job / "out/exit.json"
        job_exit = json.loads(exit_path.read_text()).get("exit") if exit_path.is_file() else None
        sums = {}
        if job_exit == 0:
            for name in ("storbench",):
                sums[name] = {"bytes": (job / "out" / name).stat().st_size,
                              "sha256": hashlib.sha256((job / "out" / name).read_bytes()).hexdigest()}
        result = {"schema": "ilinux105-host-run-v1", "vm_exit": code, "job_exit": job_exit,
                  "recipe": bound, "network_enabled": False, "programs": sums}
        (out / "host-result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        print(json.dumps(result, indent=2))
        return 0 if code == 0 and job_exit == 0 else 1
    finally:
        for repo, name in reversed(held):
            subprocess.run(["/bin/sh", str(repo / "tools/lock.sh"), "release", name, OWNER], check=True)


if __name__ == "__main__":
    raise SystemExit(main())
