#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for the stable readiness CLI: check / baseline / drift on fixture trees.

  python3 -I -B devices/test_drift.py WORKDIR

Builds synthetic roots with test_readiness.build plus kernel release, module
files, /chosen firmware properties (and planted secrets that must never reach a
baseline), runs readiness.py as a subprocess and checks outputs and exit codes.
"""
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE / "readiness.py"
spec = importlib.util.spec_from_file_location("test_readiness", HERE / "test_readiness.py")
tr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tr)

REL = "7.3.0-1-58-ARCH"
SECRETS = {"apfs-preboot-uuid": "PLANTED-0b1c2d3e-4f50-6172-8394-a5b6c7d8e9f0",
           "asahi,efi-system-partition": "PLANTED-ESP-UUID-1234",
           "bootargs": "root=PARTUUID=PLANTED-ROOT-UUID quiet",
           "kaslr-seed": "PLANTED-KASLR-SEED",
           "asahi,speaker-id": "PLANTED-SPEAKER-7",
           "asahi,kblang-code": "PLANTED-KBLANG"}
FW = {"asahi,os-fw-version": "27.2", "asahi,system-fw-version": "27.2", "asahi,iboot1-version": "mBoot-20457.41.3",
      "asahi,iboot2-version": "mBoot-20457.41.3", "asahi,m1n1-stage1-version": "1.0.0b19",
      "asahi,m1n1-stage2-version": "1.0.0b20", "aurora,ave-text-crc32": "d33ed3b4"}
MODULES = {"apple_isp": "kernel/drivers/media/platform/apple/isp/apple-isp.ko",
           "apple_ave": "kernel/drivers/media/platform/apple/ave/apple-ave.ko",
           "ane_h16_load": "kernel/drivers/accel/ane/ane_h16_load.ko",
           "dwc3_apple": "kernel/drivers/usb/dwc3/dwc3-apple.ko"}


def make(root, release=REL, fw=None, mod_salt="", setfile_data=b"setfile-v1", **kw):
    tr.build(root, **kw)
    tr.w(root, "proc/sys/kernel/osrelease", release + "\n")
    for k, v in {**FW, **(fw or {}), **SECRETS}.items():
        tr.w(root, f"sys/firmware/devicetree/base/chosen/{k}", v + "\0")
    dep = []
    for name, path in MODULES.items():
        tr.w(root, f"lib/modules/{release}/{path}", f"module {name} {release} {mod_salt}")
        dep.append(f"{path}:")
        if not (name == "apple_isp" and kw.get("nodes") is not None and
                not any(n[2] == "apple-isp" for n in kw["nodes"])):
            (root / f"sys/module/{name}").mkdir(parents=True, exist_ok=True)
    tr.w(root, f"lib/modules/{release}/modules.dep", "\n".join(dep) + "\n")
    tr.w(root, f"lib/modules/{release}/modules.builtin", "kernel/drivers/usb/dwc3/dwc3.ko\n")
    if kw.get("setfile", "lib/firmware/apple") is not None:
        (root / kw.get("setfile", "lib/firmware/apple") / "isp_2224_01XX.dat").write_bytes(setfile_data)
    return root


def run(*args):
    p = subprocess.run([sys.executable, "-I", "-B", str(TOOL), *map(str, args)],
                       capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout


def expect(cond, detail):
    if not cond:
        raise AssertionError(detail)


def main(workdir):
    work = Path(workdir).resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    base_root = make(work / "base")
    bl = work / "baseline.json"
    results = []

    def case(name, fn):
        try:
            fn()
            results.append((name, True, ""))
        except AssertionError as e:
            results.append((name, False, str(e)))

    def t_baseline():
        code, out = run("baseline", "--root", base_root, "--out", bl)
        expect(code == 0 and bl.exists(), f"{code} {out}")
        b = json.loads(bl.read_text())
        expect(b["schema"] == "device-readiness-baseline/1" and b["kernel"]["release"] == REL, b.get("schema"))
        expect(b["firmware"] == FW, b["firmware"])
        expect(b["kernel"]["modules"]["dwc3"]["sha256"] == "builtin", b["kernel"]["modules"].get("dwc3"))
        expect(len(b["kernel"]["modules"]) == 5 and all(v["sha256"] for v in b["kernel"]["modules"].values()),
               b["kernel"]["modules"])
        text = bl.read_text()
        leaked = [s for s in list(SECRETS.values()) + list(tr.PLANTED) if s in text]
        expect(not leaked, f"baseline leaked {leaked}")

    def t_no_drift():
        code, out = run("drift", "--root", base_root, "--baseline", bl)
        d = json.loads(out)
        expect(code == 0 and d["drift"] is False and d["schema"] == "device-readiness-drift/1", out[:300])

    def drift_on(name, want_areas, **kw):
        root = make(work / name, **kw)
        code, out = run("drift", "--root", root, "--baseline", bl)
        d = json.loads(out)
        expect(code == 1 and d["drift"] and d["areas"] == want_areas, f"{code} {d.get('areas')}")
        leaked = [s for s in list(SECRETS.values()) + list(tr.PLANTED) if s in out]
        expect(not leaked, f"drift output leaked {leaked}")
        return d

    def t_firmware():
        d = drift_on("fw-update", ["firmware"], fw={"asahi,system-fw-version": "27.3", "asahi,os-fw-version": "27.3"})
        keys = {c["key"]: (c["before"], c["after"]) for c in d["changes"]}
        expect(keys == {"firmware/asahi,os-fw-version": ("27.2", "27.3"),
                        "firmware/asahi,system-fw-version": ("27.2", "27.3")}, keys)
        expect(any("pin firmware" in h for h in d["hints"]), d["hints"])

    def t_kernel():
        d = drift_on("kernel-update", ["kernel"], release="7.3.0-1-71-ARCH", mod_salt="b71")
        expect(any(c["key"] == "kernel/release" for c in d["changes"]), d["changes"][:2])

    def t_module_rebuilt():
        drift_on("module-rebuilt", ["kernel"], mod_salt="rebuilt")

    def t_setfile():
        d = drift_on("setfile-changed", ["camera"], setfile_data=b"setfile-v2")
        expect([c["key"] for c in d["changes"]] == ["camera/setfiles/isp_2224_01XX.dat"], d["changes"])

    def t_renumbered():
        nodes = tr.renumber(tr.LIVE, [0] + list(range(20, 27)), [x[1] for x in tr.LIVE])
        drift_on("renumbered", ["camera"], nodes=nodes)

    def t_isp_missing():
        d = drift_on("isp-missing", ["camera", "issues", "kernel"], nodes=tr.LIVE[1:])
        expect(any(c["key"] == "issues" and "isp_driver_missing" in c["after"] for c in d["changes"]), d["changes"])

    def t_refuse_overwrite():
        code, out = run("baseline", "--root", base_root, "--out", bl)
        expect(code == 3 and "exists" in out, f"{code} {out}")
        code, out = run("baseline", "--root", base_root, "--out", bl, "--force")
        expect(code == 0, f"{code} {out}")

    def t_bad_baseline():
        bad = work / "bad.json"
        bad.write_text('{"schema": "something-else/1"}')
        code, _ = run("drift", "--root", base_root, "--baseline", bad)
        expect(code == 2, f"wrong schema gave {code}")
        bad.write_text("not json")
        code, _ = run("drift", "--root", base_root, "--baseline", bad)
        expect(code == 2, f"invalid json gave {code}")
        code, _ = run("drift", "--root", base_root, "--baseline", work / "missing.json")
        expect(code == 2, f"missing file gave {code}")

    def t_non_apple():
        root = make(work / "non-apple")
        tr.w(root, "sys/firmware/devicetree/base/compatible", "qcom,x1e80100\0")
        code, out = run("baseline", "--root", root, "--out", work / "x.json")
        expect(code == 2 and not (work / "x.json").exists(), f"{code} {out}")

    def t_legacy_and_check():
        c1, o1 = run("--root", base_root)
        c2, o2 = run("check", "--root", base_root)
        expect(c1 == c2 == 0 and o1 == o2 and json.loads(o1)["schema"] == "device-readiness/1", f"{c1} {c2}")
        code, out = run("--version")
        expect(code == 0 and out.strip() == "readiness.py 0.1.0", out)

    for name, fn in [("baseline written, firmware allowlist only, no secrets", t_baseline),
                     ("same tree: no drift (exit 0)", t_no_drift),
                     ("firmware 27.2 -> 27.3: firmware drift (exit 1)", t_firmware),
                     ("kernel 58 -> 71: kernel drift", t_kernel),
                     ("module file rebuilt: kernel drift", t_module_rebuilt),
                     ("camera setfile replaced: camera drift", t_setfile),
                     ("video nodes renumbered: camera drift", t_renumbered),
                     ("ISP driver gone: camera, issues and module drift", t_isp_missing),
                     ("baseline refuses to overwrite (exit 3) unless --force", t_refuse_overwrite),
                     ("unusable baseline: exit 2", t_bad_baseline),
                     ("non-Apple tree: exit 2, nothing written", t_non_apple),
                     ("legacy invocation == check, schema and --version", t_legacy_and_check)]:
        case(name, fn)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  [{detail}]"))
    failed = sum(not ok for _, ok, _ in results)
    print(f"{len(results) - failed}/{len(results)} pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
