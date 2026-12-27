"""Minimal flattened device tree (DTB) reader and a reader for /proc/device-tree style trees.

Pure stdlib. Produces {path: {prop: bytes}} plus phandle maps. Never writes.
Spec: Devicetree Specification v0.4, chapter 5 (https://github.com/devicetree-org/devicetree-specification).
"""
import os
import struct

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9

# Properties never copied out of a tree: identifiers, secrets and boot arguments.
PRIVATE_PROPS = frozenset({
    'serial-number', 'mac-address', 'local-mac-address', 'local-bd-address', 'kaslr-seed',
    'rng-seed', 'bootargs', 'apfs-preboot-uuid', 'efi-system-partition', 'wifi-calibration',
    'bluetooth-taurus-calibration', 'wifi-antenna-sku-info', 'speaker-id', 'kblang-code',
    'board-id', 'chip-id', 'ecid', 'unique-chip-id', 'mlb-serial-number', 'region-info',
})
PRIVATE_NODES = ('/chosen', '/memory', '/reserved-memory')


class FdtError(ValueError):
    pass


def parse_dtb(data):
    """Return (nodes, order) where nodes maps '/a/b@1' -> {prop: bytes}."""
    if len(data) < 40:
        raise FdtError('short blob')
    magic, totalsize, off_struct, off_strings, _rsv, version, _lc, _bcpu, size_strings, size_struct = \
        struct.unpack('>10I', data[:40])
    if magic != FDT_MAGIC:
        raise FdtError('bad magic')
    if totalsize > len(data) or version < 16:
        raise FdtError('truncated or unsupported version')
    strings = data[off_strings:off_strings + size_strings]
    pos, end = off_struct, off_struct + size_struct
    stack, nodes, order = [], {}, []

    def cstr(buf, at):
        stop = buf.index(b'\0', at)
        return buf[at:stop].decode('ascii', 'replace'), stop + 1

    while pos < end:
        (tok,) = struct.unpack_from('>I', data, pos)
        pos += 4
        if tok == FDT_BEGIN_NODE:
            name, pos = cstr(data, pos)
            pos = (pos + 3) & ~3
            stack.append(name)
            path = '/' + '/'.join(s for s in stack[1:]) if len(stack) > 1 else '/'
            nodes[path] = {}
            order.append(path)
        elif tok == FDT_END_NODE:
            if not stack:
                raise FdtError('unbalanced end')
            stack.pop()
        elif tok == FDT_PROP:
            ln, nameoff = struct.unpack_from('>II', data, pos)
            pos += 8
            val = data[pos:pos + ln]
            pos = (pos + ln + 3) & ~3
            pname, _ = cstr(strings, nameoff)
            path = '/' + '/'.join(stack[1:]) if len(stack) > 1 else '/'
            nodes[path][pname] = bytes(val)
        elif tok == FDT_NOP:
            continue
        elif tok == FDT_END:
            break
        else:
            raise FdtError(f'bad token {tok}')
    if stack:
        raise FdtError('unterminated node')
    return nodes, order


def read_fs_tree(root, prefixes=None, limit_files=20000):
    """Read a /proc/device-tree style directory. Only nodes under `prefixes` (default all)."""
    nodes, order, count = {}, [], 0
    root = os.fspath(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        rel = dirpath[len(root):] or '/'
        if not rel.startswith('/'):
            rel = '/' + rel
        if any(rel == p or rel.startswith(p + '/') for p in PRIVATE_NODES):
            dirnames[:] = []
            continue
        if prefixes and not any(rel == p or rel.startswith(p + '/') or p.startswith(rel.rstrip('/') + '/')
                                or rel == '/' for p in prefixes):
            dirnames[:] = []
            continue
        props = {}
        for fn in sorted(filenames):
            if fn in PRIVATE_PROPS or fn.startswith('security-'):
                continue
            count += 1
            if count > limit_files:
                raise FdtError('tree too large')
            try:
                with open(os.path.join(dirpath, fn), 'rb') as fh:
                    props[fn] = fh.read(65536)
            except OSError:
                continue
        nodes[rel] = props
        order.append(rel)
    return nodes, order


def scrub(nodes):
    out = {}
    for path, props in nodes.items():
        if any(path == p or path.startswith(p + '/') for p in PRIVATE_NODES):
            continue
        out[path] = {k: v for k, v in props.items() if k not in PRIVATE_PROPS and not k.startswith('security-')}
    return out


def cells(val):
    if not val or len(val) % 4:
        return []
    return list(struct.unpack('>%dI' % (len(val) // 4), val))


def strings(val):
    if not val:
        return []
    return [s.decode('ascii', 'replace') for s in val.rstrip(b'\0').split(b'\0')]


def text(val):
    s = strings(val)
    return s[0] if s else ''


def phandles(nodes):
    out = {}
    for path, props in nodes.items():
        for key in ('phandle', 'linux,phandle'):
            if key in props and len(props[key]) == 4:
                out[cells(props[key])[0]] = path
    return out


def status_ok(props):
    st = text(props.get('status', b'okay'))
    return st in ('okay', 'ok')


def label_of(path):
    return path.rsplit('/', 1)[-1]
