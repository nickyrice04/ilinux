#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for readiness-names.patch: made-up trees and saved metadata, one process, no live reads.

  python3 -IB test_next.py

The patch is applied in memory. Both versions of readiness.py run on the same trees, so
each fixed case also shows what the current version gets wrong. The existing test_readiness.py
and test_drift.py cases run against the patched version.
"""
import ast
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
import tempfile
from types import ModuleType
import unittest

HERE = Path(__file__).resolve().parent
DEVICES = HERE.parent
SAVED = DEVICES.parent/"evidence/devices"


def versions():
    """readiness.py before and after the patch, whether or not it has landed."""
    before = after = (DEVICES/"readiness.py").read_text()
    for hunk in re.split(r"^@@.*\n", (HERE/"readiness-names.patch").read_text(), flags=re.M)[1:]:
        lines = hunk.splitlines(keepends=True)
        old, new = ("".join(x[1:] for x in lines if x[0] in " "+side) for side in "-+")
        if after.count(new) == 1:
            before = before.replace(new, old)
        else:
            assert after.count(old) == 1, "readiness.py differs from the reviewed source"
            after = after.replace(old, new)
    return before, after


def module(name, text):
    m = ModuleType(name)
    m.__file__ = str(DEVICES/"readiness.py")
    exec(compile(text, name, "exec"), m.__dict__)
    return m


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


BEFORE, AFTER = versions()
OLD, NEW = module("old", BEFORE), module("new", AFTER)
TR, TD = load(DEVICES/"test_readiness.py"), load(DEVICES/"test_drift.py")
RULE = ast.parse((DEVICES/"m2m-rule/m2m_rule.py").read_text())
RULE = {n.targets[0].id: ast.literal_eval(n.value) for n in RULE.body
        if isinstance(n, ast.Assign) and n.targets[0].id in ("NAMES", "ENGINE_DRIVERS")}

AVD = ("video17", 8, "avd", "apple,t8142-avd", ":", "avd", "2309080000.avd")
CODEC_LIKE = ("USB MJPEG Camera", "Codec Capture HD", "H.264 Encoder Webcam", "Apple ProRes Webcam", "Apple JPEG encoder", "avd")


def webcam(name, caps=":capture:", number=1, minor=20, driver="uvcvideo"):
    return (f"video{number}", minor, driver, "usb", caps, name, f"usbcam{number}")


def call(tool, *args):
    """Run a tool's main() here instead of in a subprocess."""
    with contextlib.redirect_stdout(io.StringIO()) as out:
        try:
            code = tool.main([str(a) for a in args])
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


