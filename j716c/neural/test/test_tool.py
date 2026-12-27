# SPDX-License-Identifier: MIT
"""The general tool on a made-up engine, with the real compiler and simulator on tiny models. Never opens the real device."""
import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tool"), str(ROOT / "test"), str(ROOT / "live")]
WORK = Path(tempfile.mkdtemp(dir=ROOT / "work", prefix="tool-test-"))
os.environ |= {"NEURAL_ENGINE_CACHE": str(WORK / "cache"), "XDG_RUNTIME_DIR": str(WORK), "NEURAL_ENGINE_OFF": "0"}
os.environ.pop("NEURAL_ENGINE_STRICT", None)
BUS = os.environ.get("DBUS_SESSION_BUS_ADDRESS")

import numpy as np
import onnx
from onnx import TensorProto as T, helper as h, numpy_helper as nh

import engine as live_engine
import fake
import neural_engine
from neural_engine import compiler, device, guard, model

threading.excepthook = lambda _: None       # made-up engines of finished tests lose their folder
RUNTIME = f"/run/user/{os.getuid()}"
real_run = subprocess.run


def run_with_bus(cmd, **kw):            # systemd-run needs the real runtime folder, the lock file must stay in the test's
    return real_run(cmd, **kw, env=os.environ | {"XDG_RUNTIME_DIR": RUNTIME})


compiler.subprocess = type("S", (), {"run": staticmethod(run_with_bus), "DEVNULL": subprocess.DEVNULL})


def small(path, ops=(), whole=False, dynamic=False):
    """1x4x16x20 in, one convolution and a cut at zero, and whatever else is asked for."""
    rng = np.random.default_rng(3)
    w = nh.from_array(rng.normal(size=(8, 4, 3, 3)).astype(np.float32) / 4, "w")
    nodes = [h.make_node("Conv", ["x", "w"], ["a"], pads=[1] * 4), h.make_node("Relu", ["a"], ["y" if not ops else "b"])]
    nodes += [h.make_node(op, ["b"], ["y"], **kw) for op, kw in ops]
    size = [None if dynamic else 1, 4, 16, 20]
    g = h.make_graph(nodes, "g", [h.make_tensor_value_info("x", T.INT64 if whole else T.FLOAT, size)],
                     [h.make_tensor_value_info("y", T.FLOAT, None)], [w])
    onnx.save(h.make_model(g, opset_imports=[h.make_opsetid("", 18)], ir_version=9), path)
    return str(path)


def machine(scenario):
    """A made-up /sys, /dev/kmsg and engine that knows every program in the store and its simulated answer."""
    if machine.last:
        machine.last.s = "awake"        # its thread still runs; it must not power off the next one
    fake.build("first" if scenario == "bringup" else "repeat", scenario)
    guard.ROOT = fake.BASE
    e = machine.last = fake.Engine(scenario)
    for r in neural_engine.records():
        if not (r.folder / "sample.npz").exists():
            continue
        folder = r.folder / "chain"
        info = json.loads((folder / "manifest.json").read_text())
        files = {n: hashlib.sha256((folder / n).read_bytes()).hexdigest() for n in ("program.hwx", *device.SECTIONS)}
        c = neural_engine.model.Chain(folder)
        c.bind([([np.zeros(s["span"], np.uint8) for s in info["surfaces"] if s["direction"] == "input"],
                 np.zeros(info["surfaces"][-1]["span"], np.uint8))])
        z = np.load(r.folder / "sample.npz")
        c.put([z["arr_0"]])
        key = tuple(hashlib.sha256(b).hexdigest() for b in c.buffers[0][0])
        surfaces = [[s["span"], 1 if s["direction"] == "input" else 2] for s in info["surfaces"]]
        e.known[files["program.hwx"]] = ({"surfaces": surfaces, "sha256": files}, {key: z["out0"].tobytes()})
    device.sys_open, device.sys_close, device.ioctl = e.open, e.close, e.ioctl
    return e


machine.last = None


def jobs(e):
    return int(e.get("ane_stats").split()[3])


