#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for ilinux-speakers (standard library only).

A fake root holds the kit's masks (/etc/systemd/{system,user}/<unit> -> /dev/null); a fake
`systemctl --root` removes and makes them as the real one does offline. VM job 114 runs the tool
with the real systemctl on the kit root's own unit files.
"""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


def load(path, name):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


tool = load(HERE / "ilinux-speakers", "ilinux_speakers")


class FakeSystem(tool.System):
    def __init__(self, root):
        super().__init__(root)
        self.live = False
        self.root_user = True
        self.calls = []

    def is_root(self):
        return self.root_user

    def account(self):
        return "omarchy", 1000, Path("/home/omarchy")

    def run(self, *command, timeout=120):
        self.calls.append(command)
        args = [a for a in command[1:] if not a.startswith("--root=")]
        scope = "user" if "--global" in args else "system"
        args = [a for a in args if a != "--global"]
        verb, units = args[0], args[1:]
        for unit in units:
            link = self.p(f"/etc/systemd/{scope}/{unit}")
            wants = self.p(f"/etc/systemd/{scope}/boot.wants/{unit}")
            if verb == "unmask" and link.is_symlink():
                link.unlink()
            elif verb == "mask":
                link.parent.mkdir(parents=True, exist_ok=True)
                if not link.is_symlink():
                    os.symlink("/dev/null", link)
            elif verb == "enable":
                wants.parent.mkdir(parents=True, exist_ok=True)
                if not wants.is_symlink():
                    os.symlink(f"/usr/lib/systemd/{scope}/{unit}", wants)
            elif verb == "disable" and wants.is_symlink():
                wants.unlink()
        return subprocess.CompletedProcess(command, 0, "", "")

    def enabled(self):
        return sorted(p.name for p in self.root.glob("etc/systemd/*/boot.wants/*"))


class Speakers(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for scope, units in (("system", tool.SYSTEM_UNITS), ("user", tool.USER_UNITS)):
            folder = self.root / f"etc/systemd/{scope}"
            folder.mkdir(parents=True, exist_ok=True)
            for unit in units:
                os.symlink("/dev/null", folder / unit)
        (self.root / "etc/speakerguardd").mkdir(parents=True)
        (self.root / "etc/speakerguardd/provision.conf").write_text("SGV2_BUNDLE=/var/lib/aurora-speaker-upgrade/bundle\n")
        (self.root / "var/lib/aurora-speaker-upgrade/bundle").mkdir(parents=True)
        self.log = self.root / "home/omarchy/ilinux-speaker-20261211/log.txt"
        self.log.parent.mkdir(parents=True)
        self.log.write_text("19:05 [ladder] ladder passed; `ladder --full` adds the full-volume minute\n")
        (self.root / "proc/self").mkdir(parents=True)
        (self.root / "proc/self/mountinfo").write_text("22 1 0:20 / / rw - btrfs /dev/nvme0n1p4 rw\n")
        self.system = FakeSystem(self.root)

    def full_ladder(self):
        with self.log.open("a") as handle:
            handle.write("19:30 [ladder] ladder passed at full volume\n")

    def test_enable_needs_the_full_ladder(self):
        self.assertEqual(tool.main(["enable"], self.system), 1)
        self.assertTrue(all(tool.mask_state(self.system).values()))
        self.full_ladder()
        self.assertEqual(tool.main(["enable"], self.system), 0)
        self.assertFalse(any(tool.mask_state(self.system).values()))
        self.assertEqual(self.system.enabled(), sorted(tool.BOOT_SYSTEM + tool.BOOT_USER))
        resolver = self.root / tool.RESOLVER.lstrip("/")
        self.assertTrue(os.access(resolver, os.X_OK) and tool.RESOLVER_MARK in resolver.read_text())
        record = json.loads((self.root / "etc/ilinux/speakers.json").read_text())
        self.assertEqual(record["speakers"], "enabled")
        self.assertTrue(record["full_ladder_log"].endswith("ilinux-speaker-20261211/log.txt"))

    def test_enable_needs_provisioning(self):
        self.full_ladder()
        (self.root / "etc/speakerguardd/provision.conf").unlink()
        self.assertEqual(tool.main(["enable"], self.system), 1)
        self.assertTrue(all(tool.mask_state(self.system).values()))

    def test_enable_refuses_with_a_capped_profile_bound(self):
        self.full_ladder()
        (self.root / "proc/self/mountinfo").write_text(
            "30 22 0:20 /x /usr/lib/speakerguardd-v2/gen.py ro - tmpfs tmpfs rw\n")
        self.assertEqual(tool.main(["enable"], self.system), 1)
        self.assertTrue(all(tool.mask_state(self.system).values()))

    def test_enable_then_disable(self):
        self.full_ladder()
        self.assertEqual(tool.main(["enable"], self.system), 0)
        self.assertEqual(tool.main(["disable"], self.system), 0)
        self.assertTrue(all(tool.mask_state(self.system).values()))
        self.assertEqual(self.system.enabled(), [])
        self.assertFalse((self.root / tool.RESOLVER.lstrip("/")).exists())
        self.assertEqual(json.loads((self.root / "etc/ilinux/speakers.json").read_text())["speakers"], "disabled")

    def test_a_foreign_resolver_is_left_alone(self):
        self.full_ladder()
        resolver = self.root / tool.RESOLVER.lstrip("/")
        resolver.parent.mkdir(parents=True, exist_ok=True)
        resolver.write_text("#!/bin/sh\necho mine\n")
        self.assertEqual(tool.main(["enable"], self.system), 1)
        self.assertEqual(resolver.read_text(), "#!/bin/sh\necho mine\n")

    def test_the_resolver_stops_at_the_voicing_sink(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "pactl").write_text("#!/bin/sh\necho \"$DEFAULT\"\n")
            (folder / "fallback").write_text("#!/bin/sh\necho \"omarchy $1\"\n")
            (folder / "resolver").write_text(tool.RESOLVER_TEXT)
            for name in ("pactl", "fallback", "resolver"):
                os.chmod(folder / name, 0o755)
            env = {"PATH": f"{folder}:/usr/bin:/bin", "ILINUX_OMARCHY_RESOLVER": str(folder / "fallback")}
            run = lambda default, *args: subprocess.run([str(folder / "resolver"), *args], env=dict(env, DEFAULT=default),
                                                        capture_output=True, text=True).stdout.strip()
            self.assertEqual(run("sgv2.voicing.j716"), "sgv2.voicing.j716")
            self.assertEqual(run("alsa_output.usb-headset"), "omarchy")  # Omarchy resolves the default itself
            self.assertEqual(run("ignored", "effect_input.speakers"), "omarchy effect_input.speakers")
            self.assertEqual(run("ignored", "sgv2.voicing.j716"), "sgv2.voicing.j716")

    def test_root_only_and_usage(self):
        self.system.root_user = False
        self.full_ladder()
        self.assertEqual(tool.main(["enable"], self.system), 1)
        self.assertEqual(tool.main(["disable"], self.system), 1)
        self.assertEqual(tool.main(["status"], self.system), 0)
        self.assertEqual(tool.main(["sideways"], self.system), 2)


if __name__ == "__main__":
    unittest.main()
