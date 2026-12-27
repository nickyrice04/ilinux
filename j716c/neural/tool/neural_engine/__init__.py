# SPDX-License-Identifier: MIT
"""Run an ordinary neural network (an ONNX file) on the Apple Neural Engine, or on the processor when the engine cannot.

    import neural_engine
    m = neural_engine.open("model.onnx", {"x": (1, 3, 256, 256)}, sample={"x": picture})
    print(m.where, m.why)
    answer = m.run({"x": picture})["y"]

The first open() of a model compiles it, simulates it and compares the simulation with the processor; that can take minutes
and is stored in ~/.cache/neural-engine. Later ones take milliseconds. Programs stay loaded while the Model is open. Nothing
runs in the background: the driver powers the engine off two seconds after the last run() and wakes it for the next.
"""
from .model import Model, NeedSizes, Record, open, records

__all__ = ["Model", "NeedSizes", "Record", "open", "records"]