class Tool(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["NEURAL_ENGINE_OFF"] = "1"
        cls.path = small(WORK / "small.onnx")
        cls.x = {"x": np.random.default_rng(5).normal(size=(1, 4, 16, 20)).astype(np.float32)}
        with neural_engine.open(cls.path, sample=cls.x) as m:
            assert m.why == "NEURAL_ENGINE_OFF is set", m.why
            cls.check, cls.want = m.record.data["check"], m.processor().run(cls.x)["y"]
        os.environ["NEURAL_ENGINE_OFF"] = "0"
        cls.kept = WORK / "kept"
        shutil.copytree(WORK / "cache", cls.kept)

    def setUp(self):
        shutil.rmtree(WORK / "cache")
        shutil.copytree(self.kept, WORK / "cache")

    def close_to_right(self, out):
        self.assertEqual(out["y"].shape, (1, 8, 16, 20))
        self.assertLess(np.abs(out["y"] - self.want).max(), 0.01)

    def test_first_use_compares_the_simulation_with_the_processor(self):
        self.assertLess(self.check["y"]["relative"], 0.002)

    def test_runs_on_the_engine_and_lets_it_power_off(self):
        e = machine("clean")
        before = jobs(e)
        with neural_engine.open(self.path) as m:
            self.assertEqual(m.where, "engine", m.why)
            self.close_to_right(m.run(self.x))
            self.assertEqual(m.last, "engine")
            time.sleep(0.5)
            self.assertEqual(e.get("power/runtime_status"), "suspended")   # with the program still loaded
            self.close_to_right(m.run(self.x))
            self.assertTrue(m.check())
        self.assertEqual(e.fds, {})
        self.assertEqual(jobs(e) - before, 3)

    def test_trouble_moves_it_to_the_processor_for_good(self):
        for scenario, word in (("wrong", "not the simulated one"), ("stale", "not the simulated one"), ("load", "firmware"),
                               ("bringup", "bring-up")):
            with self.subTest(scenario):
                self.setUp()
                e = machine(scenario)
                with neural_engine.open(self.path) as m:
                    self.assertEqual(m.where, "processor")
                    self.assertIn(word, m.why)
                    self.close_to_right(m.run(self.x))
                    self.assertEqual((m.last, e.fds), ("processor", {}))
                e = machine("clean")
                before = jobs(e)
                with neural_engine.open(self.path) as m:
                    self.assertEqual(m.where, "processor")
                    self.assertIn("earlier", m.why)
                self.assertEqual(jobs(e), before)

    def test_a_failure_during_use_still_gives_the_answer(self):
        e = machine("run")              # the ninth request times out
        with neural_engine.open(self.path) as m:
            where = []
            for _ in range(10):
                self.close_to_right(m.run(self.x))
                where.append(m.last)
            self.assertEqual(where, ["engine"] * 6 + ["processor"] * 4)
            self.assertEqual(e.fds, {})

    def test_kernel_warning_is_noticed_at_the_next_look(self):
        e = machine("clean")
        with neural_engine.open(self.path) as m:
            e.log(4, "H17 ANE: something new")
            self.assertFalse(m.check())
            self.assertIn("something new", m.why)

    def test_unfit_inputs_use_the_processor_once(self):
        machine("clean")
        with neural_engine.open(self.path) as m:
            for bad in (np.nan, np.inf, 1e6):
                x = self.x["x"].copy()
                x[0, 0, 0, 0] = bad
                m.run({"x": x})
                self.assertEqual(m.last, "processor")
            m.run(self.x)
            self.assertEqual(m.last, "engine")

    def test_only_one_process_at_a_time(self):
        machine("clean")
        with neural_engine.open(self.path) as a, neural_engine.open(self.path) as b:
            self.assertEqual((a.where, b.where), ("engine", "processor"))
            self.assertIn("another program", b.why)

    def test_waits_for_power_off_before_loading_again(self):
        e = machine("churn")            # fails when a program is loaded right after another was closed
        for _ in range(3):
            with neural_engine.open(self.path) as m:
                self.assertEqual(m.where, "engine", m.why)

    def test_out_of_service_camera_or_switched_off(self):
        e = machine("clean")
        e.put("wedged", "1")
        with neural_engine.open(self.path) as m:
            self.assertIn("out of service", m.why)
        machine("camera-busy")
        with neural_engine.open(self.path) as m:
            self.assertIn("camera", m.why)

    def test_what_the_engine_cannot_do_says_why(self):
        machine("clean")
        for name, kw, sizes, word in (("pool", {"ops": [("AveragePool", {"kernel_shape": [3, 2], "strides": [3, 2]})]}, None, "compiler does not accept"),
                                      ("whole", {"whole": True}, None, "whole numbers")):
            with self.subTest(name):
                p = small(WORK / f"{name}.onnx", **kw)
                for _ in range(2):      # the second time from the store
                    with neural_engine.open(p, sizes) as m:
                        self.assertEqual(m.where, "processor")
                        self.assertIn(word, m.why)

    def test_open_sizes_are_asked_for(self):
        machine("clean")
        with self.assertRaisesRegex(neural_engine.NeedSizes, r"x \(\?x4x16x20\)"):
            neural_engine.open(small(WORK / "open.onnx", dynamic=True))

    def test_interrupted_first_use_starts_over(self):
        machine("clean")
        r = neural_engine.records()[0]
        r.data = {k: v for k, v in r.data.items() if k in ("model", "sha256", "inputs", "compiler")} | {"verdict": "engine", "why": "?"}
        r.save()
        os.environ["NEURAL_ENGINE_OFF"] = "1"
        with neural_engine.open(self.path, sample=self.x) as m:
            self.assertIn("check", m.record.data)
        os.environ["NEURAL_ENGINE_OFF"] = "0"

    def test_power_estimate_agrees_with_what_was_measured(self):
        from neural_engine.__main__ import advice
        self.assertRegex(advice(0.62, 1.27), "about 1[89][0-9] a second")      # blur: dearer at 120 a second, cheaper at 360
        self.assertEqual(advice(5, 50), "the engine draws less")
        self.assertEqual(advice(5, 1), "the processor draws less")

    def test_the_runtime_reports_nothing(self):
        """ONNX Runtime 1.32 creates an identifier and an upload queue in the home folder when its telemetry is on."""
        home = WORK / "home"
        home.mkdir()
        env = {k: v for k, v in os.environ.items() if k not in ("XDG_CACHE_HOME", "ORT_DISABLE_TELEMETRY")} | {"HOME": str(home)}
        real_run([sys.executable, "-B", "-c", f"import sys; sys.path.insert(0, {str(ROOT / 'tool')!r}); import neural_engine; "
                  f"neural_engine.model.Processor({self.path!r}, 1)"], env=env, check=True)
        self.assertEqual(list(home.rglob("*")), [])

    def test_same_interface_as_the_live_client(self):
        for name in ("CAPS", "SECTION", "LOAD", "BUFFER", "EXEC"):
            self.assertEqual(getattr(device, name).format, getattr(live_engine, name).format)
        self.assertEqual([device.GET_CAPS, device.H16_LOAD, device.H16_EXEC],
                         [live_engine.GET_CAPS, live_engine.H16_LOAD, live_engine.H16_EXEC])


if __name__ == "__main__":
    try:
        unittest.main(verbosity=2)
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
