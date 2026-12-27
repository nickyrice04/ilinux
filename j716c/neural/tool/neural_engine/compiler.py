# SPDX-License-Identifier: MIT
"""From an ordinary ONNX file to engine programs: fix the sizes, store half floats, compile with Vane, simulate.

Vane (MIT) runs in a sandbox: no network, no engine, no home folder, two processor cores, limited memory and time.
"""
import collections
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np

from .chain import Chain, Unsupported

PREPARE = 2                 # counts up when prepare() changes its result, so stored programs are made again
VANE = Path(os.environ.get("NEURAL_ENGINE_VANE") or Path(__file__).resolve().parents[1] / "bin" / "vane")
CORES = os.environ.get("NEURAL_ENGINE_CORES", "6-7")


def onnxruntime():
    """Version 1.32 reports each start to Microsoft, with an identifier it keeps in ~/.cache, unless this variable is set before
    it is loaded. Its import also prints a complaint about /sys/class/accel, which it only looks at to list devices."""
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"
    old, null = os.dup(2), os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(null, 2)
        import onnxruntime as ort
        ort.set_default_logger_severity(4)
    finally:
        os.dup2(old, 2)
        os.close(old)
        os.close(null)
    return ort


def vane_version():
    return hashlib.sha256(VANE.read_bytes()).hexdigest()


def inputs_of(path):
    """{name: (is it a float input, sizes; None where the model leaves a size open)}"""
    import onnx
    m = onnx.load(path, load_external_data=False)
    weights = {t.name for t in m.graph.initializer}
    out = {}
    for i in m.graph.input:
        if i.name not in weights:
            t = i.type.tensor_type
            out[i.name] = (t.elem_type in (1, 10), [d.dim_value if d.HasField("dim_value") else None for d in t.shape.dim])
    return out


def prepare(src, dst, sizes):
    """Fixed sizes, everything that no longer varies folded away, 32-bit floats stored as 16-bit. The rounding to 16 bits is
    the only change to the arithmetic. Returns {output name: sizes}."""
    import onnx
    from onnx import TensorProto as T, numpy_helper as nh
    ort = onnxruntime()
    m = onnx.load(src)
    for i in m.graph.input:
        for d, n in zip(i.type.tensor_type.shape.dim, sizes.get(i.name, ())):
            d.Clear()
            d.dim_value = n
    del m.graph.value_info[:]
    fixed, folded = dst.with_suffix(".fixed"), dst.with_suffix(".folded")
    onnx.save(m, fixed)
    o = ort.SessionOptions()
    o.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC      # standard operators only
    o.optimized_model_filepath = str(folded)
    o.intra_op_num_threads, o.log_severity_level = 2, 4
    # MatMulAddFusion turns 3-D products into a form the engine compiler does not accept.
    s = ort.InferenceSession(fixed, o, providers=["CPUExecutionProvider"], disabled_optimizers=["MatMulAddFusion"])
    outputs = {v.name: v.shape for v in s.get_outputs()}
    del s
    m = onnx.load(folded)
    fixed.unlink()
    folded.unlink()
    keep = {n.input[k] for n in m.graph.node if n.op_type == "Resize" for k in (1, 2) if len(n.input) > k}

    def half(t):
        if t.data_type != T.FLOAT:
            return t
        a = nh.to_array(t)
        if np.abs(a[np.isfinite(a)]).max(initial=0) > 65504:
            raise Unsupported(f"the model holds numbers too large for half floats ({t.name})")
        return nh.from_array(a.astype(np.float16) + np.float16(0), t.name)
    for k, t in enumerate(m.graph.initializer):
        if t.name not in keep:
            m.graph.initializer[k].CopyFrom(half(t))
    for n in m.graph.node:
        for a in n.attribute:
            if a.type == onnx.AttributeProto.TENSOR and not (n.op_type == "Constant" and n.output[0] in keep):
                a.t.CopyFrom(half(a.t))
            if n.op_type == "Cast" and a.name == "to" and a.i == T.FLOAT:
                a.i = T.FLOAT16
    for v in [*m.graph.input, *m.graph.output]:
        if v.type.tensor_type.elem_type == T.FLOAT:
            v.type.tensor_type.elem_type = T.FLOAT16
        elif v.type.tensor_type.elem_type != T.FLOAT16:
            raise Unsupported(f"{v.name} holds whole numbers; the engine only takes half floats")
    del m.graph.value_info[:]
    for x in [x for x in m.opset_import if x.domain not in ("", "ai.onnx")]:
        m.opset_import.remove(x)
    try:
        m = onnx.shape_inference.infer_shapes(m, strict_mode=True)
        onnx.checker.check_model(m)
    except (onnx.shape_inference.InferenceError, onnx.checker.ValidationError) as e:
        raise Unsupported(f"the model does not stay valid in half floats: {str(e).strip().splitlines()[0][:200]}")
    onnx.save(m, dst)
    if any(not isinstance(n, int) for shape in outputs.values() for n in shape):
        raise Unsupported("the size of an output depends on the input's content")
    kinds = collections.Counter(n.op_type for n in m.graph.node)
    return outputs, dict(kinds.most_common())


