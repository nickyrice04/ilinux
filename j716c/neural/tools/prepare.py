#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Turn an ordinary ONNX file into what Vane accepts: fixed sizes, half floats, self-contained.

prepare.py IN.onnx OUT.onnx name=1,3,224,224 [name=...]
1. fix the input sizes, 2. let ONNX Runtime fold everything that no longer varies (its "basic", standard-operator
level), 3. store all 32-bit floats as 16-bit. The rounding in step 3 is the only change to the arithmetic.
"""
import os; os.environ["ORT_DISABLE_TELEMETRY"] = "1"     # 1.32 reports every start to Microsoft otherwise
import sys
from pathlib import Path
import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto as T, numpy_helper as nh

src, dst, *shapes = sys.argv[1:]
shapes = {k: [int(x) for x in v.split(",")] for k, v in (s.split("=") for s in shapes)}
m = onnx.load(src)
for i in m.graph.input:
    if i.name in shapes:
        dims = i.type.tensor_type.shape.dim
        assert len(dims) == len(shapes[i.name]), i.name
        for d, n in zip(dims, shapes[i.name]):
            d.Clear(); d.dim_value = n
del m.graph.value_info[:]
fixed = dst + ".fixed"
onnx.save(m, fixed)
o = ort.SessionOptions()
o.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
o.optimized_model_filepath = dst + ".folded"
o.intra_op_num_threads = 2
o.log_severity_level = 3
# MatMulAddFusion turns 3-D products into reshape plus Gemm, which the engine compiler handles worse.
ort.InferenceSession(fixed, o, providers=["CPUExecutionProvider"], disabled_optimizers=["MatMulAddFusion"])
m = onnx.load(dst + ".folded")
keep32 = {n.input[k] for n in m.graph.node if n.op_type == "Resize" for k in (1, 2) if len(n.input) > k}
def half(t):
    if t.data_type != T.FLOAT: return t
    a = nh.to_array(t)
    b = np.clip(a, -65504, 65504).astype(np.float16) + np.float16(0)
    lost = np.count_nonzero((b == 0) & (a != 0))
    if lost: print(f"   {t.name[:50]}: {lost} of {a.size} values became zero")
    return nh.from_array(b, t.name)
for k, t in enumerate(m.graph.initializer):
    if t.name not in keep32: m.graph.initializer[k].CopyFrom(half(t))
for n in m.graph.node:
    for a in n.attribute:
        if a.type == onnx.AttributeProto.TENSOR and not (n.op_type == "Constant" and n.output[0] in keep32): a.t.CopyFrom(half(a.t))
        if n.op_type == "Cast" and a.name == "to" and a.i == T.FLOAT: a.i = T.FLOAT16
for v in list(m.graph.input) + list(m.graph.output):
    if v.type.tensor_type.elem_type == T.FLOAT: v.type.tensor_type.elem_type = T.FLOAT16
del m.graph.value_info[:]
for x in [x for x in m.opset_import if x.domain not in ("", "ai.onnx")]:
    m.opset_import.remove(x)
m = onnx.shape_inference.infer_shapes(m, strict_mode=True)
onnx.checker.check_model(m)
onnx.save(m, dst)
Path(fixed).unlink(); Path(dst + ".folded").unlink()
import collections
print(f"   {Path(src).name}: opset {m.opset_import[0].version}, {len(m.graph.node)} nodes left:", dict(collections.Counter(n.op_type for n in m.graph.node).most_common()))
print("   outputs:", [(v.name, [d.dim_value for d in v.type.tensor_type.shape.dim]) for v in m.graph.output])
