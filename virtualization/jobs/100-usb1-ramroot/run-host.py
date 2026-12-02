#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the RAM-root sender tests and rehearsal in the retained network-isolated build VM."""
import argparse
from contextlib import ExitStack
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT / "build/community31ay-inputs"
ARCHIVE = "aura-9da61857f9d9262bd64c023fbc1b18315b12d0af.tar.gz"
ARCHIVE_SHA256 = "ead74e8b7f12d90ad64a9fab36dbe91c50720c0f24ea8695c50135759c43f1c9"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_name", help="new usb1-ramroot-* directory name below build")
    name = parser.parse_args().run_name
    if not name.startswith("usb1-ramroot-") or not all(c.isascii() and (c.isalnum() or c == "-") for c in name):
        parser.error("expected a fresh usb1-ramroot-* run name")
    spec = importlib.util.spec_from_file_location("job098_host", ROOT / "virtualization/jobs/098-j716c-omarchy-root/run-host.py")
    host = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = host
    spec.loader.exec_module(host)
    if hashlib.sha256((SOURCE / ARCHIVE).read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Pinned Aura source archive changed")
    out = ROOT / "build" / name
    with ExitStack() as stack:
        for repo in (host.ROOT, host.SIBLING):
            for key in ("quiet", "vm"):
                host.lock(repo, key, "acquire")
                stack.callback(host.lock, repo, key, "release")
        if subprocess.run(["/usr/bin/pgrep", "-x", "vzrun"], stdout=subprocess.DEVNULL).returncode != 1:
            raise RuntimeError("VM already running or process check failed")
        out.mkdir(mode=0o700)
        job = out / "job"
        job.mkdir(mode=0o700)
        for path in (HERE / "run.sh", HERE / "rehearse_ramroot.py",
                     ROOT / "tools/m1n1-client/usb1_ramroot.py",
                     ROOT / "tools/m1n1-client/usb1_ramroot_supervisor.py",
                     ROOT / "tools/m1n1-client/test_usb1_ramroot.py"):
            shutil.copyfile(path, job / path.name)
        (job / "run.sh").chmod(0o755)
        (job / "inputs.sha256").write_text(f"{ARCHIVE_SHA256}  /mnt/source/{ARCHIVE}\n")
        command = ["/usr/bin/caffeinate", "-i", str(host.VM / "bin/vzrun"), "--cpus", "4", "--mem", "8", "--no-net",
                   "--kernel", str(host.VM / "images/alarm/Image-7.1.6-vzrun2-pkg"), "--cmdline",
                   "console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3",
                   "--disk", str(host.VM / "images/alarm/root-btrfs.img"),
                   "--share", f"{job}:job", "--share", f"{SOURCE}:source:ro"]
        vm_exit = host.launch(command, out / "console.log", 600)
        guest = job / "out/exit.txt"
        guest_exit = guest.read_text().strip() if guest.is_file() else "UNKNOWN"
        replay = job / "out/replay.json"
        summary = json.loads(replay.read_text()) if replay.is_file() and replay.stat().st_size else {}
        print(json.dumps({"vm_exit": vm_exit, "guest_exit": guest_exit, "cases": summary.get("cases"),
                          "failures": summary.get("failures")}, indent=1))
        return 0 if vm_exit == 0 and guest_exit == "0" and summary.get("failures") == [] else 1


if __name__ == "__main__":
    raise SystemExit(main())