def vane(folder, *args, limit):
    """Runs Vane with `folder` as /out, the only place it can write. Returns its last line on failure, None on success."""
    cmd = ["systemd-run", "--user", "--quiet", "--scope", "--collect", "-p", "MemoryMax=8G", "-p", "MemorySwapMax=0",
           "-p", "TasksMax=64", "-p", f"RuntimeMaxSec={limit}", "--", "nice", "-n", "19", "taskset", "-c", CORES,
           "bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL", "--proc", "/proc",
           "--dev", "/dev", "--tmpfs", "/tmp", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib",
           "--symlink", "usr/lib", "/lib64", "--ro-bind", str(VANE), "/vane", "--bind", str(folder), "/out",
           "--chdir", "/out", "--clearenv", "--setenv", "LC_ALL", "C", "/vane", *args]
    p = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if p.returncode == 0:
        return None
    if p.returncode in (-15, 143):
        return f"no result within {limit} s"
    lines = [x.strip() for x in (p.stdout + p.stderr).splitlines() if x.strip()]
    return (lines[-1] if lines else f"exit {p.returncode}")[:300]


def compile_model(prepared, folder, limit=900):
    folder.mkdir()
    shutil.copy(prepared, folder / "model.onnx")
    why = vane(folder, "compile-onnx", "--target", "h17", "--partition", "auto", "--model", "/out/model.onnx",
               "--out-dir", "/out", "--emit-sections", limit=limit)
    (folder / "model.onnx").unlink()
    if why:
        raise Unsupported(f"the engine compiler does not accept it: {why}")
    chain = Chain(folder)
    for s in chain.stages:
        why = vane(folder, "validate", "--hwx", f"/out/{s.hwx.relative_to(folder)}", "--check-tasks", limit=limit)
        if why:
            raise Unsupported(f"the compiled program did not pass its check: {why}")
    return chain


def simulate(chain, values, limit=900):
    """What the engine should answer, bit for bit, worked out on the processor. Slow. Returns the raw output buffers."""
    chain.bind([([np.zeros(n, np.uint8) for n, d in s.want if d == 1], np.zeros(next(n for n, d in s.want if d == 2), np.uint8))
                for s in chain.stages])
    chain.put(values)

    def execute(k):
        s, (ins, out) = chain.stages[k], chain.buffers[k]
        args = ["sim-hwx", "--hwx", f"/out/{s.hwx.relative_to(chain.folder)}"]
        for i, buf in enumerate(ins):
            buf.tofile(chain.folder / f"sim-in{i}")
            args += ["--input", f"/out/sim-in{i}"]
        why = vane(chain.folder, *args, "--out", "/out/sim-out", limit=limit)
        if why:
            raise Unsupported(f"the simulator did not finish: {why}")
        got = np.fromfile(chain.folder / "sim-out", np.uint8)
        out[:got.size] = got
        for f in chain.folder.glob("sim-*"):
            f.unlink()
    chain.step(execute)
    return [raw.copy() for _, raw, _ in chain.results]
