#!/usr/bin/python3 -IB
"""Read flattened device trees (.dtb) and compare them, without dtc.

  fdt.py dump FILE [PATH]          properties of every node (or of PATH)
  fdt.py diff A B                  every node and property that differs
  fdt.py expect-auss BASE PATCHED  the AUSS backport's exact change, nothing else
"""
import struct, sys

MAGIC = 0xd00dfeed
BEGIN, END_NODE, PROP, NOP, END = 1, 2, 3, 4, 9
AUSS = '/soc@200000000/power-management@280600000/power-controller@248'
FAB5 = '/soc@200000000/power-management@280600000/power-controller@1f0'


def parse(blob):
    """{path: {property: bytes}} for a DTB, in structure-block order."""
    if len(blob) < 40:
        raise ValueError('too short for an FDT header')
    (magic, total, off_struct, off_strings, _rsv, version, _last, _cpu,
     size_strings, size_struct) = struct.unpack('>10I', blob[:40])
    if magic != MAGIC:
        raise ValueError('bad magic %#x' % magic)
    if total > len(blob) or version < 17:
        raise ValueError('truncated or unsupported (version %d)' % version)
    strings = blob[off_strings:off_strings + size_strings]
    pos, end = off_struct, off_struct + size_struct
    tree, stack = {}, []

    def name_at(off):
        n = strings.index(b'\0', off)
        return strings[off:n].decode()

    while pos < end:
        (tok,) = struct.unpack_from('>I', blob, pos)
        pos += 4
        if tok == BEGIN:
            n = blob.index(b'\0', pos)
            name = blob[pos:n].decode()
            pos = (n + 4) & ~3
            stack.append(name)
            path = '/' + '/'.join(stack[1:])
            if path in tree:
                raise ValueError('duplicate node %s' % path)
            tree[path] = {}
        elif tok == END_NODE:
            if not stack:
                raise ValueError('unbalanced END_NODE')
            stack.pop()
        elif tok == PROP:
            ln, nameoff = struct.unpack_from('>II', blob, pos)
            pos += 8
            if not stack:
                raise ValueError('property outside a node')
            tree['/' + '/'.join(stack[1:])][name_at(nameoff)] = blob[pos:pos + ln]
            pos = (pos + ln + 3) & ~3
        elif tok == NOP:
            continue
        elif tok == END:
            break
        else:
            raise ValueError('bad token %#x at %#x' % (tok, pos - 4))
    if stack:
        raise ValueError('unterminated node %s' % '/'.join(stack))
    return tree


def show(v):
    if v == b'':
        return '(empty)'
    if v.endswith(b'\0') and all(32 <= c < 127 for c in v.replace(b'\0', b'')) and b'\0\0' not in v:
        return repr(v[:-1].decode().split('\0'))
    if len(v) % 4 == 0:
        return '<%s>' % ' '.join('%#x' % c for c in struct.unpack('>%dI' % (len(v) // 4), v))
    return v.hex()


def diff(a, b):
    """Sorted list of (path, what, detail) for every difference from a to b."""
    out = []
    for path in sorted(set(a) | set(b)):
        if path not in b:
            out.append((path, 'node removed', ''))
            continue
        if path not in a:
            out.append((path, 'node added', ''))
            continue
        pa, pb = a[path], b[path]
        for k in sorted(set(pa) | set(pb)):
            if k not in pb:
                out.append((path, 'removed ' + k, show(pa[k])))
            elif k not in pa:
                out.append((path, 'added ' + k, show(pb[k])))
            elif pa[k] != pb[k]:
                out.append((path, 'changed ' + k, '%s -> %s' % (show(pa[k]), show(pb[k]))))
    return out


def expect_auss(base, patched):
    """Problems with the AUSS backport's effect: [] when it is exactly
    'drop apple,always-on from AUSS, give it FAB5_SOC as parent'."""
    probs = []
    if AUSS not in base or FAB5 not in base:
        return ['AUSS or FAB5_SOC node missing from the baseline']
    fab5 = base[FAB5].get('phandle')
    if fab5 is None:
        return ['FAB5_SOC has no phandle in the baseline']
    if 'apple,always-on' not in base[AUSS]:
        probs.append('baseline AUSS is not always-on')
    if 'power-domains' in base[AUSS]:
        probs.append('baseline AUSS already has a parent')
    want = [(AUSS, 'added power-domains', show(fab5)),
            (AUSS, 'removed apple,always-on', show(b''))]
    got = diff(base, patched)
    if sorted(got) != sorted(want):
        probs.append('differences are %r, expected %r' % (got, sorted(want)))
    return probs


def main(argv):
    if len(argv) >= 2 and argv[0] == 'dump':
        t = parse(open(argv[1], 'rb').read())
        for path in ([argv[2]] if len(argv) > 2 else t):
            print(path)
            for k, v in t[path].items():
                print('    %s = %s' % (k, show(v)))
        return 0
    if len(argv) == 3 and argv[0] == 'diff':
        d = diff(parse(open(argv[1], 'rb').read()), parse(open(argv[2], 'rb').read()))
        for path, what, detail in d:
            print('%s: %s %s' % (path, what, detail))
        print('%d difference(s)' % len(d))
        return 0
    if len(argv) == 3 and argv[0] == 'expect-auss':
        p = expect_auss(parse(open(argv[1], 'rb').read()), parse(open(argv[2], 'rb').read()))
        for x in p:
            print('FAIL: ' + x)
        if not p:
            print('expect-auss: OK, AUSS loses apple,always-on and gains FAB5_SOC as parent; '
                  'nothing else differs')
        return 1 if p else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
