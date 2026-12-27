#!/usr/bin/python3
"""Minimal read-only flattened device tree reader (no external tools).

Loads either a .dtb file or a live /proc/device-tree directory into the same
nested form: {"props": {name: bytes}, "children": {name: node}}. Only used for
offline comparison of the 58 and 79 trees. Never writes anything.
"""
import os
import struct

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9


def _node():
    return {"props": {}, "children": {}}


def load_dtb(path):
    with open(path, "rb") as f:
        blob = f.read()
    magic, total, off_struct, off_strings, _off_rsv, _ver, _lcv, _boot, size_strings, size_struct = \
        struct.unpack(">10I", blob[:40])
    if magic != FDT_MAGIC or total > len(blob):
        raise ValueError("not a flattened device tree")
    strings = blob[off_strings:off_strings + size_strings]
    pos, end = off_struct, off_struct + size_struct
    stack, root = [], None
    while pos < end:
        (tok,) = struct.unpack_from(">I", blob, pos)
        pos += 4
        if tok == FDT_BEGIN_NODE:
            stop = blob.index(b"\0", pos)
            name = blob[pos:stop].decode("ascii", "replace")
            pos = (stop + 1 + 3) & ~3
            node = _node()
            if stack:
                stack[-1]["children"][name] = node
            else:
                root = node
            stack.append(node)
        elif tok == FDT_END_NODE:
            stack.pop()
        elif tok == FDT_PROP:
            length, nameoff = struct.unpack_from(">II", blob, pos)
            pos += 8
            value = blob[pos:pos + length]
            pos = (pos + length + 3) & ~3
            pname = strings[nameoff:strings.index(b"\0", nameoff)].decode("ascii", "replace")
            stack[-1]["props"][pname] = value
        elif tok == FDT_NOP:
            continue
        elif tok == FDT_END:
            break
        else:
            raise ValueError(f"bad token {tok}")
    return root


def load_dir(path):
    """Load a /proc/device-tree style directory (read-only, no symlink following)."""
    node = _node()
    with os.scandir(path) as it:
        for entry in it:
            if entry.is_symlink():
                continue
            if entry.is_dir(follow_symlinks=False):
                node["children"][entry.name] = load_dir(entry.path)
            elif entry.is_file(follow_symlinks=False):
                if entry.name == "name":
                    continue
                try:
                    with open(entry.path, "rb") as f:
                        node["props"][entry.name] = f.read()
                except PermissionError:
                    continue  # root-only property; never needed for this comparison
    return node


def load(path):
    return load_dir(path) if os.path.isdir(path) else load_dtb(path)


def walk(node, path=""):
    yield path or "/", node
    for name, child in sorted(node["children"].items()):
        yield from walk(child, f"{path}/{name}")


def cells(value):
    return list(struct.unpack(f">{len(value) // 4}I", value)) if value and len(value) % 4 == 0 else None


def u64s(value):
    return list(struct.unpack(f">{len(value) // 8}Q", value)) if value and len(value) % 8 == 0 else None


def strings(value):
    return [s.decode("ascii", "replace") for s in value.split(b"\0") if s] if value else []


def phandles(root):
    found = {}
    for path, node in walk(root):
        ph = node["props"].get("phandle")
        if ph and len(ph) == 4:
            found[struct.unpack(">I", ph)[0]] = path
    return found


def find(root, path):
    node = root
    for part in [p for p in path.split("/") if p]:
        node = node["children"].get(part)
        if node is None:
            return None
    return node
