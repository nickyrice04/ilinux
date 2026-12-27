#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for portcheck.py and readiness-ports.patch. Made-up trees, one process, no live reads.

  python3 -IB test_portcheck.py
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compare  # noqa: E402
import fixture as fx  # noqa: E402
import portcheck as pc  # noqa: E402

SUMMIT = HERE.parents[1]
DEVICES = SUMMIT / "ane/devices"
WATCH = {"root": None, "bad": []}


def audit(event, args):
    """While a tool runs: only reads, only inside its tree, no programs and no sockets."""
    if not WATCH["root"]:
        return
    if event == "open":
        path, mode = args[0], args[1]
        if isinstance(path, (str, bytes)) and (any(c in (mode or "r") for c in "wax+")
                                               or not os.path.realpath(os.fsdecode(path)).startswith(WATCH["root"])):
            WATCH["bad"].append((event, path, mode))
    elif event.startswith(("subprocess", "socket", "os.system", "os.exec", "os.posix_spawn", "os.remove", "os.rename", "os.mkdir")):
        WATCH["bad"].append((event, args))


sys.addaudithook(audit)


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=HERE, prefix=".test-")
        self.addCleanup(tmp.cleanup)
        self.tmp, self.count = Path(tmp.name), 0

    def tree(self, **kw):
        self.count += 1
        return fx.build(self.tmp / str(self.count), **kw)

    def run_tool(self, root, *args):
        out = io.StringIO()
        WATCH.update(root=os.path.realpath(root), bad=[])
        try:
            with contextlib.redirect_stdout(out):
                code = pc.main(["--root", str(root), *args])
        finally:
            WATCH["root"] = None
        self.assertEqual(WATCH["bad"], [])
        return code, out.getvalue()

    def expect(self, root, *wanted):
        code, out = self.run_tool(root, "--json", *(x for w in wanted for x in ("--expect", w)))
        return code, {(a["where"], a["use"]): a["answer"] for a in json.loads(out)["verdict"]["answers"]}


class Cases(Base):
    def test_every_case(self):
        want = {"dock in a port still being checked": 3}
        for name, tree, expect, works in fx.CASES:
            with self.subTest(name):
                code, _ = self.expect(self.tree(**tree), *expect)
                self.assertEqual(code, 0 if works else want.get(name, 1))

    def test_an_undetected_dock_is_the_same_tree_as_an_empty_port(self):
        def digest(root):
            h = hashlib.sha256()
            for d, dirs, files in os.walk(root):
                dirs.sort()
                for f in sorted(files) + [x for x in dirs if os.path.islink(os.path.join(d, x))]:
                    p = os.path.join(d, f)
                    h.update(os.path.relpath(p, root).encode())
                    h.update(os.readlink(p).encode() if os.path.islink(p) else Path(p).read_bytes())
            return h.hexdigest()
        cases = {c[0]: c for c in fx.CASES}
        empty, dock = (self.tree(**cases[n][1]) for n in ("empty, on MagSafe (as archived)", "dock never detected"))
        self.assertEqual(digest(empty), digest(dock))
        self.assertEqual((self.run_tool(empty)[0], self.expect(dock, "right=data")[0]), (0, 1))

    def test_wet_and_unchecked_ports_look_empty_to_the_current_check(self):
        idle = compare.usb_issues(compare.CONTROL, self.tree(plugs=fx.MAG))
        for state in ("liquid", "unknown"):
            root = self.tree(plugs={**fx.MAG, "right": {"liquid": state, "partner": False}})
            self.assertEqual(compare.usb_issues(compare.CONTROL, root), idle)
            self.assertEqual(self.run_tool(root)[0], {"liquid": 1, "unknown": 3}[state])

    def test_saved_comparison_is_current(self):
        self.assertEqual(json.loads((HERE / "results.json").read_text()), json.loads(json.dumps(compare.compare())))


