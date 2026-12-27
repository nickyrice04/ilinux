#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Rebuild the kernel's pinned ANE program fixtures from their C headers and check
the host-side LOAD section builder against them, offline.

For each fixture header in drivers/accel/ane (build 58, 84734bd09c79) this
  1. reconstructs the HWX image from its sparse runs (and checks the pinned
     SHA-256 where the header carries one),
  2. reconstructs the four expected LOAD sections,
  3. runs the kernel selftest section builder (h16-sections.py) on the HWX in
     a child Python (-I -B), and
  4. compares the builder output with the pinned sections byte for byte.
No device is involved.

  python3 -I -B fixtures.py LINUX_TREE OUT_DIR
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

tree = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
drv = tree / "drivers/accel/ane"
builder = tree / "tools/testing/selftests/drivers/ane/h16-sections.py"
FIXTURES = {
    # header, prefix, sha256 array name (or None)
    "h16g-add128": ("ane_h16_add128_fixture.h", "add128", "add128_hwx_sha256"),
    "h17-mobilenet-skeleton": ("ane_h17_mobilenet_fixture.h", "mobilenet", None),
}
SECTIONS = (("generic", "generic.bin"), ("operation", "operation.bin"),
            ("procedure", "procedure.bin"), ("properties", "text-properties.bin"))


def runs(src, name):
    m = re.search(r"static const struct ane_h16_sparse_run %s\[\] = \{(.*?)\n\};" % re.escape(name), src, re.S)
    if not m:
        raise SystemExit(f"missing {name}")
    items = re.findall(r"\{\s*(0x[0-9a-f]+|\d+),\s*(\d+),\s*\(const u8\[\]\)\{(.*?)\}\s*\}", m.group(1), re.S)
    res = []
    for off, length, body in items:
        data = bytes(int(x, 16) for x in re.findall(r"0x[0-9a-f]{2}", body))
        if len(data) != int(length):
            raise SystemExit(f"{name}: run at {off} has {len(data)} bytes, header says {length}")
        res.append((int(off, 0), data))
    return res


def define(src, name):
    return int(re.search(r"#define %s\s+(0x[0-9a-fA-F]+|\d+)" % name, src).group(1), 0)


def image(size, rs):
    b = bytearray(size)
    for off, data in rs:
        if off + len(data) > size:
            raise SystemExit("run past the end")
        b[off:off + len(data)] = data
    return bytes(b)


report = {"tree": str(tree), "builder_sha256": hashlib.sha256(builder.read_bytes()).hexdigest(), "fixtures": {}}
ok_all = True
for key, (hdr, prefix, sha_name) in FIXTURES.items():
    src = (drv / hdr).read_text()
    if prefix != "add128":  # the mobilenet header includes add128's struct definition only
        pass
    up = prefix.upper()
    hwx = image(define(src, f"{up}_HWX_SIZE"), runs(src, f"{prefix}_hwx_runs"))
    entry = {"hwx_size": len(hwx), "hwx_sha256": hashlib.sha256(hwx).hexdigest(),
             "magic": hex(int.from_bytes(hwx[:4], "little")), "cpusubtype": int.from_bytes(hwx[8:12], "little")}
    if sha_name:
        pinned = bytes(int(x, 16) for x in re.findall(
            r"0x[0-9a-f]{2}", re.search(r"%s\[\] = \{(.*?)\};" % sha_name, src, re.S).group(1)))
        entry["pinned_sha256"] = pinned.hex()
        entry["hwx_matches_pin"] = pinned.hex() == entry["hwx_sha256"]
        ok_all &= entry["hwx_matches_pin"]
    d = out / key
    (d / "expected").mkdir(parents=True, exist_ok=True)
    (d / "built").mkdir(parents=True, exist_ok=True)
    (d / "program.hwx").write_bytes(hwx)
    for sec, fname in SECTIONS:
        exp = image(define(src, f"{up}_{'PROPERTIES' if sec == 'properties' else sec.upper()}_SIZE"),
                    runs(src, f"{prefix}_{sec}_runs"))
        (d / "expected" / fname).write_bytes(exp)
    res = subprocess.run([sys.executable, "-I", "-B", str(builder), "--hwx", str(d / "program.hwx"),
                          "--out-dir", str(d / "built")], capture_output=True, text=True, timeout=120)
    entry["builder_rc"] = res.returncode
    entry["builder_stderr"] = res.stderr[-2000:]
    cmp = {}
    for sec, fname in SECTIONS:
        e, b = d / "expected" / fname, d / "built" / fname
        cmp[fname] = {"expected_size": e.stat().st_size,
                      "built_size": b.stat().st_size if b.exists() else None,
                      "identical": b.exists() and e.read_bytes() == b.read_bytes(),
                      "sha256": hashlib.sha256(e.read_bytes()).hexdigest()}
        ok_all &= cmp[fname]["identical"]
    entry["sections"] = cmp
    report["fixtures"][key] = entry
report["ok"] = bool(ok_all)
(out / "fixtures-report.json").write_text(json.dumps(report, indent=1) + "\n")
for k, e in report["fixtures"].items():
    print(k, "hwx", e["hwx_size"], "subtype", e["cpusubtype"], "pin", e.get("hwx_matches_pin"),
          "sections", {f: v["identical"] for f, v in e["sections"].items()}, "rc", e["builder_rc"])
sys.exit(0 if ok_all else 1)
