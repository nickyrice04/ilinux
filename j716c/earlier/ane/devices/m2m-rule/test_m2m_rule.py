#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for m2m_rule.py and 51-apple-m2m-exact.conf. Offline: every case uses a
throwaway HOME and a synthetic sysfs/udev root (devices/test_readiness.py's
builder), fake systemctl/wpctl/pkill that record any call, and runs the tool as
the desktop user would. Nothing outside the temporary directory is written.

  python3 -I -B test_m2m_rule.py [-v]
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE / "m2m_rule.py"
RULE = HERE / "51-apple-m2m-exact.conf"
OLD_RULE = HERE.parent / "fixes" / "51-apple-m2m-not-cameras.conf"
spec = importlib.util.spec_from_file_location("test_readiness", HERE.parent / "test_readiness.py")
tr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tr)
spec = importlib.util.spec_from_file_location("m2m_rule", TOOL)
m2m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m2m)

OLD_REGEX = re.compile(r"Apple (ProRes|JPEG|AVE|AVD|scaler).*")  # the prefix rule, unanchored search
FAKES = ("systemctl", "wpctl", "pkill", "killall", "wireplumber", "pipewire", "pw-cli", "busctl", "gdbus",
         "dbus-send", "loginctl")
AUDIO = {  # synthetic stand-ins for the user's audio drop-ins (same section kinds as the live ones)
    "59-lab-raw.conf": 'monitor.alsa.rules = [ { matches = [ { node.name = "~alsa_output.lab.*" } ]\n'
                       '  actions = { update-props = { session.suspend-timeout-seconds = 0 } } } ]\n',
    "bluetooth-lab.conf": 'monitor.bluez.rules = [ { matches = [ { device.name = "~bluez_card.*" } ]\n'
                          '  actions = { update-props = { bluez5.auto-connect = [ a2dp_sink ] } } } ]\n',
}
GRAPH = '# generated\nmonitor.alsa.rules = [ { matches = [ { node.name = "lab-speakers" } ]\n' \
        '  actions = { update-props = { node.software-dsp = true } } } ]\nnode.software-dsp.rules = []\n'


def usb_cam(name, node="video2", minor=8, caps=":capture:", drv="uvcvideo"):
    """An external USB capture device; PipeWire takes its name from ID_MODEL_ENC."""
    return (node, minor, drv, "usb", caps, name.split(":")[0], "2a2280000.usb/xhci-hcd.0.auto/usb1/1-1/1-1:1.0")


def tree_digest(top):
    h = hashlib.sha256()
    for dirpath, dirnames, filenames in sorted(os.walk(top)):
        dirnames.sort()
        for n in sorted(filenames + [d for d in dirnames if os.path.islink(os.path.join(dirpath, d))]):
            p = os.path.join(dirpath, n)
            h.update(p.encode())
            if os.path.islink(p):
                h.update(os.readlink(p).encode())
            else:
                with open(p, "rb") as f:
                    h.update(f.read())
    return h.hexdigest()


class Lab:
    def __init__(self, tmp, nodes=tr.LIVE, extra_udev=None):
        self.tmp = Path(tmp)
        self.root = tr.build(self.tmp / "root", nodes=nodes)
        for node, props in (extra_udev or {}).items():
            minor = [n[1] for n in nodes if n[0] == node][0]
            db = self.root / "run/udev/data" / f"c81:{minor}"
            db.write_text(db.read_text() + "".join(f"E:{k}={v}\n" for k, v in props.items()))
        self.home = self.tmp / "home"
        self.confd = self.home / ".config/wireplumber/wireplumber.conf.d"
        self.target = self.confd / m2m.RULE_NAME
        self.state = self.home / ".local/state/device-readiness/m2m-rule/state.json"
        self.fakebin = self.tmp / "fakebin"
        self.fakebin.mkdir()
        self.calls = self.tmp / "calls.log"
        for f in FAKES:
            p = self.fakebin / f
            p.write_text(f"#!/bin/sh\necho {f} \"$@\" >>'{self.calls}'\nexit 1\n")
            p.chmod(0o755)
        self.home.mkdir()

    def audio(self, graph_link=True):
        self.confd.mkdir(parents=True, exist_ok=True)
        for n, t in AUDIO.items():
            (self.confd / n).write_text(t)
        pw = self.home / ".config/pipewire/pipewire.conf.d"
        pw.mkdir(parents=True)
        (pw / "lab-audio.conf").write_text("context.properties = { default.clock.rate = 48000 }\n")
        if graph_link:
            g = self.tmp / "run-graph/wireplumber"
            g.mkdir(parents=True)
            (g / "60-lab-graph.conf").write_text(GRAPH)
            os.symlink(g / "60-lab-graph.conf", self.confd / "60-lab-graph.conf")

    def run(self, *args, env=None, tool=TOOL):
        e = {"HOME": str(self.home), "PATH": f"{self.fakebin}:/usr/bin:/bin", "LANG": "C.UTF-8",
             "XDG_CONFIG_DIRS": "/etc/xdg", "XDG_DATA_DIRS": "/usr/local/share:/usr/share"}
        e.update(env or {})
        r = subprocess.run([sys.executable, "-I", "-B", str(tool), "--root", str(self.root), *args],
                           capture_output=True, text=True, env=e, timeout=60)
        self.last = r
        return r.returncode, r.stdout + r.stderr

    def preflight(self):
        out = self.tmp / "pre.json"
        code, text = self.run("preflight", "--json", str(out))
        return code, json.loads(out.read_text()), text

    def no_restarts(self):
        return not self.calls.exists()


