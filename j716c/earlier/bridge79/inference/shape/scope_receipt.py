"""Require complete, resource-bounded S2 evidence. No graphics or ML runtime is loaded."""
from pathlib import Path
import sys

import bindings as b

TOOLS = Path(__file__).resolve().parents[2] / 'graphics/tools'
sys.path.insert(0, str(TOOLS))
try:
    import b79evidence as gate
finally:
    sys.path.pop(0)

b.need(Path(gate.__file__).resolve() == TOOLS / 'b79evidence.py', 's2_evidence_helper')
SOURCES = gate.SOURCES


def verify(v, run):
    try:
        gate.verify(v, run, paired=True)
    except (AttributeError, KeyError, TypeError, ValueError, OSError, OverflowError) as err:
        raise b.Mismatch('s2_scope_evidence') from err
