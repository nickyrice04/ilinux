"""Cross-check CPU validation via independent integer arithmetic.
Keep diagnostic failures. Do not use failed paths as performance results.
"""
from pathlib import Path
import sys, subprocess, os, json
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent.parent))
from gains.graphics import ports
from gains.graphics.ports import b, need

# The same eight seeds as pace.c. Mask after every 32-bit multiply.
def word(k):
    mask = (1 << 32) - 1
    seed = (0x7b627939 + 0x9e3779b9 * k) & mask
    total = 0
    for i in range(8192):
        x = (seed + i * 0x7f4a7c15) & mask
        for j in range(1, 33):
            x = ((x ^ (x >> 16)) * 0x7feb352d) & mask
            x = ((x ^ (x >> 15)) * 0x846ca68b + j) & mask
        total += x
    return total & mask


def command(label, config):
    if label == "qemu-avx":
        cmd = ports.sandbox("qemu", False)
        cmd[cmd.index(str(ports.BIN / "pace-x64-cpu"))] = str(ports.BIN / "pace-avx-cpu")
    else:
        cmd = ports.sandbox(label, False)
    if config:
        need(cmd[-2:] == ["/box64", "/pace"], "expected translator")
        for k, v in config.items():
            cmd[-2:-2] = ["--setenv", "BOX64_" + k, v]
    return [*cmd, "1", "1", "default", "0"]


def main():
    os.umask(0o077)
    tests = [
        ("arm", {}),
        ("box-sse", {}),
        ("box", {}),
        ("qemu-avx", {}),
        ("box-avx", {}),
        ("box-avx", {"PROFILE": "safest"}),
        ("box-avx", {"DYNAREC_BIGBLOCK": "0"}),
        ("box-avx", {"DYNAREC_NOHOSTEXT": "1"}),
        ("box-avx", {"AVX": "0"}),
        ("box-avx", {"DYNAREC": "0"}),
        ("box-avx", {}),
    ]
    expected = [word(k) for k in range(8)]
    info = ports.identity()
    cases = []
    for label, config in tests:
        cmd = command(label, config)
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=35, text=True)
        data = [json.loads(s) for s in r.stdout.splitlines() if s.startswith("{")]
        valid = r.returncode == 0 and len(data) == 3 and data[0]["type"] == "pace"
        got = data[0].get("cpu_checks", []) if data else []
        ok = bool(valid and not r.stderr and got == expected)
        if ok:
            ports.mixed.pace_report.validate(data)
        print(label, config, "rc", r.returncode, "correct", ok, "first", got[:1], r.stderr[:100], flush=True)
        cases.append(dict(label=label, env=config, path=cmd, result=r.returncode,
                         diagnostic=r.stderr[:240], checks=got, correct=ok))
    need(all(x["correct"] for x in cases[:4]), "reference failure")
    result = dict(inputs=info, python_checks=expected, attempts=cases)
    out = b.RUNS / "x86-correctness.json"
    if out.exists():
        need(b.read(out) == result, "translation result changed")
    else:
        b.write(out, result)
    if not all(v["correct"] for v in cases):
        print("Translation failed the acceptance test. Keep this build out of normal use.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
