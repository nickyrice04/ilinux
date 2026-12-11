#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for ilinux-speaker-voicing (standard library only).

A fake System stands in for the Mac: the bind mount is a line in a fake mountinfo, and
speakerguardd's `selfcheck generate` and `provision activate` import whichever gen.py the mount
makes current and write its speaker graph, as the real ones do. The vendor graph is the stand-in
from test_voicing_profile.py. VM job 112 runs the tool's mechanism on the real generator.
"""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_voicing_profile as mvp  # noqa: E402
import test_voicing_profile as fixture  # noqa: E402


def load(path, name):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


tool = load(HERE / "ilinux-speaker-voicing", "ilinux_speaker_voicing")
VENDOR = fixture.vendor()
NO_VOICING = fixture.PROTECT + "]\n"
FAKE_GEN = f'''# stand-in for speakerguardd's gen.py
VENDOR = {VENDOR!r}
NO_VOICING = {NO_VOICING!r}


def pipewire_conf(m, c=None, wt=None, src=None, voicing_pre=True):
    return VENDOR if voicing_pre else NO_VOICING
'''


class FakeSystem(tool.System):
    def __init__(self, root):
        super().__init__()
        self.root = Path(root)
        self.libexec = self.root / "usr/lib/speakerguardd-v2"
        self.libexec.mkdir(parents=True)
        self.vendor = self.libexec / "gen.py"
        self.vendor.write_text(FAKE_GEN)
        self.run_dir = self.root / "run/ilinux-voicing"
        self.graph = self.root / "run/speakerguardd-graph"
        self.state = self.root / "var/lib/speakerguardd"
        self.state.mkdir(parents=True)
        self.mountinfo = self.root / "mountinfo"
        self.mountinfo.write_text("22 1 0:20 / / rw - btrfs /dev/nvme0n1p4 rw\n")
        self.source = None
        self.voicing_pre = True
        self.activate_fails = False
        self.root_user = True
        self.calls = []

    def is_root(self):
        return self.root_user

    def current_gen(self):
        path = self.source if self.source else self.vendor
        return load(path, f"gen_{len(self.calls)}")

    def write_graph(self, folder):
        (folder / "pipewire").mkdir(parents=True, exist_ok=True)
        text = self.current_gen().pipewire_conf("j716", {}, (), "state", voicing_pre=self.voicing_pre)
        (folder / "pipewire" / "sgv2-j716.conf").write_text(text)

    def run(self, *command, timeout=180):
        self.calls.append(command)
        ok = subprocess.CompletedProcess(command, 0, "", "")
        if command[:2] == ("mount", "--bind"):
            self.source = Path(command[2])
            self.mountinfo.write_text(self.mountinfo.read_text() + f"30 22 0:20 /x {command[3]} ro - btrfs /dev/x rw\n")
            return ok
        if command[:2] == ("mount", "-o"):
            return ok
        if command[0] == "umount":
            self.source = None
            self.mountinfo.write_text("".join(l + "\n" for l in self.mountinfo.read_text().splitlines()
                                              if str(self.vendor) not in l))
            return ok
        if len(command) > 3 and command[3] == "generate":
            try:  # the real generator exits nonzero on any exception, the wrapper's Refused included
                self.write_graph(Path(command[command.index("--pipewire-dir") + 1]).parent)
            except Exception as error:  # noqa: BLE001
                return subprocess.CompletedProcess(command, 1, "", f"{type(error).__name__}: {error}")
            return ok
        if len(command) > 3 and command[3] == "activate":
            if self.activate_fails:
                return subprocess.CompletedProcess(command, 1, "", "activate failed on purpose")
            try:
                self.write_graph(self.graph)
            except Exception as error:  # noqa: BLE001
                return subprocess.CompletedProcess(command, 1, "", f"{type(error).__name__}: {error}")
            (self.graph / "state").write_text("result=pass\nuser=omarchy\n")
            return ok
        if command[0] in ("runuser", "pw-dump"):
            return subprocess.CompletedProcess(command, 0, "[]", "")
        raise AssertionError(f"unexpected command {command}")


class SpeakerVoicing(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.system = FakeSystem(self.temp.name)
        saved = tool.VENDOR_SHA256
        tool.VENDOR_SHA256 = hashlib.sha256(FAKE_GEN.encode()).hexdigest()
        self.addCleanup(setattr, tool, "VENDOR_SHA256", saved)
        self.system.run(self.system.python, "-I", "x", "activate")  # arm: the vendor's graph
        self.system.calls.clear()

    def live(self):
        return tool.generated(self.system)

    def test_apply_caps_the_voicing_and_keeps_the_protect_stage(self):
        record = tool.apply(self.system, "A")
        self.assertTrue(tool.bound(self.system))
        live = self.live()
        self.assertTrue(tool.tag(live).startswith("stage A"))
        self.assertEqual(live, mvp.profile(VENDOR, "A"))
        self.assertTrue(tool.same_protect(mvp, VENDOR, live))
        self.assertEqual(record["stage"], "A")
        wrapped = (self.system.run_dir / "gen.py").read_bytes()
        self.assertTrue(wrapped.startswith(FAKE_GEN.encode()))  # the vendor's own generator, byte for byte
        self.assertEqual((self.system.run_dir / "make_voicing_profile.py").read_bytes(), (HERE / "make_voicing_profile.py").read_bytes())
        steps = [c[:2] if c[0] == "mount" else c[3] for c in self.system.calls if c[0] == "mount" or len(c) > 3]
        self.assertEqual(steps, [("mount", "--bind"), ("mount", "-o"), "generate", "activate"])

    def test_revert_brings_the_vendor_graph_back(self):
        tool.apply(self.system, "A")
        tool.revert(self.system)
        self.assertFalse(tool.bound(self.system))
        self.assertIsNone(tool.tag(self.live()))
        self.assertEqual(self.live(), VENDOR)
        self.assertFalse(self.system.run_dir.exists())

    def test_a_graph_the_profile_refuses_fails_closed(self):
        self.system.voicing_pre = False  # no voicing stage: the wrapper refuses, generation fails
        with self.assertRaises(tool.Stop):
            tool.apply(self.system, "A")
        self.assertFalse(tool.bound(self.system))
        self.assertFalse(self.system.run_dir.exists())

    def test_an_activate_failure_unbinds(self):
        self.system.activate_fails = True
        with self.assertRaises(tool.Stop):
            tool.apply(self.system, "A")
        self.assertFalse(tool.bound(self.system))
        self.assertEqual(self.live(), VENDOR)

    def test_refusals(self):
        self.system.root_user = False
        with self.assertRaises(tool.Stop):
            tool.apply(self.system, "A")
        self.system.root_user = True
        for stage in ("B", "C"):
            with self.assertRaises(tool.Stop):
                tool.apply(self.system, stage)
        (self.system.graph / "state").write_text("result=fail\n")
        with self.assertRaises(tool.Stop):
            tool.apply(self.system, "A")
        (self.system.graph / "state").write_text("result=pass\n")
        tool.apply(self.system, "A")
        with self.assertRaises(tool.Stop):  # already applied
            tool.apply(self.system, "A")
        self.assertEqual(self.system.calls.count(("umount", str(self.system.vendor))), 0)

    def test_another_generator_is_refused(self):
        self.system.vendor.write_text(FAKE_GEN + "# changed\n")
        with self.assertRaises(tool.Stop):
            tool.apply(self.system, "A")
        self.assertFalse(tool.bound(self.system))
        self.assertEqual(self.system.calls, [])

    def test_a_live_graph_with_a_profile_is_refused(self):
        (self.system.graph / "pipewire" / "sgv2-j716.conf").write_text(mvp.profile(VENDOR, "A"))
        with self.assertRaises(tool.Stop):
            tool.apply(self.system, "A")
        self.assertEqual(self.system.calls, [])

    def test_the_wrapper_alone(self):
        folder = Path(self.temp.name) / "wrapper"
        folder.mkdir()
        (folder / "make_voicing_profile.py").write_bytes((HERE / "make_voicing_profile.py").read_bytes())
        (folder / "gen.py").write_text(tool.wrapped(FAKE_GEN, "A", folder / "make_voicing_profile.py"))
        gen = load(folder / "gen.py", "gen_wrapped_alone")
        self.assertEqual(gen.pipewire_conf("j716", voicing_pre=True), mvp.profile(VENDOR, "A"))
        with self.assertRaises(Exception) as caught:  # the wrapper's own copy of the tool: its Refused
            gen.pipewire_conf("j716", voicing_pre=False)
        self.assertEqual(type(caught.exception).__name__, "Refused")

    def test_the_profile_pin(self):
        self.assertEqual(hashlib.sha256((HERE / "make_voicing_profile.py").read_bytes()).hexdigest(), tool.PROFILE_SHA256)


if __name__ == "__main__":
    unittest.main()
