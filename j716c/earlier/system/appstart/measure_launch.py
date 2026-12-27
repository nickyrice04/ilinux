#!/usr/bin/python3 -IB
# SPDX-License-Identifier: MIT
"""Time from starting a launcher to the end of a stand-in program that exits at once.

The stand-in is /usr/bin/true padded with random bytes. It takes the place of
Blender and Godot in a private home. Original and patched launchers alternate.
  measure_launch.py ROUNDS > evidence/launchers.json
"""
import hashlib
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
SIZES = (1 << 20, 4 << 20, (8 << 20) - 4096)
OLD = {"creative.py": "parity/src/creative.py", "eyelinux-gfx": "summit/graphics/bin/eyelinux-gfx"}
PINS = ("486cb57f2eb6ad2afa6a7e16ef8eb19c6886c2572921e47608a9e301a5f20704",
        "5a7823b0457b0aa95ae0035a9dfd2e871596d31f14c2286f4b6c7cc91e11fc35")
MODULE = b"def prepare(root, args, *, zink=True):\n    return [str(root) + '/usr/bin/blender', *args], {}\n"


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(0o700)
    return hashlib.sha256(data).hexdigest()


def script(home, name, new, pin, module):
    text = (HERE / "candidate/2-record" / name if new else PROJECT / OLD[name]).read_text()
    for old, value in ((PINS[0], pin), (PINS[1], pin), ("@LAUNCH_SHA@", module),
                       ("4e881ff3737b4bc0123be29b9d5f6381cb8650d52774d590801e881a9243e1b9", module),
                       ('f"/run/user/{os.getuid()}"', repr(str(home / "run"))),
                       ("SETTLED = 2_000_000_000", "SETTLED = 0"),
                       ("pwd.getpwuid(os.getuid()).pw_dir", repr(str(home)))):
        text = text.replace(old, value)
    return text.encode()


def main(rounds):
    os.umask(0o077)
    result = dict(rounds=rounds, cpus=sorted(os.sched_getaffinity(0)), unit="ms, median and range", rows=[])
    with tempfile.TemporaryDirectory(dir=HERE) as temp:
        for size in SIZES:
            home = Path(temp) / str(size)
            (home / "run").mkdir(parents=True)
            stub = Path("/usr/bin/true").read_bytes()
            data = stub + os.urandom(size - len(stub))
            share = home / ".local/share/eyelinux"
            pin = put(share / "parity-blender-5.2.3/usr/bin/blender", data)
            put(share / "parity-godot-4.6.3/godot", data)
            module = put(share / "parity-blender-5.2.3/blender_launch.py", MODULE)
            put(home / ".local/bin/eyelinux-blender", b"#!/bin/true\n")
            routes = {}
            for new in (False, True):
                folder = home / ("new" if new else "old")
                put(folder / "eyelinux-godot", script(home, "creative.py", new, pin, module))
                put(folder / "eyelinux-gfx", script(home, "eyelinux-gfx", new, pin, module))
                routes[("Godot", new)] = [str(folder / "eyelinux-godot"), "--project-manager"]
                routes[("Blender Vulkan button", new)] = [str(folder / "eyelinux-gfx"), "run", "--path", "vulkan", "blender"]
            routes[("Python start only", None)] = ["/usr/bin/python3", "-I", "-c", "pass"]
            samples = {key: [] for key in routes}
            env = dict(HOME=str(home), PATH="/usr/bin", LANG="C.UTF-8")
            for turn in range(rounds + 1):
                for key in list(routes) if turn % 2 else reversed(list(routes)):
                    # A blocking wait. subprocess polls with growing sleeps when
                    # given a timeout, which rounds every result up.
                    start = time.perf_counter()
                    pid = os.posix_spawn(routes[key][0], routes[key], env)
                    _, status, usage = os.wait4(pid, 0)
                    wall = 1e3 * (time.perf_counter() - start)
                    if status:
                        raise RuntimeError(f"{key} returned {status}")
                    if turn:            # the first round also creates the record
                        samples[key].append((wall, 1e3 * (usage.ru_utime + usage.ru_stime)))
            for (route, new), values in samples.items():
                result["rows"].append(dict(bytes=size, route=route, patched=new, wall=round(statistics.median(v[0] for v in values), 2),
                                           wall_range=[round(f(v[0] for v in values), 2) for f in (min, max)],
                                           cpu=round(statistics.median(v[1] for v in values), 2)))
    print(json.dumps(result, indent=1))


main(int(sys.argv[1]))
