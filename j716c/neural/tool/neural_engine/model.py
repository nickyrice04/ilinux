# SPDX-License-Identifier: MIT
"""Decides once per model where it runs, remembers why, and falls back to the processor on any doubt."""
import errno
import hashlib
import json
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from . import compiler
from .chain import BadInput, Chain, Unsupported
from .guard import Guard, Surprise, Unfit

STORE = Path(os.environ.get("NEURAL_ENGINE_CACHE") or
             Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "neural-engine")
TOLERANCE = 0.05            # typical difference from the processor's 32-bit answer, relative to the answer's typical size


class NeedSizes(ValueError):
    """The model leaves input sizes open. An engine program is made for one fixed size."""


class Record:
    """What is known about one model at one size with one compiler. A folder in the store."""

    def __init__(self, folder):
        self.folder, self.file = folder, folder / "record.json"
        self.data = json.loads(self.file.read_text()) if self.file.exists() else {}

    def save(self, **more):
        self.data.update(more)
        self.folder.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.folder)
        with os.fdopen(fd, "w") as f:
            json.dump(self.data, f, indent=1)
            f.write("\n")
        os.replace(tmp, self.file)

    def size(self):
        return sum(p.stat().st_size for p in self.folder.rglob("*") if p.is_file())


def records():
    return [Record(p.parent) for p in sorted(STORE.glob("*/record.json"))]


def compare(got, want):
    """How far `got` is from the 32-bit answer `want`."""
    d = got.astype(np.float64) - want
    size = float(np.sqrt(np.mean(np.square(want, dtype=np.float64))))
    return {"largest": float(np.abs(d).max(initial=0)), "mean": float(np.abs(d).mean()),
            "relative": float(np.sqrt(np.mean(d * d))) / size if size else float(np.abs(d).max(initial=0))}


class Processor:
    """The unchanged 32-bit model on the processor, through ONNX Runtime."""

    def __init__(self, path, threads):
        ort = compiler.onnxruntime()
        o = ort.SessionOptions()
        o.intra_op_num_threads, o.log_severity_level = threads, 4
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.s = ort.InferenceSession(path, o, providers=["CPUExecutionProvider"])
        self.names = [v.name for v in self.s.get_outputs()]

    def run(self, feeds):
        return dict(zip(self.names, self.s.run(None, feeds)))


def open(path, sizes=None, sample=None, tolerance=TOLERANCE, threads=2, again=False, engine=True, say=lambda text: None):
    """Returns a Model that is ready to run. Only NeedSizes and unreadable files raise; everything else falls back."""
    return Model(path, sizes, sample, tolerance, threads, again, engine, say)


