#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host only: run the no-network VM rebuild that produces the fixed T6050 Wi-Fi module.

Inputs, all private and checked before the VM starts: job 096's pinned kernel inputs, the
fixes fetched by fetch_fixes.py, and the pinned build's Image and module archive to compare
against. The recipe is this directory plus job 096's prepare.py, check_config.py and
inputs.json, copied and bound by digest.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SIBLING = ROOT.parent / "apple-silicon-linux-research"
KERNEL_JOB = HERE.parent / "096-j716c-community-kernel"
INPUTS = ROOT / "build/j716c-community-kernel/inputs"
REFERENCE = ROOT / "build/j716c-community-kernel/build-v4/job/out"
REFERENCE_PINS = {"Image": "623256d6cb8eeaf9c718a382a2bce59de7ab0b3ffb7c2d399cffc4a979292eae",
                  "modules.PRIVATE.tar.gz": "2a6c6fb4c0b93f310a32300ddf40fdf7a6ccb14d63e916ff2f7d6124b2c856bf"}
OWNER = "ilinux-centauri-wifi101"


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory directly under build/")
    parser.add_argument("--fixes", type=Path, required=True, help="directory written by fetch_fixes.py")
    args = parser.parse_args()
    out, fixes = args.output.resolve(), args.fixes.resolve()
    if out.parent != ROOT / "build" or out.exists():
        raise SystemExit("choose a new directory directly under build/")
    if fixes.parent != ROOT / "build" or fixes.is_symlink():
        raise SystemExit("fixes must be a directory directly under build/")

    prepare = load("prepare096", KERNEL_JOB / "prepare.py")
    for row in prepare.load_pinned_manifest(INPUTS)["files"]:
        path = INPUTS / row["name"]
        if not path.is_file() or path.is_symlink() or path.stat().st_size != row["bytes"] or sha(path) != row["sha256"]:
            raise SystemExit("kernel input differs: " + row["name"])
    apply = load("apply101", HERE / "apply_fixes.py")
    pins = json.loads((HERE / "fixes.json").read_text())
    for fix in pins["fixes"]:
        if apply.diff_digest((fixes / (fix["commit"] + ".patch")).read_text()) != fix["diff_sha256"]:
            raise SystemExit("fix differs from its pin: " + fix["commit"])
    for name, digest in REFERENCE_PINS.items():
        if sha(REFERENCE / name) != digest:
            raise SystemExit("reference build differs: " + name)
    if subprocess.run(["/usr/bin/pgrep", "-x", "vzrun"], capture_output=True).returncode == 0:
        raise SystemExit("another VM is running")

    held = []
    try:
        for repo in (ROOT, SIBLING):
            for name in ("quiet", "vm"):
                subprocess.run(["/bin/sh", str(repo / "tools/lock.sh"), "acquire", name, OWNER,
                                "T6050 Wi-Fi module rebuild", "60"], check=True)
                held.append((repo, name))
        out.mkdir(mode=0o700)
        job, recipe = out / "job", out / "recipe"
        job.mkdir(mode=0o700)
        (job / "out").mkdir(mode=0o700)
        recipe.mkdir(mode=0o700)
        bound = {}
        for source in [HERE / n for n in ("run.sh", "apply_fixes.py", "compare.py", "fixes.json")] + \
                      [KERNEL_JOB / n for n in ("prepare.py", "check_config.py", "inputs.json")]:
            data = source.read_bytes()
            (recipe / source.name).write_bytes(data)
            bound[source.name] = hashlib.sha256(data).hexdigest()
        (job / "run.sh").write_text("#!/bin/bash\nset -e\nmkdir -p /mnt/recipe\n"
                                    "mountpoint -q /mnt/recipe || mount -t virtiofs recipe /mnt/recipe -o ro\n"
                                    "exec bash /mnt/recipe/run.sh\n")
        (job / "run.sh").chmod(0o700)
        command = ["/usr/bin/caffeinate", "-i", str(SIBLING / "virtualization/bin/vzrun"), "--cpus", "8",
                   "--mem", "48", "--no-net",
                   "--kernel", str(SIBLING / "virtualization/images/alarm/Image-7.1.6-vzrun2-pkg"),
                   "--cmdline", "console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3",
                   "--disk", str(SIBLING / "virtualization/images/alarm/root-btrfs.img"),
                   "--share", str(job) + ":job", "--share", str(recipe) + ":recipe:ro",
                   "--share", str(INPUTS) + ":inputs:ro", "--share", str(fixes) + ":fixes:ro",
                   "--share", str(REFERENCE) + ":reference:ro"]
        with (out / "console.log").open("wb") as console:
            child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=console,
                                     stderr=subprocess.STDOUT, start_new_session=True)
            try:
                code = child.wait(timeout=2400)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGINT)
                try:
                    child.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
                raise
        result_path = job / "out/exit.json"
        job_exit = json.loads(result_path.read_text()).get("exit") if result_path.is_file() else None
        comparison = job / "out/comparison.json"
        report = json.loads(comparison.read_text()) if job_exit == 0 and comparison.is_file() else None
        result = {"schema": "ilinux101-host-run-v1", "vm_exit": code, "job_exit": job_exit,
                  "recipe": bound, "network_enabled": False, "native_ready": False,
                  "module": report and report["module"], "image_identical_to_pinned":
                  bool(report and report["image_identical_to_pinned"])}
        (out / "host-result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        print(json.dumps(result, indent=2))
        return 0 if code == 0 and job_exit == 0 and report else 1
    finally:
        for repo, name in reversed(held):
            subprocess.run(["/bin/sh", str(repo / "tools/lock.sh"), "release", name, OWNER], check=True)


if __name__ == "__main__":
    raise SystemExit(main())
