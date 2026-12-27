# SPDX-License-Identifier: MIT
"""A compiled model: one or more programs in a fixed order, described by Vane's chain.json (version 2) and manifest.json.

Layout, from Vane's manifests: half floats, channels first, every row padded to 64 bytes. The manifests give shape and
strides of every buffer, so nothing about the layout is assumed here.
"""
import json

import numpy as np

from . import device

HALF_MAX = 65504.0


class Unsupported(Exception):
    pass


class BadInput(Exception):
    """This input cannot be stored in half floats. The caller runs it on the CPU."""


def view(raw, offset, shape, strides):
    return np.ndarray(shape, np.float16, buffer=raw, offset=offset, strides=(*strides, 2))


class Stage:
    def __init__(self, folder, spec):
        info = json.loads((folder / spec["manifest"]).read_text())
        self.name, self.sources = spec["name"], spec["inputs"]
        self.hwx = folder / spec["hwx"]
        self.inputs = [s for s in info["surfaces"] if s["direction"] == "input"]
        self.want = [(s["span"], 1 if s["direction"] == "input" else 2) for s in info["surfaces"]]
        self.outputs = info["outputs"]
        self.size = sum(p.stat().st_size for p in self.files())
        if len(self.inputs) != len(self.sources) or [d for _, d in self.want].count(2) != 1:
            raise Unsupported(f"{self.name}: unexpected buffers")

    def files(self):
        return [self.hwx, *(self.hwx.with_name(n) for n in device.SECTIONS)]


class Chain:
    def __init__(self, folder):
        self.folder = folder
        m = json.loads((folder / "chain.json").read_text())
        if m["version"] != 2 or m["kind"] != "dag" or m["verification"] != "semantic":
            raise Unsupported(f"unknown kind of compiled model ({m['kind']}, version {m['version']})")
        self.stages = [Stage(folder, s) for s in m["stages"]]
        self.names = [i["name"] for i in m["inputs"]]
        self.outputs = [(o["name"], o["stage"], o.get("output", 0)) for o in m["outputs"]]
        self.const = (folder / m["constants"]).read_bytes() if m.get("constants") else b""
        self.no_minus_zero = m["requires_ne_norm_inputs"]
        self.programs = None

    def bind(self, buffers):
        """buffers: per stage (list of input buffers, output buffer). Works out every copy once."""
        self.buffers = buffers
        at = {s.name: k for k, s in enumerate(self.stages)}
        self.feeds, self.moves = [], [[] for _ in self.stages]

        def result(name, number):
            o = self.stages[at[name]].outputs[number]
            return buffers[at[name]][1][o["offset"]:o["offset"] + o["bytes"]], o

        for k, s in enumerate(self.stages):
            for buf, spec, src in zip(buffers[k][0], s.inputs, s.sources):
                kind = src["from"]
                if kind == "input":
                    self.feeds.append((src.get("index", 0), view(buf, 0, spec["shape"], spec["strides"])))
                elif kind == "const":
                    buf[:src["bytes"]] = np.frombuffer(self.const, np.uint8, src["bytes"], src.get("offset", 0))
                elif kind == "stage":
                    self.moves[k].append((buf[:], result(src["stage"], src.get("output", 0))[0]))
                elif kind == "packed":
                    for slot in src["slots"]:
                        if slot["from"] != "stage":
                            raise Unsupported("the model has more inputs than one program can take separately")
                        part = buf[slot["dst_offset"]:slot["dst_offset"] + slot["bytes"]]
                        self.moves[k].append((part, result(slot["stage"], slot.get("output", 0))[0]))
                else:
                    raise Unsupported(f"unknown input source {kind}")
        for moves in self.moves:
            if any(a.size != b.size for a, b in moves):
                raise Unsupported("two programs disagree about the size of a buffer")
        self.results = []
        for name, stage, number in self.outputs:
            raw, o = result(stage, number)
            shape = (o["n"], o["channels"], o["height"], o["width"])
            self.results.append((name, raw, view(raw, 0, shape, (o["batch_stride"], o["plane_stride"], o["row_stride"]))))

    def put(self, values):
        """values: float arrays in the order of self.names."""
        for v in values:
            if not (v.min() >= -HALF_MAX and v.max() <= HALF_MAX):     # false for "not a number" too
                raise BadInput("an input is not a number, or too large for half floats")
        for index, dst in self.feeds:
            np.copyto(dst, values[index].reshape(dst.shape), casting="same_kind")
            if self.no_minus_zero:
                bits = dst.view(np.uint16)
                bits[bits == 0x8000] = 0

    def step(self, execute):
        for k, moves in enumerate(self.moves):
            for dst, src in moves:
                np.copyto(dst, src)
            execute(k)

    def get(self):
        return {name: half.astype(np.float32) for name, _, half in self.results}

    # On the engine
    def load(self, guard):
        """Loads every program. Each is checked before the next. Programs stay loaded until close()."""
        self.programs = []
        for s in self.stages:
            guard.may_load()
            p = device.Program()
            self.programs.append(p)
            if p.caps() != (3, 17):
                raise OSError(95, "this engine or driver interface is not the tested one")
            hwx, *sections = (f.read_bytes() for f in s.files())
            found = p.load(hwx, sections)
            guard.check(f"load {s.name}")
            if len(found) != len(s.want) or any(a < b or d != e for (a, d), (b, e) in zip(found, s.want)):
                raise Unsupported(f"the driver reports buffers {found}, expected {s.want}")
        self.bind([([b for b in p.surfaces if b is not p.output], p.output) for p in self.programs])

    def run(self):
        self.step(lambda k: self.programs[k].run())

    def close(self, guard):
        if self.programs:
            guard.freed = True
            for p in self.programs:
                p.close()
        self.programs = None