class Boundaries(Base):
    def test_labels_follow_the_wiring_not_the_port_number(self):
        for order in (("right", "magsafe", "left-rear", "left-front"), ("left-rear", "left-front", "right", "magsafe")):
            root = self.tree(plugs={"right": fx.DOCK}, order=order)
            self.assertEqual(self.expect(root, "right=data", "left-rear=data", f"port{order.index('right')}=data"),
                             (1, {("right", "data"): "yes", ("left-rear", "data"): "no"}))

    def test_usb_3_limit(self):
        for speed, answer in (("480", "no"), ("4999", "no"), ("5000", "yes"), ("20000", "yes"), ("1.5", "no"), ("fast", "unclear"), ("", "unclear")):
            root = self.tree(plugs={"right": {**fx.DOCK, "usb": [fx.HUB2]}})
            next(root.glob("sys/devices/**/usb1/1-1/speed")).write_text(speed)
            self.assertEqual(self.expect(root, "right=usb3")[1][("right", "usb3")], answer, speed)

    def test_other_usb_controllers_do_not_count(self):
        root = self.tree(plugs={"right": fx.DEAD}, extra_bus=True)
        self.assertEqual(self.expect(root, "right=data")[1], {("right", "data"): "no"})

    def test_hdmi_and_the_built_in_screen_do_not_count_as_usb_c(self):
        root = self.tree(plugs={"right": {**fx.DOCK, "display": True}}, hdmi=1)
        self.assertEqual(self.expect(root, "right=display")[1], {("right", "display"): "no"})

    def test_two_video_links_one_screen(self):
        plugs = {p: {**fx.DOCK, "display": True} for p in ("right", "left-rear")}
        for screens, answer, code in ((0, "no", 1), (1, "unclear", 3), (2, "yes", 0)):
            got = self.expect(self.tree(plugs=plugs, screens=screens), "right=display")
            self.assertEqual(got, (code, {("right", "display"): answer}))

    def test_thunderbolt_dock_without_usb_devices(self):
        root = self.tree(plugs={"right": {**fx.DEAD, "tb": True}})
        self.assertEqual(self.run_tool(root)[0], 0)
        self.assertEqual(self.expect(root, "right=data"), (3, {("right", "data"): "unclear"}))

    def test_magsafe_is_power_only(self):
        root = self.tree(plugs=fx.MAG)
        self.assertEqual(self.expect(root, "magsafe=charge")[0], 0)
        self.assertEqual(self.expect(root, "magsafe=data,display"), (1, {("magsafe", "data"): "no", ("magsafe", "display"): "no"}))

    def test_wet_port_that_charges_is_still_a_problem(self):
        root = self.tree(plugs={"right": {"liquid": "liquid", "partner": False, "supply": 1}})
        self.assertEqual(self.expect(root, "right=charge"), (1, {("right", "charge"): "yes"}))

    def test_any_port(self):
        root = self.tree(plugs={**fx.MAG, "left-rear": fx.CHARGED, "right": fx.DEAD})
        self.assertEqual(self.expect(root, "any=data,charge"), (0, {("left-rear", "data"): "yes", ("left-rear", "charge"): "yes"}))
        self.assertEqual(self.expect(self.tree(plugs={**fx.MAG, "right": fx.DEAD}), "any=data"), (1, {("right", "data"): "no"}))
        self.assertEqual(self.expect(self.tree(plugs=fx.MAG), "any=charge")[0], 1)        # MagSafe doesn't answer for USB-C

    def test_a_wrong_wish_is_refused(self):
        root = self.tree(plugs=fx.MAG)
        for bad in ("right", "right=", "right=video", "front=data", "=data", "right=data,", "port9=data"):
            self.assertEqual(self.run_tool(root, "--expect", bad)[0], 2, bad)

    def test_damaged_or_missing_values(self):
        def broken(rel, data, plug=fx.DOCK):
            root = self.tree(plugs={"right": plug})
            for p in root.glob(rel):
                p.unlink() if data is None else p.write_bytes(data)
            return root
        wire = "sys/firmware/devicetree/base/soc@*/spmi@28a1a8000/usb-pd@c/connector/ports/port@0/endpoint/remote-endpoint"
        for data in (None, b"", b"\0\0", b"\xff\xff\xff\xff"):
            self.assertEqual(self.expect(broken(wire, data), "right=data"), (3, {("right", "data"): "unclear"}))
        role = "sys/devices/**/typec/port3/data_role"
        self.assertEqual(self.run_tool(broken(role, b"\xff\0odd", fx.DEAD))[0], 3)
        for data in (b"zz", b"", b"0x"):
            self.assertEqual(self.run_tool(broken("sys/devices/**/identity/id_header", data, {"id": fx.HUB, "supply": 1}))[0], 3)
        power = "sys/devices/**/power_supply/*/online"
        self.assertEqual(self.expect(broken(power, None), "right=charge"), (3, {("right", "charge"): "unclear"}))

    def test_missing_controllers_and_machines(self):
        root = self.tree(plugs=fx.MAG, gone=("right", "magsafe"))
        code, out = self.run_tool(root)
        self.assertEqual((code, "USB-C Right: the port's controller" in out, "MagSafe: the port's controller" in out), (1, True, True))
        self.assertEqual(self.run_tool(self.tree(gone=tuple(fx.PORTS)))[0], 1)
        bare = self.tmp / "bare"
        fx.put(bare, "sys/firmware/devicetree/base/compatible", b"apple,j716c\0")
        self.assertEqual((self.run_tool(bare)[0], self.expect(bare, "any=data")[0]), (1, 1))
        other = self.tmp / "other"
        fx.put(other, "sys/firmware/devicetree/base/compatible", b"acme,board\0")
        self.assertEqual((self.run_tool(other)[0], self.run_tool(self.tmp / "absent")[0]), (2, 2))

    def test_type_text_is_used_when_there_is_no_id(self):
        for text, code in (("hub", 1), ("power_brick", 0), ("not_dfp", 3)):
            root = self.tree(plugs={"right": {"supply": 1}})
            fx.put(root, "sys/class/typec/port3-partner/type", text + "\n")
            self.assertEqual(self.run_tool(root)[0], code, text)


