"""Compile the optional kernel 58 observation patch in disposable storage.

Only the Rust object is built, using this project's existing 58-dart1 metadata.
No kernel link, module, package, installation or interaction with a GPU.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
SUMMIT = HERE.parent
REV = "84734bd09c79f298a478c7483a1ba611621d6964"
TREE = SUMMIT / "sleep/upstream/src58" / ("linux-" + REV)
DRIVER = Path("drivers/gpu/drm/asahi")
BUILD = SUMMIT / "dart/lab/build58"
TOOL = SUMMIT / "toolchain"
PATCH = HERE / "g17-poll-state.patch"
FLAGS_SHA = "f1a223c128eed48252e978baf47a152fe3e137dbe505877f7c2b45cfab7efc2f"


def temperature():
    data = json.loads(Path("/run/ilinux-cpu/thermal.json").read_bytes())
    if (Path("/sys/class/power_supply/macsmc-ac/online").read_text().strip() != "1"
            or not -1 < time.time() - data["t"] < 4
            or not 0 < data["die_c"] < 75):
        raise RuntimeError("build requires AC and a fresh, cool temperature reading")
    return data["die_c"]


def build(scratch):
    if os.geteuid() == 0:
        raise RuntimeError("run as the project owner")
    src = scratch / DRIVER
    shutil.copytree(TREE / DRIVER, src)
    subprocess.run(["/usr/bin/patch", "--batch", "--fuzz=0", "-p1", "-i", PATCH],
                   cwd=scratch, check=True, stdout=subprocess.PIPE, timeout=10)
    # Reuse compiler options only. Never execute the saved command or use
    # its original output paths. The dependency tree remains read-only.
    raw = (BUILD / DRIVER / ".asahi_core.o.cmd").read_bytes()
    if hashlib.sha256(raw).hexdigest() != FLAGS_SHA:
        raise ValueError("unexpected local Rust build options")
    args = shlex.split(raw.decode().splitlines()[0].split(" rustc ", 1)[1])
    args = args[:args.index("--out-dir")]
    args[args.index("@./include/generated/rustc_cfg")] = "@" + str(BUILD / "include/generated/rustc_cfg")
    args[args.index("./rust/")] = str(BUILD / "rust")
    env = dict(PATH="/usr/bin", HOME=str(scratch), TMPDIR=str(scratch),
               LD_LIBRARY_PATH=str(TOOL / "rust/lib"), OBJTREE=str(BUILD),
               RUST_MODFILE=str(DRIVER / "aurora"), RUSTC_BOOTSTRAP="1")
    tool = TOOL / "rust/bin/rustc"
    version = subprocess.check_output([tool, "--version"], env=env, text=True).strip()
    out = scratch / "asahi_core.o"
    cmd = ["/usr/bin/nice", "-n", "17", tool, *args, "-Cdebuginfo=0", "--emit=obj",
           "-o", out, src / "asahi_core.rs"]
    peak = temperature()
    start = time.monotonic()
    with subprocess.Popen(cmd, cwd=scratch, env=env, stdin=subprocess.DEVNULL) as proc:
        try:
            while proc.poll() is None:
                peak = max(peak, temperature())
                if time.monotonic() - start > 180:
                    raise TimeoutError("Rust object time limit")
                try:
                    proc.wait(0.5)
                except subprocess.TimeoutExpired:
                    continue
            if proc.returncode:
                raise RuntimeError("driver object build failed")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    obj = out.read_bytes()
    if not obj.startswith(b"\x7fELF") or b"poll_state render_rescan=" not in obj:
        raise ValueError("missing poll_state in driver object")
    return dict(revision=REV, metadata=(BUILD / "include/config/kernel.release").read_text().strip(),
                rustc=version, patch_sha256=hashlib.sha256(PATCH.read_bytes()).hexdigest(),
                seconds=round(time.monotonic() - start, 2), peak_c=peak,
                object_size=len(obj), poll_state_in_object=True)


if __name__ == "__main__":
    with (SUMMIT / "rollout/lab.lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with tempfile.TemporaryDirectory(dir=HERE) as directory:
            result = build(Path(directory))
        print(json.dumps(result, indent=2))
