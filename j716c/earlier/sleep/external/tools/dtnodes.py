#!/usr/bin/python3 -IB
"""Read-only device tree walker for the live tree or an extracted dtb dir.

Prints selected nodes with decoded properties and resolves phandles in
power-domains, iommus, apple,* and *-supply/phandle lists to node paths.
Reads files under /sys/firmware/devicetree/base only; touches no device.
"""
import argparse, json, re, struct, sys
from pathlib import Path

# Phandle lists and the cells per entry on this tree (phandle first, then
# arguments, which print as hex). Every other property prints as hex cells.
GROUP = {'power-domains': 1, 'iommus': 2, 'mboxes': 1, 'phys': 2,
         'mux-controls': 2, 'memory-region': 1, 'interrupt-parent': 1,
         'pinctrl-0': 1, 'resets': 1, 'phandle': 1}

def readable(f):
    try:
        return f.read_bytes()
    except PermissionError:
        return None             # root-only property: skip, never escalate

def load(root, wanted):
    """Read every node's phandle, but full properties only for wanted nodes."""
    phandles, nodes = {}, {}
    for d in [root] + sorted(p for p in root.rglob('*') if p.is_dir()):
        rel = '/' + str(d.relative_to(root)) if d != root else '/'
        ph = d / 'phandle'
        if ph.is_file():
            raw = readable(ph)
            if raw and len(raw) == 4:
                phandles[struct.unpack('>I', raw)[0]] = rel
        if not wanted(rel):
            continue
        props = {}
        for f in d.iterdir():
            if f.is_file():
                raw = readable(f)
                if raw is not None:
                    props[f.name] = raw
        nodes[rel] = props
    return nodes, phandles

def decode(name, raw, phandles):
    if not raw:
        return True
    if raw.endswith(b'\0') and all(32 <= c < 127 or c == 0 for c in raw[:-1]) \
            and b'\0\0' not in raw and raw[0] != 0:
        s = raw[:-1].decode().split('\0')
        return s if len(s) > 1 else s[0]
    if len(raw) % 4 == 0:
        cells = list(struct.unpack('>%dI' % (len(raw) // 4), raw))
        n = GROUP.get(name, 3 if name.endswith('-gpios') else
                      1 if name.endswith('-supply') else 0)
        if n:
            return [(phandles.get(c, hex(c)) if i % n == 0 else hex(c))
                    for i, c in enumerate(cells)]
        return [hex(c) for c in cells]
    return raw.hex()

def main():
    a = argparse.ArgumentParser()
    a.add_argument('--root', default='/sys/firmware/devicetree/base', type=Path)
    a.add_argument('pattern', nargs='+', help='regex on node path')
    a.add_argument('--props', default=None, help='regex on property name')
    a.add_argument('--json', action='store_true')
    args = a.parse_args()
    wanted = lambda path: any(re.search(p, path) for p in args.pattern)
    nodes, phandles = load(args.root, wanted)
    out = {}
    for path, props in nodes.items():
        out[path] = {k: decode(k, v, phandles) for k, v in sorted(props.items())
                     if args.props is None or re.search(args.props, k)}
    if args.json:
        json.dump(out, sys.stdout, indent=1, default=str)
    else:
        for path, props in out.items():
            print(path)
            for k, v in props.items():
                print('   ', k, '=', v)

if __name__ == '__main__':
    main()
