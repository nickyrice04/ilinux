#!/usr/bin/env python3
"""This Mac's device tree in two builds, node by node. References are compared by the node they point to. dtdiff.py A.dtb B.dtb"""
import struct, sys
def load(p):
    d = open(p, "rb").read(); _, _, so, to = struct.unpack(">4I", d[:16]); o, path, t = so, [], {}
    while True:
        tok, = struct.unpack(">I", d[o:o+4]); o += 4
        if tok == 1: e = d.index(b"\0", o); path.append(d[o:e].decode()); o = (e + 4) & ~3; t["/".join(path) or "/"] = {}
        elif tok == 2: path.pop()
        elif tok == 3: n, s = struct.unpack(">2I", d[o:o+8]); e = d.index(b"\0", to + s); t["/".join(path) or "/"][d[to+s:e].decode()] = d[o+8:o+8+n]; o = (o + 8 + n + 3) & ~3
        elif tok == 9: break
    ph = {v["phandle"]: k for k, v in t.items() if "phandle" in v}
    def val(b):
        if len(b) % 4 == 0 and b: return tuple(ph.get(b[i:i+4], b[i:i+4].hex()) if int.from_bytes(b[i:i+4], "big") > 0x20 else b[i:i+4].hex() for i in range(0, len(b), 4))
        return b
    raw = {k: {n: v for n, v in x.items() if n != "phandle"} for k, x in t.items()}
    return raw, {k: {n: val(v) for n, v in x.items()} for k, x in raw.items()}
def show(v): s = v.rstrip(b"\0"); return repr(s.replace(b"\0", b" | ").decode()) if s and all(32 <= c < 127 or c == 0 for c in s) else "<" + v.hex(" ", 4)[:120] + ">" if v else "(set)"
(ra, a), (rb, b) = load(sys.argv[1]), load(sys.argv[2]); n = 0
for k in sorted(set(a) | set(b)):
    if k not in a: print("new node ", k, {x: show(v)[:60] for x, v in rb[k].items()}); n += 1; continue
    if k not in b: print("gone node", k); n += 1; continue
    for x in sorted(set(a[k]) | set(b[k])):
        if a[k].get(x) != b[k].get(x) and ra[k].get(x) != rb[k].get(x): print(f"{k}  {x}: {show(ra[k][x]) if x in ra[k] else 'absent'} -> {show(rb[k][x]) if x in rb[k] else 'absent'}"[:260]); n += 1
print(n, "differences")
