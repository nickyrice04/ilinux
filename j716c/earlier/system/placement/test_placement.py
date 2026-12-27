#!/usr/bin/python3 -IBS
# SPDX-License-Identifier: MIT
"""Offline checks. A stub replaces systemd-run, so no scope or unit is created."""
import json
import os
from pathlib import Path
import re
import runpy
import signal
import socket
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TOOL = HERE / "eyelinux-build"
M = runpy.run_path(str(TOOL))
S = runpy.run_path(str(HERE / "shares.py"))
UID = os.getuid()
MANAGER = f"/user.slice/user-{UID}.slice/user@{UID}.service"
TERMINAL = f"0::{MANAGER}/orca.slice/term.scope\n"
STUB = """#!/usr/bin/python3 -IBS
import json, os, sys
from pathlib import Path
here = Path(__file__).parent
with (here / "calls").open("a") as log:
    print(json.dumps(sys.argv[1:]), file=log)
(here / "member").write_text("0::%s/background.slice/run-1.scope\\n")
command = sys.argv[sys.argv.index("--") + 1:]
os.execvp(command[0], command)
""" % MANAGER
PROBE = """import json,os,sys
print(json.dumps([sys.argv[1:],os.getcwd(),sorted(os.sched_getaffinity(0)),os.nice(0),os.getpid()]))"""


