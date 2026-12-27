#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Cross-check host runtimes against the compiled accel/ane uapi layouts.

Inputs (all produced offline):
  evidence/abi/uapi-58.json    gcc layout of build 58's ane_accel.h (84734bd09c79)
  evidence/abi/uapi-main.json  gcc layout of aurora-silicon/linux main's ane_accel.h
  evidence/abi/vane-go.json    the vane Go runtime's own layouts (cmd/abidump)
  upstream/linux-58/tools/testing/selftests/drivers/ane/{ane-run,h16-run}.py
                               the kernel's ABI 3 selftests (struct formats parsed)

Writes evidence/abi/crosscheck.json and exits 1 on any mismatch.
"""
import json
import re
import struct
import sys
from pathlib import Path

A = Path(__file__).resolve().parent.parent
EV = A / "evidence/abi"
c58 = json.loads((EV / "uapi-58.json").read_text())
cmain = json.loads((EV / "uapi-main.json").read_text())
go = json.loads((EV / "vane-go.json").read_text())
problems, rows = [], []


def c_fields(layout, name):
    s = layout["structs"][name]
    return s["size"], sorted(((o, n) for o, n in s["fields"].values()))


def go_fields(name):
    s = go["structs"][name]
    return s["size"], sorted(((f["offset"], f["size"]) for f in s["fields"]))


def compare(label, ref, got):
    ok = ref == got
    rows.append({"check": label, "ok": ok, "reference": ref, "runtime": got})
    if not ok:
        problems.append(label)


# vane Go base path: must equal build 58 exactly.
for goname, cname in (("GetCapsArgs", "drm_ane_get_caps"), ("H16Section", "drm_ane_h16_section"),
                      ("H16LoadArgs", "drm_ane_h16_load"), ("H16Buffer", "drm_ane_h16_buffer"),
                      ("H16ExecArgs", "drm_ane_h16_exec")):
    compare(f"vane {goname} == build58 {cname}", c_fields(c58, cname), go_fields(goname))
# vane Go extended path: must equal main (used only when the kernel advertises it).
for goname, cname in (("GetCapsExtArgs", "drm_ane_get_caps"), ("H16LoadExtArgs", "drm_ane_h16_load"),
                      ("H16ExecSyncArgs", "drm_ane_h16_exec_sync"),
                      ("H16SurfaceCreateArgs", "drm_ane_h16_surface_create")):
    compare(f"vane {goname} == main {cname}", c_fields(cmain, cname), go_fields(goname))
for goname, cname, ref in (("IoctlGetCaps", "DRM_IOCTL_ANE_GET_CAPS", c58), ("IoctlH16Load", "DRM_IOCTL_ANE_H16_LOAD", c58),
                           ("IoctlH16Exec", "DRM_IOCTL_ANE_H16_EXEC", c58),
                           ("IoctlGetCapsExt", "DRM_IOCTL_ANE_GET_CAPS", cmain),
                           ("IoctlH16LoadExt", "DRM_IOCTL_ANE_H16_LOAD", cmain),
                           ("IoctlH16ExecSync", "DRM_IOCTL_ANE_H16_EXEC_SYNC", cmain),
                           ("IoctlH16SurfaceCreate", "DRM_IOCTL_ANE_H16_SURFACE_CREATE", cmain)):
    compare(f"vane {goname} == {'58' if ref is c58 else 'main'} {cname}", hex(ref["ioctls"][cname]), hex(go["ioctls"][goname]))
compare("vane mmap offset of surface 0 == DRM_ANE_H16_MMAP_OFFSET(0)", 1 << 32, go["mmap_offset_surface0"])
compare("vane MaxSurfaces == build58 DRM_ANE_H16_SURFACES", c58["macros"]["DRM_ANE_H16_SURFACES"], go["max_surfaces"])

# Kernel selftests at 84734bd09c79: struct formats must reproduce the build 58 layout.
CHARS = {8: "Q", 4: "I", 2: "H", 1: "B"}


def expand(fmt):
    """'<4Q2I' -> '<QQQQII': compare type sequences, not spellings."""
    return fmt[0] + "".join(c * int(n or 1) for n, c in re.findall(r"(\d*)([A-Za-z])", fmt[1:]))


def c_format(layout, name):
    s = layout["structs"][name]
    out = "<"
    for key, (off, size) in sorted(s["fields"].items(), key=lambda kv: kv[1][0]):
        m = re.search(r"\[(\w+)\]$", key)
        if m:
            n = layout["macros"].get(m.group(1)) or int(m.group(1))
            out += f"{n}{CHARS[size // n]}"
        else:
            out += CHARS[size]
    assert struct.calcsize(out) == s["size"], (name, out)
    return out


for test in ("ane-run.py", "h16-run.py"):
    src = (A / "upstream/linux-58/tools/testing/selftests/drivers/ane" / test).read_text()
    fmts = dict(re.findall(r'^(\w+) = struct\.Struct\("([^"]+)"\)', src, flags=re.M))
    for py, cname in (("GET_CAPS", "drm_ane_get_caps"), ("SECTION", "drm_ane_h16_section"),
                      ("LOAD", "drm_ane_h16_load"), ("BUFFER", "drm_ane_h16_buffer"), ("EXEC", "drm_ane_h16_exec")):
        norm = fmts[py].replace("i", "I").replace("q", "Q")
        compare(f"selftest {test} {py} == build58 {cname}", expand(c_format(c58, cname)), expand(norm))
    base = int(re.search(r"DRM_COMMAND_BASE = (0x[0-9a-f]+)", src).group(1), 16)
    for py, (d, nr, fmt), cname in ((("IOCTL_GET_CAPS"), (3, 0x00, "GET_CAPS"), "DRM_IOCTL_ANE_GET_CAPS"),
                                    (("IOCTL_H16_LOAD"), (3, 0x07, "LOAD"), "DRM_IOCTL_ANE_H16_LOAD"),
                                    (("IOCTL_H16_EXEC"), (1, 0x08, "EXEC"), "DRM_IOCTL_ANE_H16_EXEC")):
        m = re.search(rf"^{py} = ioc\((\d), (0x[0-9a-f]+), (\w+)\.size\)", src, flags=re.M)
        got = (int(m.group(1)) << 30) | (struct.calcsize(fmts[m.group(3)]) << 16) | (ord("d") << 8) | (base + int(m.group(2), 16))
        compare(f"selftest {test} {py} == build58 {cname}", hex(c58["ioctls"][cname]), hex(got))

# Forward-compatibility hazards: main fields that occupy build 58 'pad' words.
hazards = []
for name in sorted(set(c58["structs"]) & set(cmain["structs"])):
    pads = {o: k for k, (o, n) in c58["structs"][name]["fields"].items() if k.startswith("pad")}
    for k, (o, n) in cmain["structs"][name]["fields"].items():
        if o in pads and not k.startswith("pad"):
            hazards.append({"struct": name, "offset": o, "build58_field": pads[o], "main_field": k,
                            "rule": "must be zero on build 58: its handler rejects a nonzero pad with -EINVAL"})
    if cmain["structs"][name]["size"] != c58["structs"][name]["size"]:
        hazards.append({"struct": name, "build58_size": c58["structs"][name]["size"],
                        "main_size": cmain["structs"][name]["size"],
                        "rule": "the ioctl number encodes the size; DRM core accepts either size and zero-fills"})
report = {"ok": not problems, "problems": problems, "checks": rows, "forward_compat": hazards,
          "inputs": {"uapi58": c58["header"], "uapimain": cmain["header"]}}
(EV / "crosscheck.json").write_text(json.dumps(report, indent=1) + "\n")
print(f"{len(rows) - len(problems)}/{len(rows)} checks pass; {len(hazards)} forward-compatibility notes")
for p in problems:
    print("MISMATCH:", p)
sys.exit(0 if not problems else 1)
