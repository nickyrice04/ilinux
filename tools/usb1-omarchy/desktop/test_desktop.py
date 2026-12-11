# SPDX-License-Identifier: MIT
"""Offline tests for the iLinux desktop add-ons: ilinux-displays, install-desktop and the J716 mic graph."""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DISPLAYS = HERE / "ilinux-displays"


def load(path, name):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


installer = load(HERE / "install-desktop", "install_desktop")
make = load(HERE / "make_command.py", "make_desktop_command")

LIVE = [
    {"name": "eDP-1", "width": 3456, "height": 2234, "refreshRate": 120.0, "scale": 2.0, "disabled": False,
     "mirrorOf": "none", "x": 0, "y": 0},
    {"name": "HDMI-A-1", "width": 3840, "height": 2160, "refreshRate": 60.0, "scale": 2.0, "disabled": False,
     "mirrorOf": "none", "x": 1728, "y": 0},
]
STUB = """#!/bin/bash
echo "$(basename "$0") $*" >> "$STUB_LOG"
case "$(basename "$0") $*" in
  "hyprctl monitors all -j") cat "$STUB_MONITORS" ;;
  "omarchy-hyprland-monitor-internal-mirror on") echo mirror > "$HOME/.local/state/omarchy/toggles/hypr/internal-monitor-mirror.lua" ;;
  "omarchy-hyprland-monitor-internal off") echo off > "$HOME/.local/state/omarchy/toggles/hypr/internal-monitor-disable.lua" ;;
esac
exit 0
"""
TEMPLATE = """{
  // Extend the Quickshell Omarchy menu with JSONC.
  //
  // "personal": {"icon":"","label":"Personal"},
  "personal": {"icon": "x", "label": "Personal"},
  "personal.notes": {"icon": "y", "label": "Notes", "action": "omarchy-launch-editor ~/notes"},
}
"""


