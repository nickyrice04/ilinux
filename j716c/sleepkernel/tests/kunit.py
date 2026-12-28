#!/usr/bin/env python3
"""Aurora's own kernel unit tests for the parts eye1 changes, in virtual machines. No Apple hardware involved.
Three runners in parallel, low priority, build folders in RAM. Results: tests/results/kunit.txt, full logs beside it."""
import importlib.util, os, re, shutil, subprocess as sp, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
N = Path(__file__).resolve().parents[1]; SUMMIT = N.parents[1]; SRC = N / "src"; W = Path("/tmp/eye1-kunit"); OUT = N / "tests/results/kunit"
SUITES = sys.argv[1:] or ["aurora", "isp", "apple-sleep", "apple-pmp", "apple-pmp-start", "apple-pmp-misc", "rtkit", "centauri-t6050", "hci-bcm4377"]
text = (N / "build.py").read_text(); assert text.rstrip().endswith("\nmain()"); b = {"__file__": str(N / "build.py"), "__name__": "build"}; exec(compile(text.rstrip()[:-6], "build.py", "exec"), b)
s = importlib.util.spec_from_file_location("ak", SRC / "scripts/ci/apple-kunit.py"); ak = importlib.util.module_from_spec(s); sys.dont_write_bytecode = True; s.loader.exec_module(ak)
b["source"](); e = b["tools"](); W.mkdir(exist_ok=True); (W / "bin").mkdir(exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
q = W / "bin/qemu-system-aarch64"; q.write_text(f'#!/bin/sh\nLD_LIBRARY_PATH={SUMMIT}/toolchain/root/usr/lib exec {SUMMIT}/sleep/build/qemu-src/build/qemu-system-aarch64 "$@"\n'); q.chmod(0o755)
e["PATH"] = f"{W}/bin:" + e["PATH"]; e["PYTHONDONTWRITEBYTECODE"] = "1"
def one(n):
    _, cfg, _, _, extra = ak.BY_NAME[n]; opts = [a for a in extra if a.startswith("--")]; d = W / n; shutil.rmtree(d, ignore_errors=True); d.mkdir()
    cmd = ["nice", "-n", "17", "/usr/bin/python3", "tools/testing/kunit/kunit.py", "run", "--arch=arm64", "--make_options", "LLVM=1", "--make_options", f"BINDGEN={b['TOOLS']}/pkg58/bindgen-kernel.py", f"--build_dir={d}", f"--kunitconfig={cfg}",
           "--jobs=6", *([] if any(a.startswith("--timeout") for a in opts) else ["--timeout=300"]), *opts, *[a for a in extra if not a.startswith("--")]]
    t = time.monotonic(); r = sp.run(cmd, cwd=SRC, env=e, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.STDOUT, text=True, errors="replace"); (OUT / f"{n}.log").write_text(r.stdout)
    m = re.findall(r"Testing complete\..*", r.stdout); line = f"{'ok  ' if r.returncode == 0 else 'FAIL'} {n:18} {time.monotonic() - t:4.0f} s  {m[-1] if m else r.stdout.strip().splitlines()[-1][:150] if r.stdout.strip() else 'no output'}"
    print(line, flush=True); shutil.rmtree(d, ignore_errors=True); return line
with ThreadPoolExecutor(3) as x: rows = list(x.map(one, SUITES))
(OUT.parent / "kunit.txt").write_text(time.strftime("%F %T") + "\n" + "\n".join(rows) + "\n"); b["source"](); sys.exit(any(r.startswith("FAIL") for r in rows))
