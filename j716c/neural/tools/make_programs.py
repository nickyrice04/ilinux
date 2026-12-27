#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the three small test programs for the live scripts. Offline, no device.

add and sub: one element-wise operation on 1x4x1x32 half floats, exactly representable, expected
values computed here. denoise: Vane's pinned 20-layer image denoiser fixture (tests/models/dncnn20_fp16.onnx,
MIT), expected values from Vane's bit-exact simulator. Every program is compiled twice and must match.
"""
import hashlib, json, random, shutil, struct, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WORK = ROOT / "work" / "compile"
OUT = ROOT / "programs"
SECTIONS = ("generic.bin", "operation.bin", "procedure.bin", "text-properties.bin")
CASES = {"add128": 8, "sub128": 8, "dncnn20": 4}
LOCK = ROOT.parent / "lab.lock"
CACHE = WORK / "sim"  # the interpreted simulator needs about two minutes per dncnn20 case


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def vane(folder, *args, lock=False):
    pre = ["flock", str(LOCK)] if lock else []
    subprocess.run([*pre, str(HERE / "vane.sh"), str(folder), *args], check=True, stdout=subprocess.DEVNULL)


def simulated(d, names, seed):
    key = hashlib.sha256("".join(sha(d / f) for f in ("program.hwx", *names)).encode()).hexdigest()
    hit = CACHE / key
    if not hit.exists():
        args = sum((["--input", f"/out/{f}"] for f in names), [])
        vane(d, "sim-hwx", "--hwx", "/out/program.hwx", *args, "--out", f"/out/out{seed}.bin", lock=d.name.startswith("dncnn"))  # loads over five seconds wait for the lab lock
        CACHE.mkdir(exist_ok=True)
        shutil.copy(d / f"out{seed}.bin", hit)
    return hit.read_bytes()


def compiled(name):
    src = WORK / name / "model.onnx"
    hashes = []
    for turn in ("one", "two"):
        d = WORK / f"{name}-{turn}"
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        shutil.copy(src, d / "model.onnx")
        vane(d, "compile-onnx", "--target", "h17", "--model", "/out/model.onnx", "--out-dir", "/out", "--emit-sections")
        vane(d, "validate", "--hwx", "/out/program.hwx", "--check-tasks")
        hashes.append([sha(d / f) for f in ("program.hwx", *SECTIONS)])
    if hashes[0] != hashes[1]:
        sys.exit(f"{name}: two compiles differ")
    return WORK / f"{name}-one"


def halves(values):
    return struct.pack(f"<{len(values)}e", *values)


def pair(seed):
    a = [(1 if k % 2 == 0 else -1) * 2 * (k + 1) / 16 for k in range(128)]
    b = [(2 * ((k * 37 + seed * 3) % 23) - 21) / 16 for k in range(128)]
    return a, b


def main():
    OUT.mkdir(exist_ok=True)
    for name in ("add128", "sub128", "dncnn20"):
        d = compiled(name)
        manifest = json.loads((d / "manifest.json").read_text())
        surfaces = [[s["section_size"], 1 if s["direction"] == "input" else 2] for s in manifest["surfaces"]]
        dest = OUT / name
        shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir()
        for f in ("program.hwx", *SECTIONS):
            shutil.copy(d / f, dest / f)
        cases = []
        for seed in range(CASES[name]):
            if name == "dncnn20":
                rng = random.Random(seed + 1)
                inputs = [halves([rng.random() for _ in range(3 * 32 * 32)])]
            else:
                a, b = pair(seed)
                inputs = [halves(a), halves(b)]
            names = []
            for i, raw in enumerate(inputs):
                f = f"in{seed}_{i}.bin"
                (dest / f).write_bytes(raw)
                (d / f).write_bytes(raw)
                names.append(f)
            want = simulated(d, names, seed)
            if name != "dncnn20":
                exact = halves([x + y if name == "add128" else x - y for x, y in zip(a, b)])
                if exact != want:
                    sys.exit(f"{name}: simulator disagrees with arithmetic")
            (dest / f"out{seed}.bin").write_bytes(want)
            cases.append({"inputs": names, "expected": f"out{seed}.bin"})
        files = {p.name: sha(p) for p in sorted(dest.iterdir())}
        (dest / "program.json").write_text(json.dumps({
            "name": name, "tasks": manifest["task_count"], "surfaces": surfaces, "cases": cases, "sha256": files,
            "source": "Vane f5eba5db, Lean 4.35.0" + (", tests/models/dncnn20_fp16.onnx" if name == "dncnn20" else ""),
            "license": "MIT"}, indent=1) + "\n")
        outs = {files[f"out{s}.bin"] for s in range(CASES[name])}
        print(name, "tasks", manifest["task_count"], "surfaces", surfaces, "distinct outputs", len(outs), files["program.hwx"][:16])


if __name__ == "__main__":
    main()
