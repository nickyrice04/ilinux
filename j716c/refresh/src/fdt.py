"""Flat property list of a DTB, and the difference between two (phandles ignored)."""
import struct, sys
def props(path):
    b = open(path, 'rb').read(); st, so = struct.unpack('>II', b[8:16]); out, stack, i = {}, [], st
    while True:
        t, = struct.unpack('>I', b[i:i+4]); i += 4
        if t == 1:
            e = b.index(b'\0', i); stack.append(b[i:e].decode()); i = (e + 4) & ~3; out['/'.join(stack) + ' {}'] = b''
        elif t == 2: stack.pop()
        elif t == 3:
            n, o = struct.unpack('>II', b[i:i+8]); i += 8; e = b.index(b'\0', so + o); name = b[so+o:e].decode()
            if name not in ('phandle', 'linux,phandle'): out['/'.join(stack) + ' ' + name] = b[i:i+n]
            i = (i + n + 3) & ~3
        elif t == 9: return out
def show(v):
    if v and v[-1] == 0 and all(32 <= c < 127 or c == 0 for c in v) and v[0]: return v[:-1].decode().replace('\0', '|')[:70]
    return v.hex()[:48]
a, b = props(sys.argv[1]), props(sys.argv[2])
for k in sorted(set(a) | set(b)):
    if k not in b: print('-', k, show(a[k]))
    elif k not in a: print('+', k, show(b[k]))
    elif a[k] != b[k] and (len(a[k]) != len(b[k]) or not k.split()[-1].endswith(('clocks', 'domains', 'parent', 'supply', 'iommus', 'mboxes', 'dais'))): print('~', k, show(a[k]), '->', show(b[k]))
