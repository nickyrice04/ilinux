# SPDX-License-Identifier: MIT
"""The only process that opens the engine. It does one thing per line it is told, then answers.

live.py checks the kernel log and the counters between any two lines, so nothing further is sent
to the engine after the first surprise. This process never retries.
"""
import errno
import hashlib
import json
import sys
import time
from pathlib import Path

import engine

programs = {}


def ms(start):
    return round((time.monotonic_ns() - start) / 1e6, 4)


def files(folder):
    folder = Path(folder)
    spec = json.loads((folder / "program.json").read_text())
    data = {}
    for name, want in spec["sha256"].items():
        data[name] = (folder / name).read_bytes()
        if hashlib.sha256(data[name]).hexdigest() != want:
            raise ValueError(f"{folder.name}/{name} is not the packaged file")
    return spec, data


def do(cmd):
    op, slot = cmd["op"], cmd.get("slot")
    if op == "open":
        programs[slot] = p = engine.Program()
        return {"caps": p.caps()}
    if op == "load":
        p = programs[slot]
        spec, p.data = files(cmd["dir"])
        p.cases = spec["cases"]
        start = time.monotonic_ns()
        p.load(p.data["program.hwx"], [p.data[s] for s in engine.SECTIONS])
        return {"ms": ms(start), "surfaces": [list(x) for x in zip(p.sizes, p.directions)]}
    if op == "run":
        # One entry per execution: which program and which case. Timed around the request only.
        times, right, first_wrong = [], 0, None
        for slot, number in cmd["runs"]:
            p = programs[slot]
            case = p.cases[number % len(p.cases)]
            p.put([p.data[n] for n in case["inputs"]])
            start = time.monotonic_ns()
            p.go()
            times.append(ms(start))
            got, want = p.get(), p.data[case["expected"]]
            if got == want:
                right += 1
            elif first_wrong is None:
                bad = [i for i in range(0, len(want), 2) if got[i:i + 2] != want[i:i + 2]]
                first_wrong = {"program": slot, "case": number % len(p.cases), "wrong_values": len(bad),
                               "of": len(want) // 2, "untouched": got == b"\xff" * len(got),
                               "first": [bad[0] // 2, got[bad[0]:bad[0] + 2].hex(), want[bad[0]:bad[0] + 2].hex()]}
                break
        return {"times": times, "right": right, "values": len(want) // 2, "wrong": first_wrong}
    if op == "close":
        start = time.monotonic_ns()
        programs.pop(slot).close()
        return {"ms": ms(start)}
    raise ValueError(op)


def main():
    for line in sys.stdin:
        start = time.monotonic_ns()
        try:
            reply = {"ok": True, **do(json.loads(line))}
        except OSError as e:
            reply = {"ok": False, "error": errno.errorcode.get(e.errno, str(e.errno)), "ms": ms(start)}
        except (ValueError, KeyError, TypeError) as e:
            reply = {"ok": False, "error": f"{type(e).__name__}: {e}", "ms": ms(start)}
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
