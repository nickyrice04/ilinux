#!/usr/bin/python3 -IBS
# SPDX-License-Identifier: MIT
"""One-at-a-time checks using synthetic inputs and a disposable desktop home."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
NAME = "eyelinux-build"
MANAGE = [sys.executable, "-IBS", HERE / "manage.py"]
PYTHON = ["/usr/bin/python3", "-IBS", "-c"]
TARGET = list(range(12))
PROBE = """import json,os,sys
print(json.dumps([sys.argv[1:],os.getcwd(),sorted(os.sched_getaffinity(0)),
    os.nice(0),os.getpid(),*[os.getenv(k) for k in
    ('MAKEFLAGS','CARGO_MAKEFLAGS','CMAKE_BUILD_PARALLEL_LEVEL','VALUE')]]))
"""


def need(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def topology(root):
    profile = runpy.run_path(str(HERE / NAME))["profile"]
    board = root / "board"
    board.write_bytes(b"apple,j716c\x00apple,t6050\x00")
    for key in ("online", "present"):
        (root / key).write_text("0-17")
    for i in range(18):
        node = root / f"cpu{i}"
        info = node / "topology"
        info.mkdir(parents=True)
        (info / "cluster_id").write_text(str(i // 6))
        (info / "core_id").write_text(str(i % 6))
        (node / "cpu_capacity").write_text(str(754 if i < 12 else 1024))
    for value in (-5, 0, 10, 16, 19):
        need(profile(root, board, set(TARGET), value) == max(value, 10), "priority floor")
    for path, replacement in [(board, "apple,j716c-extra"), (root / "online", "0-16"),
                              (root / "cpu12/cpu_capacity", "754"),
                              (root / "cpu1/topology/core_id", "0"),
                              (root / "cpu7/topology/cluster_id", "2")]:
        original = path.read_bytes()
        path.write_text(replacement)
        try:
            profile(root, board, set(range(18)), 0)
        except ValueError:
            pass
        else:
            raise RuntimeError("accepted incompatible topology")
        path.write_bytes(original)
    print("PASS topology, capacity, numbering, priority floor", flush=True)


def trial(home):
    before = os.sched_getaffinity(0), os.nice(0)
    need(before == (set(range(18)), 8), "Run with nice -n 8 from normal CPU affinity")
    ninja, cmake = (shutil.which(tool) for tool in ("ninja", "cmake"))
    need(ninja and cmake, "CMake and Ninja are required for the integration checks")
    binpath = home / ".local/bin"
    binpath.mkdir(parents=True, mode=0o700)
    exe = binpath / NAME
    cwd = home / "test project Ω"
    cwd.mkdir()
    env = dict(HOME=str(home), TMPDIR=str(home), PATH=f"{binpath}:/usr/bin", LANG="C.UTF-8")

    def call(argv, expected=0, extra=None, **kw):
        with subprocess.Popen(argv, cwd=cwd, env=env | (extra or {}), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kw) as child:
            out, err = child.communicate(timeout=15)
            need(child.returncode == expected, (argv, child.returncode, out, err))
            return out, err, child.pid

    def control(mode, result=0):
        return call([*MANAGE, mode], result)

    control("status")
    control("verify", 1)
    exe.symlink_to("absent")
    for action in ("install", "undo"):
        control(action, 1)
    need(exe.is_symlink(), "broken link removed")
    exe.unlink()
    shutil.copyfile(HERE / NAME, exe)
    exe.chmod(0o700)
    for action in ("install", "verify", "undo"):
        control(action, 1)
    need(exe.read_bytes() == (HERE / NAME).read_bytes(), "unmanaged command changed")
    exe.unlink()
    control("install")
    inode = exe.stat().st_ino
    control("install")
    control("verify")
    need(exe.stat().st_ino == inode and exe.stat().st_mode & 0o777 == 0o700, "non-idempotent install")
    print("PASS owner installation, conflicts, idempotence", flush=True)

    special = ["", "A B", "'\"\\*", "$VALUE", "$(touch changed)", ";touch changed", "Ω\nend", "--jobs=4"]
    variables = dict(MAKEFLAGS=" --jobserver-auth=7,8 -j", CARGO_MAKEFLAGS=" --jobserver-auth=7,8",
                     CMAKE_BUILD_PARALLEL_LEVEL="3", VALUE="literal a * b")
    args = [*PYTHON, PROBE, *special]
    preview = json.loads(call([NAME, "--dry-run", "--", *args])[0])
    need((preview["argv"], preview["cwd"], preview["cpus"], preview["nice"]) ==
         (args, str(cwd), TARGET, 10), "dry-run drift")
    call([NAME, "--dry-run", "--", "/usr/bin/touch", "changed"])
    for command in (["cargo", "build", "--jobs", "12"], ["make", "-j3", "VAR=abc def"],
                    ["ninja", "-C", "build", "-j12"], ["cmake", "--build", "build", "--parallel", "12"]):
        printed = json.loads(call([NAME, "--dry-run", "--", *command])[0])
        need(printed["argv"] == command, "preview changed tool options")
    out, _, pid = call([NAME, "--", *args], extra=variables)
    need(json.loads(out) == [special, str(cwd), TARGET, 10, pid, *variables.values()], "exec mismatch")
    # Use an external reporter so another Python interpreter cannot coerce C.
    for locale in ({}, {"LC_CTYPE": "C"}, {"LC_CTYPE": ""}, {"LC_CTYPE": "C.UTF-8"}):
        exact = {"LANG": "C", **locale, **variables}
        expected = call(["/usr/bin/env", "-0"], extra=exact)[0]
        actual = call([NAME, "--", "/usr/bin/env", "-0"], extra=exact)[0]
        need(sorted(expected.split("\0")) == sorted(actual.split("\0")), "environment drift")
    out = call(["nice", "-n", "10", NAME, "--", *args])[0]
    need(json.loads(out)[3] == 18, "priority raised")
    call(["taskset", "-c", "12", NAME, "--", "touch", "changed"], 125)
    need(not (cwd / "changed").exists(), "unexpected command ran")
    call([NAME, "make"], 2)
    call([NAME, "--", "no-such-executable"], 127)
    (cwd / "noexec").write_text("echo no")
    call([NAME, "--", "./noexec"], 126)
    call([NAME, "--", *PYTHON, "raise SystemExit(37)"], 37)
    call([NAME, "--", *PYTHON, "raise SystemExit(-7)"], 249)
    call([NAME, "--", "/bin/sh", "-c", "kill -TERM $$"], -signal.SIGTERM)
    call([NAME, "--", "/bin/sh", "-c", "kill -PIPE $$"], -signal.SIGPIPE)
    print("PASS exact argv, environment, working directory, PID, preview, affinity, nice, statuses and signals",
          flush=True)

    # Only one leaf compiles. The parent jobserver advertises twelve slots.
    source = "int sum(int a,int b) { return a + b; }\n"
    (cwd / "a.c").write_text(source)
    (cwd / "Makefile").write_text("all:\n\t+eyelinux-build -- $(MAKE) -f Child all\n")
    (cwd / "Child").write_text("all:\n\t@echo \"$(MAKEFLAGS)\"\n\tcc -c a.c -o make.o\n")
    for style in ("pipe", "fifo"):
        out, err, _ = call([NAME, "--", "make", "-j12", f"--jobserver-style={style}"])
        need("--jobserver-auth=" in out and "-j12" in out and not err.strip(), (out, err))
        need(("auth=fifo:" in out) == (style == "fifo"), "jobserver style changed")
    print("PASS recursive GNU Make, pipe and FIFO jobservers, single-leaf C builds", flush=True)

    (cwd / "CMakeLists.txt").write_text("""cmake_minimum_required(VERSION 3.20)