class RuleFile(unittest.TestCase):
    def test_rule_is_exact_names_only(self):
        self.assertEqual(hashlib.sha256(RULE.read_bytes()).hexdigest(), m2m.RULE_SHA256)
        r = subprocess.run(["spa-json-dump", str(RULE)], capture_output=True, text=True, check=True)
        doc = json.loads(r.stdout)
        self.assertEqual(list(doc), ["monitor.v4l2.rules"])  # nothing else: audio sections untouched
        rules = doc["monitor.v4l2.rules"]
        self.assertEqual(len(rules), 1)
        names = [m["device.product.name"] for m in rules[0]["matches"]]
        self.assertTrue(all(list(m) == ["device.product.name"] for m in rules[0]["matches"]))
        self.assertEqual(tuple(names), m2m.NAMES)
        self.assertFalse(any(n.startswith(("~", "!")) for n in names), "plain strings = exact match")
        self.assertEqual(rules[0]["actions"], {"update-props": {"device.disabled": True}})
        self.assertEqual(m2m.top_keys(RULE.read_text()), ["monitor.v4l2.rules"])

    def test_live_names_and_driver_names_covered(self):
        live = {n[5] for n in tr.LIVE if n[2] != "apple-isp"}
        self.assertEqual(live, {"Apple ProRes encoder", "Apple ProRes decoder", "Apple JPEG encoder",
                                "Apple AVE video encoder", "Apple scaler/CSC"})
        self.assertTrue(live <= set(m2m.NAMES))
        self.assertNotIn("MacBook Pro Camera", m2m.NAMES)

    def test_similar_names_not_matched_but_prefix_rule_hid_them(self):
        similar = ["Apple ProRes Webcam", "Apple ProRes encoder ", "apple prores encoder", "Apple ProRes encoder 2",
                   "USB Apple JPEG encoder", "Apple AVD", "AVD", "avd2", "Apple scaler/CSC capture",
                   "Apple AVE video encoder (USB)", "MacBook Pro Camera", "FaceTime HD Camera"]
        for s in similar:
            self.assertNotIn(s, m2m.NAMES, s)
        self.assertTrue(OLD_REGEX.search("Apple ProRes Webcam"))  # the reason for this rule
        self.assertFalse(OLD_REGEX.search("avd"))  # the prefix rule's AVD branch never matched the driver


