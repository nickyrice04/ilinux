#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Job 112, in the guest, as root: ilinux-speaker-voicing's mechanism on speakerguardd's real generator.

Runs in the kit v9 root. The Mac's armed graph and self-check records are not here, so `apply`
itself does not run; its pieces do, on the real files:
1. The vendor's gen.py is the pinned one, and makes this Mac's speaker graph from the preflight's
   private wiring record (as job 106 does).
2. The wrapped generator (tool.wrapped) bound read-only over gen.py with a real mount: the same call
   then gives exactly make_voicing_profile's stage A of the vendor graph, with the protect stage the
   vendor's; the WirePlumber file is unchanged; a graph with no voicing stage fails the generator
   (fails closed); the bound file cannot be written.
3. tool.unbind: the vendor's output is back.
"""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

W = Path("/tmp/vb")
OUT = W / "out"
LIBEXEC = "/usr/lib/speakerguardd-v2"
results = {"checks": []}


def check(name, ok, detail):
    results["checks"].append({"name": name, "result": "pass" if ok else "FAIL", "detail": detail})
    print(("pass  " if ok else "FAIL  ") + name + ": " + detail, flush=True)
    return ok


def load(path, name):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


GENERATE = r'''
import json, sys
sys.path.insert(0, "/usr/lib/speakerguardd-v2")
import gen
d = json.load(open(sys.argv[1]))
w, c = d["wiring"], dict(d["machine"], aid=d["wiring"]["aid"])
kind = sys.argv[2]
if kind == "wireplumber":
    sys.stdout.write(gen.wireplumber_conf("j716", c, "job 112", voicing_pre=True))
else:
    sys.stdout.write(gen.pipewire_conf("j716", c, (w["unit_channels"], w["sense_ports"], w["hash"]), "job 112",
                                       voicing_pre=(kind == "voicing")))
'''


def generate(kind):
    """A fresh process imports gen from LIBEXEC, as speakerguardd-selfcheck does."""
    return subprocess.run(["/usr/bin/python3", "-I", "-c", GENERATE, str(W / "wiring.json"), kind],
                          capture_output=True, text=True, timeout=60)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tool = load(W / "ilinux-speaker-voicing", "ilinux_speaker_voicing")
    mvp = load(W / "make_voicing_profile.py", "mvp_job112")
    system = tool.System()
    system.profile = W / "make_voicing_profile.py"
    try:
        vendor_bytes = system.vendor.read_bytes()
        check("the vendor's generator is the pinned one", tool.digest(vendor_bytes) == tool.VENDOR_SHA256,
              tool.digest(vendor_bytes)[:16])
        check("the profile tool is the pinned one", tool.digest(system.profile.read_bytes()) == tool.PROFILE_SHA256,
              tool.digest(system.profile.read_bytes())[:16])
        vendor = generate("voicing")
        vendor_wp = generate("wireplumber")
        ok = vendor.returncode == 0 and "voicing-pre" in vendor.stdout
        check("the vendor generator makes this Mac's graph with a voicing stage", ok,
              f"{len(vendor.stdout)} bytes; {vendor.stderr.strip()[-200:]}")
        (OUT / "vendor-sgv2-j716.conf").write_text(vendor.stdout)

        # 2. the wrapped generator, bound read-only, as apply does it
        system.run_dir.mkdir(mode=0o755, parents=True, exist_ok=True)
        copy = system.run_dir / "make_voicing_profile.py"
        shutil.copyfile(system.profile, copy)
        (system.run_dir / "gen.py").write_text(tool.wrapped(vendor_bytes.decode(), "A", copy))
        for command in (("mount", "--bind", str(system.run_dir / "gen.py"), str(system.vendor)),
                        ("mount", "-o", "remount,bind,ro", str(system.vendor))):
            done = system.run(*command)
            check(" ".join(command[:3]), done.returncode == 0, done.stderr.strip() or "ok")
        check("tool.bound sees the bind", tool.bound(system), "mountinfo names the generator")
        try:
            with open(system.vendor, "a") as handle:
                handle.write("# no\n")
            check("the bound generator is read-only", False, "a write succeeded")
        except OSError as error:
            check("the bound generator is read-only", True, error.strerror or str(error))
        capped = generate("voicing")
        expected = mvp.profile(vendor.stdout, "A")
        check("the bound generator gives stage A of the vendor graph", capped.returncode == 0 and capped.stdout == expected,
              f"{len(capped.stdout)} bytes, tag {tool.tag(capped.stdout)!r:.60}; {capped.stderr.strip()[-200:]}")
        check("its protect stage is the vendor's", tool.same_protect(mvp, vendor.stdout, capped.stdout),
              "outside the voicing module, only the profile's comment lines are new")
        (OUT / "capped-sgv2-j716.conf").write_text(capped.stdout)
        wp = generate("wireplumber")
        check("the WirePlumber file is unchanged", wp.returncode == 0 and wp.stdout == vendor_wp.stdout,
              f"{len(wp.stdout)} bytes")
        closed = generate("no-voicing")
        check("a graph with no voicing stage fails the generator (fails closed)",
              closed.returncode != 0 and "Refused" in closed.stderr, closed.stderr.strip().splitlines()[-1][-160:]
              if closed.stderr.strip() else f"exit {closed.returncode}")

        # 3. back to the vendor's
        tool.unbind(system)
        check("tool.unbind removes the bind", not tool.bound(system), "mountinfo")
        again = generate("voicing")
        check("the vendor's output is back", again.returncode == 0 and again.stdout == vendor.stdout,
              f"{len(again.stdout)} bytes")
        status = subprocess.run(["/usr/bin/python3", "-I", "-B", str(W / "ilinux-speaker-voicing"), "status"],
                                capture_output=True, text=True, timeout=60)
        check("status runs", status.returncode == 0, status.stdout.strip().replace("\n", "; ")[:200])
    except Exception as error:  # noqa: BLE001 - every failure must land in the report
        check("the check ran to the end", False, f"{type(error).__name__}: {error}")
    finally:
        if tool.bound(system):
            system.run("umount", str(system.vendor))
    (OUT / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    failed = [c for c in results["checks"] if c["result"] != "pass"]
    print(f"{len(results['checks']) - len(failed)} of {len(results['checks'])} checks passed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