class Trees(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=HERE, prefix=".test-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.count = 0

    def tree(self, nodes, **kw):
        self.count += 1
        return TR.build(self.tmp/f"t{self.count}", nodes=nodes, **kw)

    def both(self, root):
        for tool in (OLD, NEW):
            code, out = call(tool, "--root", root)
            r = json.loads(out)
            yield code, {x["node"]: x["kind"] for x in r["video_nodes"]}, r

    def test_avd_is_a_codec(self):
        (c1, old, r1), (c2, new, r2) = self.both(self.tree(TR.LIVE+[AVD]))
        self.assertEqual((old.pop("video17"), new.pop("video17")), ("other", "codec"))
        self.assertEqual((c1, old, r1["issues"]), (c2, new, r2["issues"]))
        self.assertEqual(r2["camera"]["codec_nodes"], r1["camera"]["codec_nodes"]+["video17"])

    def test_avd_marked_capture_is_reported_and_is_not_a_camera(self):
        (_, old, r1), (_, new, r2) = self.both(self.tree(TR.LIVE+[AVD[:4]+(":capture:",)+AVD[5:]]))
        self.assertEqual((old["video17"], r1["issues"]), ("camera", []))        # The current version offers it as a camera.
        self.assertEqual(new["video17"], "codec")
        self.assertEqual([(i["id"], i["node"]) for i in r2["issues"]], [("codec_marked_capture", "video17")])
        self.assertEqual([c["node"] for c in r2["camera"]["cameras"]], ["video0"])

    def test_avd_without_udev(self):
        (_, old, _), (_, new, _) = self.both(self.tree(TR.LIVE+[AVD], udev=False))
        self.assertEqual((old["video17"], new["video17"]), ("unknown", "codec"))
        self.assertEqual(new["video0"], "camera")

    def test_webcam_with_codec_like_name(self):
        for name in CODEC_LIKE:
            for udev in (True, False):
                with self.subTest(name, udev=udev):
                    (_, old, _), (_, new, r) = self.both(self.tree(TR.LIVE+[webcam(name)], udev=udev, uvc=True))
                    wrong = not udev and name != "avd"
                    self.assertEqual((old["video1"], new["video1"]), ("codec" if wrong else "camera", "camera"))
                    self.assertEqual([c["node"] for c in r["camera"]["cameras"]], ["video0", "video1"])
                    self.assertNotIn("video1", r["camera"]["codec_nodes"])

    def test_incomplete_udev_record(self):
        root = self.tree(TR.LIVE+[webcam("Codec Capture HD")])
        (root/"run/udev/data/c81:20").write_text("E:ID_V4L_PRODUCT=Codec Capture HD\nG:uaccess\nG:seat\n")
        (_, old, _), (_, new, r) = self.both(root)
        self.assertEqual((old["video1"], new["video1"]), ("codec", "camera"))
        self.assertEqual([i["id"] for i in r["issues"]], ["udev_data_missing"])

    def test_usb_metadata_node(self):
        nodes = [webcam("Codec Capture HD"), webcam("Codec Capture HD", ":", 2, 21)]
        for _, kinds, _ in self.both(self.tree(TR.LIVE+nodes)):
            self.assertEqual((kinds["video1"], kinds["video2"]), ("camera", "uvc-metadata"))
        # Known limit: without udev data nothing this tool reads tells the two nodes apart.
        _, (_, kinds, _) = self.both(self.tree(TR.LIVE+nodes, udev=False))
        self.assertEqual((kinds["video1"], kinds["video2"]), ("camera", "camera"))

    def test_other_driver_without_udev_is_unknown(self):
        root = self.tree(TR.LIVE+[webcam("GrabBeeX+ Video Encoder", driver="em28xx")], udev=False)
        (root/"sys/class/video4linux/video1/name").write_text("GrabBeeX+ Video Encoder")
        (_, old, _), (_, new, _) = self.both(root)
        self.assertEqual((old["video1"], new["video1"]), ("codec", "unknown"))

    def test_isp_nodes(self):
        desk = ("video1", 9, "apple-isp", "apple,t6050-isp", ":capture:", "Desk View Camera", "580000000.isp")
        for udev in (True, False):
            root = self.tree(TR.LIVE+[desk], udev=udev)
            (root/"sys/class/video4linux/video1/name").write_text("Desk View Camera")
            for _, kinds, r in self.both(root):
                self.assertEqual((kinds["video0"], kinds["video1"]), ("camera", "camera"))
                self.assertNotIn("builtin_camera_not_capture", [i["id"] for i in r["issues"]])
        for _, kinds, r in self.both(self.tree([TR.LIVE[0][:4]+(":",)+TR.LIVE[0][5:]]+TR.LIVE[1:])):
            self.assertEqual(kinds["video0"], "other")          # A camera that lost capture is still an error.
            self.assertIn("builtin_camera_not_capture", [i["id"] for i in r["issues"]])

    def test_drift_against_an_older_baseline(self):
        for nodes, keys in ((TR.LIVE, []), (TR.LIVE+[AVD], ["camera/nodes/video17/kind"])):
            root = self.tree(nodes)
            saved = self.tmp/f"base{len(nodes)}.json"
            self.assertEqual(call(OLD, "baseline", "--root", root, "--out", saved)[0], 0)
            code, out = call(NEW, "drift", "--root", root, "--baseline", saved)
            self.assertEqual((code, [c["key"] for c in json.loads(out)["changes"]]), (int(bool(keys)), keys))

    def test_existing_suites_on_the_patched_version(self):
        TR.rd = NEW
        TD.run = lambda *a: call(NEW, *a)
        for suite, name, total in ((TR, "readiness", "13/13 passed"), (TD, "drift", "12/12 pass")):
            code, out = call(type("Suite", (), {"main": lambda a, s=suite: s.main(a[0])}), self.tmp/name)
            self.assertEqual((code, out.splitlines()[-1]), (0, total), out)


class Names(unittest.TestCase):
    def test_drivers_and_names_match_the_exact_rule(self):
        self.assertEqual(NEW.M2M_DRIVERS, RULE["ENGINE_DRIVERS"])
        self.assertEqual(OLD.M2M_DRIVERS ^ RULE["ENGINE_DRIVERS"], {"avd", "apple-avd"})
        conf = (DEVICES/"m2m-rule/51-apple-m2m-exact.conf").read_text()
        self.assertEqual(tuple(re.findall(r'^ +\{ device\.product\.name = "(.*)" \}$', conf, re.M)), RULE["NAMES"])
        self.assertFalse(NEW.M2M_DRIVERS & set(NEW.CAMERA_DRIVERS))

    def test_saved_driver_names(self):
        text = (SAVED/"m2m-card-names.txt").read_text()
        registered = re.findall(r"^(\S+) +bound: \d+$", text, re.M)
        self.assertEqual(set(registered), NEW.M2M_DRIVERS)
        for driver, caps, name in re.findall(r'^video\d+ +(\S+) +caps=(\S+) +"(.*)"$', text, re.M):
            for c in (caps, None):
                kind = NEW.classify({"driver": driver, "udev_capabilities": c, "name": name})
                self.assertEqual(kind, "camera" if driver == "apple-isp" else "codec")

    def test_saved_reports_do_not_change(self):
        report, = SAVED.glob("readiness-live-*.json")
        base, = SAVED.glob("baseline-live-*.json")
        rows = [(x, x["kind"]) for x in json.loads(report.read_text())["video_nodes"]]
        rows += [({"driver": x["driver"], "udev_capabilities": x["caps"], "name": None}, x["kind"])
                 for x in json.loads(base.read_text())["camera"]["nodes"].values()]
        self.assertEqual(len(rows), 16)
        for node, kind in rows:
            self.assertEqual((OLD.classify(node), NEW.classify(node)), (kind, kind))


class Scope(unittest.TestCase):
    def test_nothing_else_changes(self):
        def parts(text):
            return {getattr(n, "name", None) or ast.unparse(getattr(n, "targets", [n])[0]): ast.dump(n) for n in ast.parse(text).body}
        a, b = parts(BEFORE), parts(AFTER)
        self.assertEqual({k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}, {"M2M_DRIVERS", "classify"})


if __name__ == "__main__":
    unittest.main()