class Tool(unittest.TestCase):
    def setUp(self):
        self.tmpd = tempfile.TemporaryDirectory(prefix="m2m-rule-test-")
        self.addCleanup(self.tmpd.cleanup)

    def lab(self, **kw):
        return Lab(self.tmpd.name, **kw)

    def test_version(self):
        lab = self.lab()
        code, out = lab.run("--version")
        self.assertEqual((code, out.strip()), (0, f"m2m_rule.py {m2m.VERSION}"))

    def test_preflight_live_layout(self):
        lab = self.lab()
        lab.audio()
        before = tree_digest(lab.tmp)
        code, rep, text = lab.preflight()
        self.assertEqual(code, 0, text)
        s = rep["summary"]
        self.assertEqual(s["matched_nodes"], ["video10", "video11", "video12", "video13", "video14", "video15", "video16"])
        self.assertEqual(s["unmatched_nodes"], ["video0"])
        self.assertEqual(s["rule_names_not_live"], ["Apple JPEG decoder", "Apple AVE MCTF", "avd"])
        self.assertEqual(rep["problems"], [])
        secs = {os.path.basename(f["path"]): f["sections"] for f in rep["dropins"]}
        self.assertEqual(secs["60-lab-graph.conf"], ["monitor.alsa.rules", "node.software-dsp.rules"])
        for p in tr.PLANTED:  # serials and IDs in the udev records never reach the output
            self.assertNotIn(p, text + json.dumps(rep))
        (lab.tmp / "pre.json").unlink()
        self.assertEqual(tree_digest(lab.tmp), before, "preflight wrote nothing")
        self.assertTrue(lab.no_restarts())

    def test_external_apple_prores_webcam_stays_visible(self):
        nodes = tr.LIVE + [usb_cam("Apple ProRes Webcam")]
        lab = self.lab(nodes=nodes, extra_udev={"video2": {
            "ID_BUS": "usb", "ID_MODEL_ENC": r"Apple\x20ProRes\x20Webcam", "ID_MODEL": "Apple_ProRes_Webcam",
            "ID_PATH": "platform-xhci-hcd.0.auto-usb-0:1:1.0"}})
        code, rep, text = lab.preflight()
        self.assertEqual(code, 0, text)
        cam = [n for n in rep["nodes"] if n["node"] == "video2"][0]
        self.assertEqual((cam["product_name"], cam["matched"], cam["role"]), ("Apple ProRes Webcam", False, "camera"))
        self.assertEqual(rep["summary"]["unmatched_nodes"], ["video0", "video2"])
        self.assertTrue(OLD_REGEX.search(cam["product_name"]), "the prefix rule would have hidden it")

    def test_exact_name_capture_collision_refused(self):
        nodes = tr.LIVE + [usb_cam("Apple JPEG encoder")]
        lab = self.lab(nodes=nodes, extra_udev={"video2": {"ID_BUS": "usb", "ID_MODEL_ENC": r"Apple\x20JPEG\x20encoder"}})
        code, rep, _ = lab.preflight()
        self.assertEqual(code, 1)
        self.assertIn("capture_node_matched", [p["id"] for p in rep["problems"]])
        code, out = lab.run("install", "--apply")
        self.assertEqual(code, 3, out)
        self.assertFalse(lab.target.exists() or lab.state.exists())

    def test_foreign_driver_same_name_refused(self):
        nodes = tr.LIVE + [("video3", 9, "vivid", "virtual", ":", "Apple scaler/CSC", "vivid.0")]
        lab = self.lab(nodes=nodes)
        code, rep, _ = lab.preflight()
        self.assertIn("foreign_driver_matched", [p["id"] for p in rep["problems"]])
        self.assertEqual(lab.run("install")[0], 3)

    def test_uncovered_engine_warns_but_installs(self):
        nodes = [n if n[0] != "video13" else n[:5] + ("Apple JPEG encoder v2",) + n[6:] for n in tr.LIVE]
        lab = self.lab(nodes=nodes)
        code, rep, _ = lab.preflight()
        self.assertEqual(code, 1)
        self.assertEqual([(p["severity"], p["id"]) for p in rep["problems"]], [("warn", "engine_not_covered")])
        self.assertEqual(lab.run("install", "--apply")[0], 0)

    def test_dry_run_writes_nothing(self):
        lab = self.lab()
        lab.audio()
        before = tree_digest(lab.tmp)
        code, out = lab.run("install")
        self.assertEqual(code, 0, out)
        self.assertIn("nothing written", out)
        self.assertEqual(tree_digest(lab.tmp), before)

    def test_install_verify_undo_cycle(self):
        lab = self.lab()
        lab.audio()
        audio_before = {p: p.read_bytes() for p in lab.confd.iterdir()}
        pw_before = tree_digest(lab.home / ".config/pipewire")
        code, out = lab.run("install", "--apply")
        self.assertEqual(code, 0, out)
        self.assertIn("next login", out)
        self.assertEqual(lab.target.read_bytes(), RULE.read_bytes())
        self.assertEqual(stat.S_IMODE(lab.target.stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE(lab.state.stat().st_mode), 0o600)
        st = json.loads(lab.state.read_text())
        self.assertEqual(st["rule_sha256"], m2m.RULE_SHA256)
        self.assertEqual(st["created_dirs"], [])
        guarded = st["guarded"]
        self.assertEqual(guarded[str(lab.confd / "60-lab-graph.conf")]["kind"], "link")
        self.assertEqual(len(guarded), 4)
        for p, b in audio_before.items():
            self.assertEqual(p.read_bytes(), b)
        self.assertEqual(tree_digest(lab.home / ".config/pipewire"), pw_before)
        self.assertEqual(lab.run("install", "--apply")[0], 0)  # idempotent
        self.assertIn("already installed", lab.last.stdout)
        code, out = lab.run("verify")
        self.assertEqual(code, 0, out)
        # generated graph content changes (speakerguardd regenerates it): a note, not a failure
        (lab.tmp / "run-graph/wireplumber/60-lab-graph.conf").write_text(GRAPH + "# regenerated\n")
        code, out = lab.run("verify")
        self.assertEqual(code, 0, out)
        self.assertIn("generated content changed", out)
        # a user edit to an audio file is reported, never reverted
        edited = AUDIO["59-lab-raw.conf"] + "# user edit\n"
        (lab.confd / "59-lab-raw.conf").write_text(edited)
        code, out = lab.run("verify")
        self.assertEqual(code, 1)
        self.assertIn("guarded_file_changed", out)
        self.assertEqual((lab.confd / "59-lab-raw.conf").read_text(), edited)
        code, out = lab.run("undo")
        self.assertEqual(code, 0)
        self.assertTrue(lab.target.exists(), "undo without --apply is a dry run")
        code, out = lab.run("undo", "--apply")
        self.assertEqual(code, 0, out)
        self.assertFalse(lab.target.exists() or lab.state.exists())
        self.assertFalse(lab.state.parent.exists())
        self.assertEqual((lab.confd / "59-lab-raw.conf").read_text(), edited)
        self.assertEqual((lab.confd / "bluetooth-lab.conf").read_text(), AUDIO["bluetooth-lab.conf"])
        self.assertTrue((lab.confd / "60-lab-graph.conf").is_symlink())
        self.assertEqual(lab.run("undo", "--apply")[1].strip(), "nothing installed")
        self.assertTrue(lab.no_restarts(), lab.calls.read_text() if lab.calls.exists() else "")

    def test_creates_and_removes_only_its_own_dirs(self):
        lab = self.lab()
        code, out = lab.run("install", "--apply")
        self.assertEqual(code, 0, out)
        st = json.loads(lab.state.read_text())
        self.assertEqual(st["created_dirs"], [str(lab.home / ".config"), str(lab.home / ".config/wireplumber"),
                                              str(lab.confd)])
        self.assertEqual(lab.run("undo", "--apply")[0], 0)
        self.assertEqual(os.listdir(lab.home), [], "every directory it created is gone again")

    def test_changed_rule_is_not_removed(self):
        lab = self.lab()
        lab.run("install", "--apply")
        changed = RULE.read_text().replace('"avd"', '"avd" }\n      { device.product.name = "Apple ProRes Webcam"')
        os.chmod(lab.target, 0o644)
        lab.target.write_text(changed)
        code, out = lab.run("verify")
        self.assertEqual(code, 1)
        self.assertIn("rule_changed", out)
        code, out = lab.run("undo", "--apply")
        self.assertEqual(code, 3, out)
        self.assertEqual(lab.target.read_text(), changed)
        self.assertTrue(lab.state.exists())

    def test_no_overwrite_of_existing_file(self):
        lab = self.lab()
        lab.confd.mkdir(parents=True)
        lab.target.write_text("# the user's own file\n")
        code, out = lab.run("install", "--apply")
        self.assertEqual(code, 3, out)
        self.assertIn("not overwriting", out)
        self.assertEqual(lab.target.read_text(), "# the user's own file\n")
        code, out = lab.run("undo", "--apply")
        self.assertEqual(code, 3)
        self.assertTrue(lab.target.exists())

    def test_identical_file_not_ours_is_left(self):
        lab = self.lab()
        lab.confd.mkdir(parents=True)
        shutil.copy(RULE, lab.target)
        self.assertEqual(lab.run("install", "--apply")[0], 3)
        self.assertEqual(lab.run("undo", "--apply")[0], 3)
        self.assertTrue(lab.target.exists())

    def test_symlink_target_refused(self):
        lab = self.lab()
        lab.confd.mkdir(parents=True)
        victim = lab.tmp / "victim.conf"
        victim.write_text("keep\n")
        os.symlink(victim, lab.target)
        self.assertEqual(lab.run("install", "--apply")[0], 3)
        self.assertEqual(victim.read_text(), "keep\n")
        self.assertTrue(lab.target.is_symlink())

    def test_old_prefix_rule_installed_refused(self):
        lab = self.lab()
        lab.confd.mkdir(parents=True)
        shutil.copy(OLD_RULE, lab.confd / OLD_RULE.name)
        code, rep, _ = lab.preflight()
        self.assertIn("old_prefix_rule_present", [p["id"] for p in rep["problems"]])
        self.assertEqual(lab.run("install", "--apply")[0], 3)
        self.assertFalse(lab.target.exists())
        old_renamed = lab.confd / "52-mine.conf"
        (lab.confd / OLD_RULE.name).rename(old_renamed)  # same content under another name
        code, rep, _ = lab.preflight()
        self.assertIn("old_prefix_rule_present", [p["id"] for p in rep["problems"]])

    def test_system_v4l2_rules_conflict(self):
        lab = self.lab()
        d = lab.root / "etc/wireplumber/wireplumber.conf.d"
        d.mkdir(parents=True)
        (d / "50-site.conf").write_text('monitor.v4l2.rules = [ { matches = [ { device.product.name = "x" } ]\n'
                                        '  actions = { update-props = { node.description = "y" } } } ]\n')
        code, rep, _ = lab.preflight()
        self.assertIn("other_v4l2_rules", [p["id"] for p in rep["problems"]])
        self.assertEqual(lab.run("install", "--apply")[0], 3)

    def test_v4l2_monitor_disabled_warns(self):
        lab = self.lab()
        d = lab.root / "usr/share/wireplumber/wireplumber.conf.d"
        d.mkdir(parents=True)
        (d / "90-off.conf").write_text("wireplumber.profiles = { main = { monitor.v4l2 = disabled } }\n")
        code, rep, _ = lab.preflight()
        self.assertEqual([(p["severity"], p["id"]) for p in rep["problems"]], [("warn", "v4l2_monitor_disabled")])

    def test_changed_rule_source_refused(self):
        lab = self.lab()
        alt = lab.tmp / "alt"
        alt.mkdir()
        shutil.copy(TOOL, alt / TOOL.name)
        (alt / RULE.name).write_text(RULE.read_text().replace('"avd"', '"~.*"'))
        code, out = lab.run("install", "--apply", tool=alt / TOOL.name)
        self.assertEqual(code, 3)
        self.assertIn("rule_source_changed", out)
        self.assertFalse(lab.target.exists())

    def test_undo_follows_state_when_config_home_moves(self):
        lab = self.lab()
        cfg = lab.tmp / "cfg"
        self.assertEqual(lab.run("install", "--apply", env={"XDG_CONFIG_HOME": str(cfg)})[0], 0)
        installed = cfg / "wireplumber/wireplumber.conf.d" / m2m.RULE_NAME
        self.assertTrue(installed.exists())
        self.assertEqual(lab.run("verify")[0], 0)
        self.assertEqual(lab.run("undo", "--apply")[0], 0)
        self.assertFalse(installed.exists())

    def test_fallback_parser_agrees_with_spa_json_dump(self):
        texts = list(AUDIO.values()) + [GRAPH, RULE.read_text(), OLD_RULE.read_text(),
                                        "wireplumber.profiles = { main = { monitor.v4l2 = disabled } }\n",
                                        '{ "a.b": 1, c = [ 1 2 ] d: { e = "}" } }\n']
        for i, t in enumerate(texts):
            p = Path(self.tmpd.name) / f"f{i}.conf"
            p.write_text(t)
            doc = json.loads(subprocess.run(["spa-json-dump", str(p)], capture_output=True, text=True, check=True).stdout)
            self.assertEqual(sorted(m2m.top_keys(t)), sorted(doc), t)


if __name__ == "__main__":
    unittest.main(verbosity=2 if "-v" in sys.argv else 1, argv=[sys.argv[0]])
