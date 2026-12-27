# SPDX-License-Identifier: MIT
"""The same blur model on the engine, the graphics processor and the processor. Every arm takes a 32-bit picture and returns
a 32-bit mask, so the conversions each one needs are part of its cost."""
from pathlib import Path

import numpy as np

import neural_engine

ROOT = Path(__file__).resolve().parents[1]
ONNX = ROOT / "models/selfie/model.onnx"
NCNN = ROOT / "work/ncnn/selfie/model.ncnn"         # made from the same file by pnnx 20261020, half floats
SIZES = {"pixel_values": (1, 3, 256, 256)}


class Rest:
    """Nothing to do, but wakes at the same moments."""
    def run(self, x):
        return None


class Engine:
    def __init__(self):
        self.m = neural_engine.open(ONNX, SIZES)
        if self.m.where != "engine":
            raise SystemExit(f"not on the engine: {self.m.why}")

    def run(self, x):
        out = self.m.run({"pixel_values": x})["alphas"]
        if self.m.last != "engine":
            raise SystemExit(f"left the engine: {self.m.why}")
        return out

    def check(self):
        if not self.m.check():
            raise SystemExit(f"left the engine: {self.m.why}")


class Ncnn:
    """ncnn, the usual choice for small camera models, on one processor core or the graphics processor. Half floats, except that
    the graphics processor calculates in 32 bits: its 16-bit maths got two of the 24 photographs wrong and was not faster."""
    def __init__(self, gpu):
        import ncnn
        self.ncnn, self.net = ncnn, ncnn.Net()
        o = self.net.opt
        o.use_vulkan_compute, o.num_threads = gpu, 1
        o.use_fp16_packed = o.use_fp16_storage = True
        o.use_fp16_arithmetic = not gpu
        if gpu:
            self.net.set_vulkan_device(0)
        assert self.net.load_param(f"{NCNN}.param") == 0 and self.net.load_model(f"{NCNN}.bin") == 0

    def run(self, x):
        e = self.net.create_extractor()
        e.input("in0", self.ncnn.Mat(x[0]))
        code, out = e.extract("out0")
        assert code == 0
        return np.array(out)


class Ort:
    """What the general tool falls back to: ONNX Runtime, 32-bit, two threads."""
    def __init__(self, threads=2):
        self.p = neural_engine.model.Processor(str(ONNX), threads)

    def run(self, x):
        return self.p.run({"pixel_values": x})["alphas"]


MAKE = {"rest": Rest, "engine": Engine, "gpu": lambda: Ncnn(True), "cpu": lambda: Ncnn(False), "cpu-ort": Ort}