project(BuildCheck NONE)
add_custom_target(sample ALL COMMAND /usr/bin/cc -c ${CMAKE_SOURCE_DIR}/a.c -o sample.o VERBATIM)
""")
    call([cmake, "-S", ".", "-B", "build", "-G", "Ninja", f"-DCMAKE_MAKE_PROGRAM={ninja}"])
    for command in ([cmake, "--build", "build", "--parallel", "12"], [ninja, "-C", "build", "-j12"]):
        call([NAME, "--", *command])
        obj = cwd / "build/sample.o"
        need(obj.read_bytes() == (cwd / "make.o").read_bytes(), "compiler outputs differ")
        obj.unlink()
    print("PASS CMake and Ninja single-leaf C builds match Make object bytes",
          hashlib.sha256((cwd / "make.o").read_bytes()).hexdigest(), flush=True)

    os.link(exe, home / "other")
    control("undo", 1)
    (home / "other").unlink()
    exe.chmod(0o755)
    control("verify", 1)
    exe.chmod(0o700)
    pristine = exe.read_bytes()
    exe.write_bytes(pristine[:-1] + b"#")
    for action in ("verify", "install", "undo"):
        control(action, 1)
    need(exe.read_bytes().endswith(b"#"), "edit removed")
    exe.write_bytes(pristine)
    control("undo")
    control("undo")
    need(not list(binpath.iterdir()), "leftover install")
    binpath.chmod(0o777)
    control("install", 1)
    binpath.chmod(0o700)
    stored = home / "actual-bin"
    binpath.rename(stored)
    binpath.symlink_to(stored)
    control("install", 1)
    need(not list(stored.iterdir()), "followed a link or used an unsafe bin")
    need(before == (os.sched_getaffinity(0), os.nice(0)), "parent placement changed")
    print("PASS edited files, hard links, unsafe directories, symlinks, clean rollback, parent unchanged", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="eyelinux-build-check-") as temporary:
        home = Path(temporary)
        topology(home)
        trial(home)