class Safety(Base):
    def test_nothing_about_the_plugged_in_device_is_printed(self):
        for name, tree, expect, _ in fx.CASES:
            root = self.tree(**tree)
            for args in ([], ["--json"], [x for e in expect for x in ("--expect", e)]):
                out = self.run_tool(root, *args)[1]
                for secret in fx.PLANTED + ("Acme", "SERIAL"):
                    self.assertNotIn(secret.lower(), out.lower(), name)

    def test_reads_stay_under_sys(self):
        t = pc.Tree(self.tmp)
        for rel in ("dev/null", "/sys/x", "sys/../etc/passwd", "proc/cmdline"):
            with self.assertRaises(ValueError):
                t.read(rel)

    def test_wiring_matches_the_board_file(self):
        saved = json.loads((HERE / "board-58.json").read_text())
        dtb = SUMMIT / "sleep/external/build/dtb/base.dtb"
        if not dtb.exists():
            self.skipTest("board file not present")
        blob = dtb.read_bytes()
        self.assertEqual(hashlib.sha256(blob).hexdigest(), saved["sha256"])
        tree = load(SUMMIT / "sleep/external/tools/fdt.py").parse(blob)
        for node, props in saved["nodes"].items():
            for k, v in props.items():
                self.assertEqual(tree[node][k].hex(), v, node)


class Patch(Base):
    def issues(self, mod, **tree):
        return [i for i, _ in compare.usb_issues(mod, self.tree(**tree))]

    def test_what_changes(self):
        masked = {"plugs": {"right": fx.DEAD, "left-front": {"role": "host", "usb": [fx.MOUSE]}}}
        adapter = {"plugs": {"right": {"role": "host", "display": True}}}
        wet = {"plugs": {"right": {"liquid": "liquid", "partner": False}}}
        got = [[self.issues(m, **t) for m in (compare.CONTROL, compare.NARROW)] for t in (masked, adapter, wet)]
        self.assertEqual(got, [[[], ["usb_host_without_bus"]], [["usb_host_without_bus"], []], [[], ["usb_port_off"]]])

    def test_a_wet_port_does_not_become_a_reason_to_leave_79(self):
        root = self.tree(plugs={"right": {"liquid": "liquid", "partner": False}})
        self.assertFalse(compare.alarm(compare.usb_issues(compare.NARROW, root)))

    def test_existing_suites_on_the_patched_version(self):
        def call(tool, *args):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                try:
                    code = tool.main([str(a) for a in args])
                except SystemExit as e:
                    code = e.code
            return code, out.getvalue()
        ready, drift = load(DEVICES / "test_readiness.py"), load(DEVICES / "test_drift.py")
        ready.rd = compare.NARROW
        drift.run = lambda *a: call(compare.NARROW, *a)
        for suite, name, total in ((ready, "readiness", "13/13 passed"), (drift, "drift", "12/12 pass")):
            code, out = call(type("Suite", (), {"main": lambda a, s=suite: s.main(a[0])}), self.tmp / name)
            self.assertEqual((code, out.splitlines()[-1]), (0, total), out)


if __name__ == "__main__":
    unittest.main()