class Launcher(unittest.TestCase):
    def setUp(self):
        # Disk-backed on purpose. Never /dev/shm.
        self.temp = tempfile.TemporaryDirectory(dir=HERE, prefix=".test-")
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)

    def topology(self):
        board = self.dir / "board"
        board.write_bytes(b"apple,j716c\0apple,t6050\0")
        for key in ("online", "present"):
            (self.dir / key).write_text("0-17")
        for i in range(18):
            info = self.dir / f"cpu{i}/topology"
            info.mkdir(parents=True)
            (info / "cluster_id").write_text(str(i // 6))
            (info / "core_id").write_text(str(i % 6))
            (info.parent / "cpu_capacity").write_text(str(754 if i < 12 else 1024))
        return board

    def test_affinity_only_narrows(self):
        board = self.topology()
        def got(mask, nice=0):
            return M["profile"](self.dir, board, set(mask), nice)
        self.assertEqual(got(range(18)), (set(range(12)), 10))
        self.assertEqual(got([0, 1, 2, 3, 14, 15]), ({0, 1, 2, 3}, 10))
        self.assertEqual(got([2]), ({2}, 10))
        self.assertEqual(got(range(12, 18)), (set(range(12, 18)), 10))
        self.assertEqual([got([2], n)[1] for n in (-5, 0, 10, 16, 19)], [10, 10, 10, 16, 19])
        for bad in ([], [18]):
            self.assertRaises(ValueError, got, bad)
        (self.dir / "cpu12/cpu_capacity").write_text("754")
        self.assertRaises(ValueError, got, range(18))

    def scope(self, path, runtime=True):
        member = self.dir / "member"
        member.write_text(path)
        if runtime and not (self.dir / "systemd").exists():
            (self.dir / "systemd").mkdir()
            with socket.socket(socket.AF_UNIX) as s:
                # A relative name avoids the AF_UNIX path length limit.
                old = os.getcwd()
                os.chdir(self.dir / "systemd")
                try:
                    s.bind("private")
                finally:
                    os.chdir(old)
        return M["scope"](member, self.dir, str(self.dir) if runtime else None, UID)

    def test_group_choice(self):
        prefix, _ = self.scope(TERMINAL)
        self.assertIn("--slice=background.slice", prefix)
        self.assertEqual(self.scope(f"0::{MANAGER}/background.slice/run-1.scope\n"),
                         ([], "already in background.slice"))
        for outside in ("0::/\n", "0::/system.slice/x.service\n", "1:cpu:/\n", "0::/user.slice/user-0.slice/x\n"):
            self.assertEqual(self.scope(outside)[0], [])
        group = self.dir / MANAGER.lstrip("/") / "orca.slice"
        (group / "term.scope").mkdir(parents=True)
        for name, free, capped in (("memory.max", "max", "1073741824"), ("memory.high", "max", "1"),
                                   ("memory.swap.max", "max", "0"), ("cpu.max", "max 100000", "50000 100000")):
            for level in (group, group / "term.scope"):
                (level / name).write_text(capped + "\n")
                self.assertEqual(self.scope(TERMINAL), ([], f"kept inside an inherited {name} limit"))
                (level / name).write_text(free + "\n")
                self.assertTrue(self.scope(TERMINAL)[0])

    def test_missing_manager(self):
        self.assertEqual(self.scope(TERMINAL, runtime=False), ([], "user service manager unavailable"))

    def test_worker_count(self):
        for argv, want in ((["make", "-j12"], 12), (["/usr/bin/make", "-j", "8", "all"], 8), (["ninja"], None),
                           (["cmake", "--build", "b", "--parallel", "18"], 18), (["cargo", "build", "--jobs=6"], 6),
                           (["make", "-j"], None), (["make", "V=a -j9"], None), (["./foo-j3", "-j4"], None),
                           (["make", "x-j3"], None), (["ninja", "-j4", "-j2"], 2)):
            self.assertEqual(M["workers"](argv), want, argv)

    def run_tool(self, args, code=0, env=None, **kw):
        out = subprocess.run([self.dir / "tool", *args], capture_output=True, text=True, timeout=20,
                             cwd=self.dir, env={"PATH": "/usr/bin", "LANG": "C", "HOME": str(self.dir),
                                                "XDG_RUNTIME_DIR": str(self.dir), **(env or {})}, **kw)
        self.assertEqual(out.returncode, code, out.stderr)
        return out

    def install(self):
        self.scope(TERMINAL)
        text = TOOL.read_text()
        for old, new in (('RUNNER = "/usr/bin/systemd-run"', f"RUNNER = {str(self.dir / 'runner')!r}"),
                         ('CGROUP = Path("/sys/fs/cgroup")', f"CGROUP = Path({str(self.dir)!r})"),
                         ('MEMBER = Path("/proc/self/cgroup")', f"MEMBER = Path({str(self.dir / 'member')!r})")):
            self.assertEqual(text.count(old), 1)
            text = text.replace(old, new)
        for name, body in (("tool", text), ("runner", STUB)):
            (self.dir / name).write_text(body)
            (self.dir / name).chmod(0o700)

    def calls(self):
        log = self.dir / "calls"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def test_launch(self):
        self.install()
        mine, nice = os.sched_getaffinity(0), os.nice(0)
        special = ["", "A B", "'\"\\*", "$HOME", "$(touch changed)", "${X}", "%n", "Ω\nend", "--", "-j4"]
        command = ["/usr/bin/python3", "-IBS", "-c", PROBE, *special]
        # Preview never runs the command or joins a group.
        shown = json.loads(self.run_tool(["--dry-run", "--", *command]).stdout)
        self.assertEqual((shown["argv"], shown["group"], self.calls()), (command, "moved to background.slice", []))
        with subprocess.Popen([self.dir / "tool", "--", *command], cwd=self.dir, stdout=subprocess.PIPE, text=True,
                              env={"PATH": "/usr/bin", "XDG_RUNTIME_DIR": str(self.dir)}) as child:
            got = json.loads(child.communicate(timeout=20)[0])
        want = sorted((mine & set(range(12))) or mine)
        self.assertEqual(got, [special, str(self.dir), want, max(10, nice), child.pid])
        self.assertEqual(self.calls()[0][-len(command) - 1:], ["--", *command])
        self.assertIn("--expand-environment=no", self.calls()[0])
        (self.dir / "member").write_text(TERMINAL)
        got = json.loads(self.run_tool(["--all-cpus", "--", *command]).stdout)
        self.assertEqual(got[2], sorted(mine))
        # nproc-style sizing inside the build follows the narrowed mask.
        (self.dir / "member").write_text(TERMINAL)
        self.assertEqual(int(self.run_tool(["--", "nproc"]).stdout), len(want))

    def test_environment_and_statuses(self):
        self.install()
        for locale in ({}, {"LC_CTYPE": "C"}, {"LC_CTYPE": "C.UTF-8"}):
            (self.dir / "member").write_text(TERMINAL)
            env = {"PATH": "/usr/bin", "LANG": "C", "XDG_RUNTIME_DIR": str(self.dir), "VALUE": "a $b", **locale}
            # The stub is itself Python and coerces the locale, so compare what reaches it.
            runner = self.dir / "runner"
            runner.write_text("#!/bin/sh\nwhile [ \"$1\" != -- ]; do shift; done\nshift\nexec \"$@\"\n")
            out = subprocess.run([self.dir / "tool", "--", "/usr/bin/env", "-0"], env=env, capture_output=True,
                                 text=True, timeout=20, cwd=self.dir)
            seen = dict(item.split("=", 1) for item in out.stdout.split("\0") if item)
            for shell in ("PWD", "SHLVL", "_", "OLDPWD"):
                seen.pop(shell, None)
            self.assertEqual(seen, env)
        python = ["/usr/bin/python3", "-IBS", "-c"]
        self.run_tool(["--", *python, "raise SystemExit(37)"], 37)
        self.run_tool(["--", "/bin/sh", "-c", "kill -TERM $$"], -signal.SIGTERM)
        self.run_tool(["--", "/bin/sh", "-c", "kill -PIPE $$"], -signal.SIGPIPE)
        self.run_tool(["make"], 2)
        self.run_tool(["--dry-run", "--dry-run", "--", "make"], 2)

    def test_unusable_commands_skip_the_scope(self):
        self.install()
        (self.dir / "noexec").write_text("echo no")
        self.run_tool(["--", "no-such-executable"], 127)
        self.run_tool(["--", "./noexec"], 126)
        self.assertEqual(self.calls(), [])

    def test_notes(self):
        self.install()
        width = len(os.sched_getaffinity(0) & set(range(12))) or len(os.sched_getaffinity(0))
        (self.dir / "Makefile").write_text("all:\n\t@true\n")
        err = self.run_tool(["--", "make", f"-j{width + 1}"]).stderr
        self.assertIn(f"{width + 1} jobs on {width} allowed CPUs", err)
        (self.dir / "member").write_text("0::/\n")
        self.assertIn("Only programs in this slice", self.run_tool(["--", "make", "-j1"]).stderr)

    def test_nested_make_joins_once(self):
        self.install()
        (self.dir / "Makefile").write_text("all:\n\t+./tool -- $(MAKE) -f Child\n")
        (self.dir / "Child").write_text("all: a b\na b:\n\t@echo \"$@ $(MAKEFLAGS)\"\n")
        for style in ("pipe", "fifo"):
            (self.dir / "member").write_text(TERMINAL)
            (self.dir / "calls").unlink(missing_ok=True)
            out = self.run_tool(["--", "make", "-j2", "--jobserver-style=" + style], env={"TMPDIR": str(self.dir)})
            self.assertEqual(len(self.calls()), 1)
            self.assertNotIn("jobserver unavailable", out.stderr)
            self.assertIn("--jobserver-auth=" + ("fifo:" if style == "fifo" else ""), out.stdout)


class Shares(unittest.TestCase):
    def one(self, name, where, mode="concur"):
        return S["compare"](mode)[name][where]["shared_cpu"]

    def test_hand_worked_ratios(self):
        for where in ("browser", "compositor"):
            # Alone in its group on a CPU, a build's nice value divides out.
            self.assertEqual(self.one("ordinary", where), 50.0)
            self.assertEqual(self.one("nice 10 only", where), 50.0)
            self.assertEqual(self.one("eyelinux-build now", where), 50.0)
            self.assertEqual(self.one("candidate", where), round(100 * 1024 / (1024 + 307), 1))
        self.assertEqual(self.one("eyelinux-build now", "same terminal"), round(100 * 1024 / (1024 + 110), 1))
        # A light scope inside app.slice only yields to its app.slice siblings.
        self.assertEqual(self.one("eyelinux-background now", "browser"), 80.0)
        self.assertEqual(self.one("eyelinux-background now", "compositor"), 50.0)

    def test_kernel_constants(self):
        tree = next((ROOT / "summit/sleep/upstream/src58").glob("linux-*/kernel/sched"), None)
        if tree is None:
            self.skipTest("kernel source absent")
        core = (tree / "core.c").read_text()
        body = core.split("const int sched_prio_to_weight[40] = {")[1].split("};")[0]
        self.assertEqual([int(n) for n in re.findall(r"(?<![-\w/])\d+(?=,)", body)], S["NICE"])
        self.assertIn("DEFINE_STATIC_CALL(calc_group_shares, calc_concur_shares);", (tree / "fair.c").read_text())


if __name__ == "__main__":
    unittest.main()
