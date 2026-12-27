#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render the accel/ane uapi comparison (build 58 vs upstream main) as Markdown.

Inputs are the gcc-compiled layout dumps written by abi_dump.py. Offline only.
Usage: python3 -I tools/abi_table.py evidence/abi/uapi-58.json evidence/abi/uapi-main.json
"""
import json
import sys


def load(path):
    with open(path) as f:
        return json.load(f)


def fields(s):
    return ", ".join(f"{n}@{o}" for n, (o, _) in sorted(s["fields"].items(), key=lambda kv: kv[1][0]))


def main(a_path, b_path):
    a, b = load(a_path), load(b_path)
    out = ["# accel/ane uapi: build 58 vs upstream main", ""]
    out.append(f"- build 58 header sha256 `{a['header']['sha256']}`")
    out.append(f"- main header sha256 `{b['header']['sha256']}`")
    out.append("- Layouts and numbers come from gcc compiling each real header on aarch64.")
    out += ["", "## Ioctls", "", "| ioctl | build 58 | main | status |", "|---|---|---|---|"]
    for name in sorted(set(a["ioctls"]) | set(b["ioctls"])):
        x, y = a["ioctls"].get(name), b["ioctls"].get(name)
        status = "same" if x == y else ("main only" if x is None else ("58 only" if y is None else "**size changed**"))
        fx = f"`{x:#010x}`" if x is not None else "-"
        fy = f"`{y:#010x}`" if y is not None else "-"
        out.append(f"| {name.removeprefix('DRM_IOCTL_ANE_')} | {fx} | {fy} | {status} |")
    out += ["", "## Structs", "", "| struct | 58 size | main size | change |", "|---|---|---|---|"]
    for name in sorted(set(a["structs"]) | set(b["structs"])):
        x, y = a["structs"].get(name), b["structs"].get(name)
        if x and y and x == y:
            change = "same"
        elif x and y:
            added = sorted(set(y["fields"]) - set(x["fields"]), key=lambda n: y["fields"][n][0])
            gone = sorted(set(x["fields"]) - set(y["fields"]))
            change = "; ".join(filter(None, [
                ("adds " + ", ".join(f"{n}@{y['fields'][n][0]}" for n in added)) if added else "",
                ("drops " + ", ".join(f"{n}@{x['fields'][n][0]}" for n in gone)) if gone else ""])) or "layout changed"
        else:
            change = "main only" if not x else "58 only"
        out.append(f"| {name} | {x['size'] if x else '-'} | {y['size'] if y else '-'} | {change} |")
    out += ["", "## Macros that differ", "", "| macro | build 58 | main |", "|---|---|---|"]
    for name in sorted(set(a["macros"]) | set(b["macros"])):
        x, y = a["macros"].get(name), b["macros"].get(name)
        if x != y:
            out.append(f"| {name} | {x if x is not None else '-'} | {y if y is not None else '-'} |")
    out += ["", "## Build 58 field offsets", "", "| struct | size | fields (name@offset) |", "|---|---|---|"]
    for name in sorted(a["structs"]):
        out.append(f"| {name} | {a['structs'][name]['size']} | {fields(a['structs'][name])} |")
    print("\n".join(out))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