class Displays(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        t = Path(self.temp.name)
        self.home, self.bin, self.drm = t / "home", t / "bin", t / "drm"
        for d in (self.home, self.bin, self.drm):
            d.mkdir()
        for name in ("hyprctl", "omarchy-notification-send", "omarchy-hyprland-monitor-internal-mirror",
                     "omarchy-hyprland-monitor-internal"):
            (self.bin / name).write_text(STUB)
            os.chmod(self.bin / name, 0o755)
        for name in ("card0-eDP-1", "card1-HDMI-A-1", "card1-DP-1", "card1-DP-2", "card1-DP-3", "card1", "renderD128"):
            (self.drm / name).mkdir()
        self.toggles = self.home / ".local/state/omarchy/toggles/hypr"
        self.toggles.mkdir(parents=True)
        self.log = t / "log"
        self.monitors(LIVE)

    def monitors(self, live):
        (Path(self.temp.name) / "monitors.json").write_text(json.dumps(live))

    def run_tool(self, *args):
        env = {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin", "ILINUX_DRM_PATH": str(self.drm),
               "STUB_LOG": str(self.log), "STUB_MONITORS": str(Path(self.temp.name) / "monitors.json")}
        return subprocess.run([sys.executable, "-I", "-B", str(DISPLAYS), *args], env=env, capture_output=True,
                              text=True, timeout=20)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def layout(self):
        return (self.toggles / "ilinux-displays.lua").read_text()

    def test_extend_left_covers_every_port_and_keeps_the_live_mode(self):
        (self.toggles / "internal-monitor-mirror.lua").write_text("x")
        done = self.run_tool("extend", "left")
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = self.layout().splitlines()
        self.assertEqual(lines[0], "-- iLinux displays: left")
        self.assertEqual(lines[2:], [
            'hl.monitor({ output = "DP-1", mode = "preferred", position = "auto-left", scale = "auto" })',
            'hl.monitor({ output = "DP-2", mode = "preferred", position = "auto-left", scale = "auto" })',
            'hl.monitor({ output = "DP-3", mode = "preferred", position = "auto-left", scale = "auto" })',
            'hl.monitor({ output = "HDMI-A-1", mode = "3840x2160@60.00", position = "auto-left", scale = 2 })',
        ])
        self.assertFalse((self.toggles / "internal-monitor-mirror.lua").exists())
        self.assertIn("hyprctl reload", self.calls())
        self.assertEqual(self.run_tool("is", "left").returncode, 0)
        self.assertEqual(self.run_tool("is", "right").returncode, 1)

    def test_each_side_maps_to_hyprland(self):
        for side, position in (("right", "auto-right"), ("above", "auto-up"), ("below", "auto-down")):
            self.assertEqual(self.run_tool("extend", side).returncode, 0)
            self.assertIn(f'position = "{position}"', self.layout())

    def test_builtin_only_turns_every_external_off(self):
        self.assertEqual(self.run_tool("builtin-only").returncode, 0)
        self.assertIn('hl.monitor({ output = "HDMI-A-1", disabled = true })', self.layout())
        self.assertNotIn("eDP-1", self.layout())

    def test_builtin_only_refuses_without_a_built_in_display(self):
        self.monitors(LIVE[1:])
        self.assertEqual(self.run_tool("builtin-only").returncode, 1)
        self.assertFalse((self.toggles / "ilinux-displays.lua").exists())

    def test_mirror_and_external_only_are_omarchys_toggles(self):
        self.run_tool("extend", "left")
        done = self.run_tool("mirror")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((self.toggles / "ilinux-displays.lua").exists())
        self.assertIn("omarchy-hyprland-monitor-internal-mirror on", self.calls())
        self.assertEqual(self.run_tool("is", "mirror").returncode, 0)
        done = self.run_tool("external-only")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((self.toggles / "internal-monitor-mirror.lua").exists())
        self.assertIn("omarchy-hyprland-monitor-internal off", self.calls())
        self.assertEqual(self.run_tool("is", "external-only").returncode, 0)

    def test_mirror_needs_an_external_display(self):
        self.monitors(LIVE[:1])
        self.assertEqual(self.run_tool("mirror").returncode, 1)
        self.assertNotIn("omarchy-hyprland-monitor-internal-mirror on", self.calls())

    def test_auto_removes_the_layout_and_omarchys_toggles(self):
        self.run_tool("extend", "above")
        (self.toggles / "internal-monitor-disable.lua").write_text("x")
        self.assertEqual(self.run_tool("auto").returncode, 0)
        self.assertEqual(sorted(p.name for p in self.toggles.iterdir()), [])
        self.assertEqual(self.run_tool("is", "auto").returncode, 0)

    def test_a_strange_monitor_name_never_reaches_the_lua(self):
        self.monitors(LIVE + [{"name": 'DP-4", disabled = true }) os.execute("x', "width": 1, "height": 1,
                               "refreshRate": 60, "scale": 1, "disabled": False, "mirrorOf": "none"}])
        self.assertEqual(self.run_tool("extend", "right").returncode, 0)
        self.assertNotIn("os.execute", self.layout())

    def test_status_and_usage(self):
        done = self.run_tool("status")
        self.assertEqual(done.returncode, 0)
        self.assertIn("HDMI-A-1: 3840x2160@60.00 scale 2", done.stdout)
        self.assertEqual(self.run_tool("extend", "sideways").returncode, 2)


class Installer(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        t = Path(self.temp.name)
        self.home = installer.Home(t / "home")
        self.home.home.mkdir()
        card, limiter = t / "AppleJ716HPAI", t / "manifest.ttl"
        card.mkdir()
        limiter.write_text("")
        saved = (installer.CARD, installer.LIMITER)
        installer.CARD, installer.LIMITER = card, limiter
        self.addCleanup(lambda: (setattr(installer, "CARD", saved[0]), setattr(installer, "LIMITER", saved[1])))
        self.files = {name: (HERE / name).read_bytes() for name in installer.FILES}

    def menu(self, text=TEMPLATE):
        self.home.menu.parent.mkdir(parents=True, exist_ok=True)
        self.home.menu.write_text(text)

    def test_install_adds_the_rows_and_keeps_the_users(self):
        self.menu()
        installer.install(self.home, self.files, "test", restart=False)
        rows = installer.omarchy_parse(self.home.menu.read_text())
        self.assertEqual(rows["personal.notes"]["action"], "omarchy-launch-editor ~/notes")
        for key, value in installer.MENU.items():
            self.assertEqual(rows[key], value)
        self.assertTrue(os.access(self.home.bin, os.X_OK))
        rule = self.home.rule.read_text()
        self.assertIn(f'filter-path = "{self.home.audio}"', rule)
        self.assertIn('api.alsa.path = "hw:AppleJ716HPAI,0"', rule)
        self.assertEqual(self.home.audio.read_bytes(), self.files["mic-j716.json"])
        self.assertTrue(self.home.installer.exists())
        installer.install(self.home, self.files, "again", restart=False)  # idempotent
        self.assertEqual(self.home.menu.read_text().count(installer.BEGIN), 1)

    def test_undo_restores_the_menu_byte_for_byte(self):
        self.menu()
        installer.install(self.home, self.files, "test", restart=False)
        installer.undo(self.home, restart=False)
        self.assertEqual(self.home.menu.read_text(), TEMPLATE)
        for path in (self.home.bin, self.home.audio, self.home.rule, self.home.record, self.home.installer):
            self.assertFalse(path.exists(), path)

    def test_a_menu_file_it_created_goes_on_undo(self):
        installer.install(self.home, self.files, "test", restart=False)
        self.assertIn("setup.displays.left", installer.omarchy_parse(self.home.menu.read_text()))
        installer.undo(self.home, restart=False)
        self.assertFalse(self.home.menu.exists())

    def test_a_menu_omarchy_cannot_read_is_left_alone(self):
        broken = '{\n  "a": {"label": "A"}, // a comment after a value\n}\n'
        self.menu(broken)
        with self.assertRaises(installer.Stop):
            installer.install(self.home, self.files, "test", restart=False)
        self.assertEqual(self.home.menu.read_text(), broken)
        self.assertFalse(self.home.bin.exists())

    def test_it_refuses_another_mac_and_a_missing_limiter(self):
        installer.CARD = Path(self.temp.name) / "AppleJ714HPAI"
        with self.assertRaises(installer.Stop):
            installer.install(self.home, self.files, "test", restart=False)
        self.assertFalse(self.home.menu.exists())

    def test_files_must_match_their_pins(self):
        folder = Path(self.temp.name) / "files"
        folder.mkdir()
        for name, data in self.files.items():
            (folder / name).write_bytes(data)
        installer.files_from(folder=folder)
        (folder / "mic-j716.json").write_bytes(b"{}")
        with self.assertRaises(installer.Stop):
            installer.files_from(folder=folder)

    def test_the_parser_matches_omarchys(self):
        self.assertEqual(installer.omarchy_parse("{\n  // x\n  \"a\": {\"b\": 1},\n}\n"), {"a": {"b": 1}})
        self.assertEqual(installer.omarchy_parse('{"items": {"a": {}}}'), {"a": {}})
        with self.assertRaises(ValueError):
            installer.omarchy_parse('{"a": 1} // trailing')


class Pins(unittest.TestCase):
    def test_the_installers_pins_are_the_files(self):
        for name, (path, pin) in installer.FILES.items():
            self.assertEqual(ROOT / path, HERE / name)
            self.assertEqual(hashlib.sha256((HERE / name).read_bytes()).hexdigest(), pin, name)

    def test_the_install_line_pins_this_installer(self):
        path = HERE / "install-command.txt"
        if not path.exists():
            self.skipTest("install-command.txt is rendered after the installer's commit")
        line = path.read_text().strip()
        commit = re.search(r"/ilinux/([0-9a-f]{40})/", line).group(1)
        self.assertIn(hashlib.sha256((HERE / "install-desktop").read_bytes()).hexdigest(), line,
                      "install-command.txt pins an older install-desktop")
        self.assertEqual(line, make.command(commit))
        self.assertNotIn("sudo", line)


class MicGraph(unittest.TestCase):
    def test_the_graph_follows_j616_with_j714s_limiter(self):
        graph = json.loads((HERE / "mic-j716.json").read_text())
        nodes = {n["name"]: n for n in graph["filter.graph"]["nodes"]}
        self.assertEqual(nodes["mix"]["control"], {"Gain 1": 0.333333333, "Gain 2": 0.333333333, "Gain 3": 0.333333333})
        self.assertEqual(nodes["boostInter"]["control"], {"Gain 1": 8.0})
        self.assertEqual(nodes["boostFinal"]["control"], {"Gain 1": 8.0})
        self.assertEqual(nodes["hpf"]["control"]["Freq"], 120)
        self.assertEqual(nodes["lim"]["plugin"], "http://lsp-plug.in/plugins/lv2/limiter_mono")
        self.assertEqual(graph["filter.graph"]["inputs"], ["mix:In 1", "mix:In 2", "mix:In 3"])
        self.assertEqual(graph["filter.graph"]["outputs"], ["lim:out"])
        self.assertEqual(graph["capture.props"]["target.object"], "alsa_input.platform-sound.RawMics")
        self.assertEqual(graph["capture.props"]["node.name"], "audio_effect.j716-mic")
        self.assertEqual(graph["playback.props"]["node.name"], "effect_output.j716-mic")
        self.assertEqual(graph["playback.props"]["media.class"], "Audio/Source")

    def test_the_rule_matches_only_this_macs_card(self):
        rule = (HERE / "60-ilinux-j716-mic.conf").read_text()
        body = "\n".join(line for line in rule.splitlines() if not line.lstrip().startswith("#"))
        self.assertEqual(re.findall(r'api\.alsa\.path = "([^"]+)"', body), ["hw:AppleJ716HPAI,0"])
        self.assertIn('filter-path = "@FILTER@"', body)
        self.assertIn("hide-parent = true", body)


if __name__ == "__main__":
    unittest.main()
