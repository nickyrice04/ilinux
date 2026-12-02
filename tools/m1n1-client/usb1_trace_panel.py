#!/usr/bin/env python3
"""Decode two transcribed T3 panel lines. Reads stdin only, never USB."""
import json
import re
import sys

MASK = (1 << 18) - 1
PHASES = ("reset", "stack", "c", "init", "preflag", "ack")


def decode(lines):
    if len(lines) != 2:
        raise ValueError("TWO_LINES_REQUIRED")
    first = re.fullmatch(r"T3 (end|late) valid=([01]) list=([\da-f]{5}) self=([\da-f]{5}) "
                         r"control=([\da-f]{5}) unknown=([\da-f]{2})", lines[0], re.ASCII)
    second = re.fullmatch("T3 " + " ".join(name + r"=([\da-f]{5})" for name in PHASES),
                          lines[1], re.ASCII)
    if not first or not second:
        raise ValueError("INCOMPLETE_PANEL")
    when, valid, listed, primary, control, unknown = first.groups()
    primary = int(primary, 16)
    if (valid != "1" or int(listed, 16) != MASK or not 0 < primary <= MASK
            or primary & (primary - 1) or int(control, 16) != primary or int(unknown, 16)):
        raise ValueError("CONTROL_OR_TOPOLOGY")
    masks = [int(group, 16) for group in second.groups()]
    if any(m & ~MASK for m in masks):
        raise ValueError("INVALID_MASK")
    counts = {}
    previous = MASK ^ primary
    for phase, bits in zip(PHASES, masks):
        bits &= ~primary
        if bits & ~previous:
            raise ValueError("OBSERVATIONS_OUT_OF_ORDER")
        previous = bits
        counts[phase] = [i for i in range(18) if bits & (1 << i)]
    return {"sample": when, "secondary_slots_by_phase": counts,
            "observed_secondary_ack_count": len(counts["ack"])}


if __name__ == "__main__":
    try:
        sample = sys.stdin.read(513)
        if len(sample) > 512:
            raise ValueError("INPUT_TOO_LONG")
        print(json.dumps(decode(sample.strip().splitlines())))
    except ValueError as error:
        print(json.dumps({"status": "UNQUALIFIED", "reason": str(error)}))
        sys.exit(1)
