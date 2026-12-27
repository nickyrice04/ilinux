#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Dump the binary layout of an ane_accel.h uapi header: every struct's size and
field offsets, every DRM_IOCTL_ANE_* number and every DRM_ANE_* integer macro.

The header is parsed for struct names and field names only; all numbers come
from gcc compiling a generated program against the real header. The program
prints JSON and touches no device.

  python3 -I -B abi_dump.py HEADER OUT.json
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

header = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2])
src = header.read_text()
body = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
structs = {}
for name, fields in re.findall(r"struct\s+(drm_ane_\w+)\s*\{(.*?)\};", body, flags=re.S):
    names = []
    for line in fields.split(";"):
        line = line.strip()
        if not line:
            continue
        m = re.match(r"(?:const\s+)?(?:struct\s+)?[\w]+\s+(\w+)\s*(\[[^\]]+\])?$", line)
        if not m:
            raise SystemExit(f"unparsed field in {name}: {line!r}")
        names.append((m.group(1), m.group(2) or ""))
    structs[name] = names
ioctls = sorted(set(re.findall(r"#define\s+(DRM_IOCTL_ANE_\w+)", body)))
macros = []
for name, value in re.findall(r"#define\s+(DRM_ANE_\w+)\s+(.+)", body):
    if "(" in name or name.endswith("_H__"):
        continue
    macros.append(name)

lines = ['#include <stdio.h>', '#include <stddef.h>', '#include <stdint.h>',
         f'#include "{header.name}"', 'int main(void){', 'printf("{\\"structs\\":{");']
for i, (s, fields) in enumerate(structs.items()):
    sep = "" if i == 0 else ","
    lines.append('printf("' + sep + '\\"' + s + '\\":{\\"size\\":%zu,\\"align\\":%zu,\\"fields\\":{", sizeof(struct ' + s + '), _Alignof(struct ' + s + '));')
    for j, (f, arr) in enumerate(fields):
        sep = "" if j == 0 else ","
        lines.append(f'printf("{sep}\\"{f}{arr}\\":[%zu,%zu]", offsetof(struct {s}, {f}), sizeof(((struct {s}*)0)->{f}));')
    lines.append('printf("}}");')
lines.append('printf("},\\"ioctls\\":{");')
for i, n in enumerate(ioctls):
    sep = "" if i == 0 else ","
    lines.append(f'printf("{sep}\\"{n}\\":%lu", (unsigned long)({n}));')
lines.append('printf("},\\"macros\\":{");')
for i, n in enumerate(macros):
    sep = "" if i == 0 else ","
    lines.append(f'printf("{sep}\\"{n}\\":%lld", (long long)({n}));')
lines.append('printf("}}\\n"); return 0; }')

with tempfile.TemporaryDirectory() as d:
    c = Path(d) / "abi.c"
    c.write_text("\n".join(lines) + "\n")
    exe = Path(d) / "abi"
    subprocess.run(["gcc", "-std=gnu11", "-Wall", "-Werror", "-I", str(header.parent), "-I", "/usr/include/drm",
                    "-o", str(exe), str(c)], check=True)
    res = subprocess.run([str(exe)], check=True, capture_output=True, text=True)
data = json.loads(res.stdout)
data["header"] = {"path": str(header), "sha256": __import__("hashlib").sha256(header.read_bytes()).hexdigest()}
out.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
print(f"{out}: {len(data['structs'])} structs, {len(data['ioctls'])} ioctls, {len(data['macros'])} macros")
