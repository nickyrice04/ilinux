#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Which operators does each model need, and which does Vane's front end know? Reads files only."""
import collections, re, sys
from pathlib import Path
import onnx
ROOT = Path(__file__).resolve().parent.parent
src = (ROOT / "upstream/vane-new/Vane/Frontend/Lower.lean").read_text()
known = set(re.findall(r'\|\s*"([A-Z][A-Za-z]+)"', src))
def walk(g):
    for n in g.node:
        yield n
        for a in n.attribute:
            if a.type == onnx.AttributeProto.GRAPH: yield from walk(a.g)
for path in sys.argv[1:]:
    m = onnx.load(path)
    ops = collections.Counter(n.op_type for n in walk(m.graph))
    miss = {k: v for k, v in ops.items() if k not in known}
    io = [f"{i.name}{[d.dim_value or d.dim_param or '?' for d in i.type.tensor_type.shape.dim]}" for i in m.graph.input if i.name not in {t.name for t in m.graph.initializer}]
    print(f"{path}: opset {[o.version for o in m.opset_import if not o.domain]}, {sum(ops.values())} nodes, inputs {io}")
    print("   not known:", miss or "none"); print("   all:", dict(ops.most_common()))