class Model:
    def __init__(self, path, sizes, sample, tolerance, threads, again, engine, say):
        self.path, self.threads, self.say = str(path), threads, say
        self.where, self.why = "processor", ""
        self.chain = self.guard = self._cpu = None
        self._one = threading.Lock()
        self.record = None
        inputs = compiler.inputs_of(path)
        given = {k: tuple(v) for k, v in (sizes or {}).items()} | {k: np.shape(v) for k, v in (sample or {}).items()}
        self.inputs = {k: tuple(given.get(k, shape)) for k, (_, shape) in inputs.items()}
        if not engine:
            self.why = "asked for"
            return
        if any(None in s for s in self.inputs.values()):
            raise NeedSizes("give the size of " + ", ".join(f"{k} ({'x'.join(str(n or '?') for n in inputs[k][1])})"
                                                            for k, s in self.inputs.items() if None in s))
        try:
            if not all(is_float for is_float, _ in inputs.values()):
                raise Unsupported("it takes whole numbers as input; the engine only takes half floats")
            self._find(again)
            if self.record.data["verdict"] != "engine":
                raise Unsupported(self.record.data["why"])
            self._decide(sample, tolerance)
            self._start()
        except (Unsupported, Unfit, BadInput) as e:
            self._leave(str(e))
        except Exception as e:          # a mistake in this tool must not cost the user the answer
            self._leave(f"{type(e).__name__}: {e}")

    # First use: compile, simulate, compare with the processor
    def _find(self, again):
        version = compiler.vane_version()
        h = hashlib.sha256(Path(self.path).read_bytes())
        self.sha = h.hexdigest()
        h.update(json.dumps([self.inputs, version, compiler.PREPARE], sort_keys=True).encode())
        self.record = Record(STORE / h.hexdigest()[:24])
        if again and self.record.folder.exists():
            shutil.rmtree(self.record.folder)
            self.record = Record(self.record.folder)
        if self.record.data.get("verdict") == "processor" or "outputs" in self.record.data:
            return
        shutil.rmtree(self.record.folder, ignore_errors=True)       # an earlier first use was interrupted
        self.say("first use of this model at this size: compiling")
        self.record.save(model=Path(self.path).name, sha256=self.sha, inputs=self.inputs, compiler=version, verdict="engine",
                         why="compiling did not finish")
        prepared = self.record.folder / "prepared.onnx"
        start = time.monotonic()
        try:
            outputs, kinds = compiler.prepare(self.path, prepared, self.inputs)
            chain = compiler.compile_model(prepared, self.record.folder / "chain")
        except Exception as e:          # whatever it is, the processor still runs the original file
            why = str(e) if isinstance(e, Unsupported) else f"preparing it failed: {type(e).__name__}: {str(e)[:200]}"
            self.record.save(verdict="processor", why=why)
            return
        finally:
            prepared.unlink(missing_ok=True)
        self.record.save(outputs=outputs, operators=kinds, programs=len(chain.stages), compile_s=round(time.monotonic() - start, 2),
                         why="compiled, not compared yet")

    def _decide(self, sample, tolerance):
        """The simulated answer must match the processor's before anything goes to the engine."""
        self.chain = chain = Chain(self.record.folder / "chain")
        if sorted(chain.names) != sorted(self.inputs):
            raise Unsupported("the compiled model has other inputs than the original")
        if "check" not in self.record.data:
            kind = "given by the user" if sample else "made-up numbers"
            if not sample:
                rng = np.random.default_rng(1)
                sample = {k: rng.random(s, np.float32) for k, s in self.inputs.items()}
            values = {k: np.ascontiguousarray(sample[k], np.float32) for k in chain.names}
            self.say("simulating it on the processor to know the right answer; this can take minutes")
            start = time.monotonic()
            try:
                raw = compiler.simulate(chain, list(values.values()))
            except (BadInput, Unsupported) as e:
                self.record.save(verdict="processor", why=str(e))
                raise
            want = self.processor().run(values)
            check = {name: compare(half.reshape(want[name].shape), want[name]) for name, _, half in chain.results}
            np.savez(self.record.folder / "sample.npz", *values.values(), **{f"out{i}": r for i, r in enumerate(raw)})
            self.record.save(check=check, sample=kind, simulate_s=round(time.monotonic() - start, 2),
                             why="simulated answer compared with the processor")
        name, worst = max(self.record.data["check"].items(), key=lambda x: x[1]["relative"])
        if not worst["relative"] <= tolerance:
            raise Unsupported(f"half floats change the answer too much: {name} differs by {100 * worst['relative']:.1f}% "
                              f"(limit {100 * tolerance:.0f}%, compared with {self.record.data['sample']})")

    # Every start: load, and the stored sample must come back bit for bit as simulated
    def _start(self):
        runs, kernel, chain = self.record.data.get("runs", {}), os.uname().release, self.chain
        if runs.get(kernel, "ok") != "ok":
            raise Unsupported(f"it went wrong on the engine earlier: {runs[kernel]}")
        self.guard = Guard()
        with np.load(self.record.folder / "sample.npz") as z:
            values = [z[f"arr_{i}"] for i in range(len(chain.names))]
            want = [z[f"out{i}"] for i in range(len(chain.outputs))]
        if not runs:
            self.say("first run of this program on the engine")
            os.sync()                   # a hard hang would lose unsaved work
        try:
            start = time.monotonic()
            chain.load(self.guard)
            self.load_ms = round(1e3 * (time.monotonic() - start), 2)
            chain.put(values)
            chain.run()
            self.guard.check("the check run", len(chain.stages))
            if not all(np.array_equal(raw, w) for (_, raw, _), w in zip(chain.results, want)):
                raise Surprise("the engine's answer to the stored sample is not the simulated one")
        except (OSError, Surprise) as e:
            self._failed(e)
            return
        if kernel not in runs:
            self.record.save(runs=runs | {kernel: "ok"})
        self.where = "engine"
        self.why = f"{len(chain.stages)} program{'s' * (len(chain.stages) > 1)}, check run exact"

    def _failed(self, error):
        """The engine misbehaved: no second try, now or later, until someone asks for it."""
        why = str(error) if isinstance(error, Surprise) else f"the driver answered: {error.strerror or error}"
        if getattr(error, "errno", None) not in (errno.ENOSPC, errno.EBUSY, errno.ENOMEM, errno.EINTR):
            self.record.save(runs=self.record.data.get("runs", {}) | {os.uname().release: why})
        self._leave(why)

    def _leave(self, why):
        if self.guard:
            if self.chain:
                self.chain.close(self.guard)
            self.guard.close()
        self.chain = self.guard = None
        self.where, self.why = "processor", why

    # Use
    def processor(self):
        if not self._cpu:
            self._cpu = Processor(self.path, self.threads)
        return self._cpu

    def run(self, feeds):
        """{input name: array} to {output name: array}. self.last says where this one ran."""
        with self._one:
            if self.chain:
                try:
                    self.chain.put([np.asarray(feeds[k], np.float32) for k in self.chain.names])
                    self.chain.run()
                    self.guard.jobs += len(self.chain.stages)
                    self.last = "engine"
                    return {k: v.reshape(self.record.data["outputs"][k]) for k, v in self.chain.get().items()}
                except BadInput:
                    pass                # this input only; the next may fit
                except OSError as e:
                    self._failed(e)
            self.last = "processor"
            return self.processor().run(feeds)

    def check(self, what="use"):
        """Looks at the kernel log, the engine's state and its request counter. Leaves the engine on any surprise."""
        if self.chain:
            try:
                self.guard.check(what)
            except (Surprise, Unfit) as e:
                self._failed(Surprise(str(e)))
        return self.where == "engine"

    def close(self):
        self.check("closing")
        if self.chain:
            self._leave("closed")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
