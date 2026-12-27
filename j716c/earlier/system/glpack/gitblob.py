"""Read files of one commit straight from a local Git clone's pack files.

No git program, no network, no writes. Objects are read with pread, so the
742 MB pack never enters the address space. Every object is checked against its
own SHA-1 id, from the commit down to the file.
"""
import hashlib
import os
import pathlib
import struct
import zlib

TYPES = {1: 'commit', 2: 'tree', 3: 'blob', 4: 'tag'}
LIMIT = 16 << 20  # no object needed here comes near this


class Missing(Exception):
    pass


class Pack:
    def __init__(self, idx):
        self.idx = os.open(idx, os.O_RDONLY | os.O_CLOEXEC)
        self.pack = os.open(idx.with_suffix('.pack'), os.O_RDONLY | os.O_CLOEXEC)
        if os.pread(self.idx, 8, 0) != b'\xfftOc\x00\x00\x00\x02':
            raise ValueError(f'{idx.name}: not a version 2 index')
        self.fan = struct.unpack('>256I', os.pread(self.idx, 1024, 8))
        self.count = self.fan[255]

    def close(self):
        os.close(self.idx)
        os.close(self.pack)

    def find(self, name):
        lo, hi = self.fan[name[0] - 1] if name[0] else 0, self.fan[name[0]]
        while lo < hi:
            mid = (lo + hi) // 2
            here = os.pread(self.idx, 20, 1032 + 20 * mid)
            if here == name:
                small, = struct.unpack('>I', os.pread(self.idx, 4, 1032 + 24 * self.count + 4 * mid))
                if not small >> 31:
                    return small
                return struct.unpack('>Q', os.pread(self.idx, 8, 1032 + 28 * self.count + 8 * (small & 0x7fffffff)))[0]
            lo, hi = (mid + 1, hi) if here < name else (lo, mid)
        return None

    def inflate(self, at, size):
        if size > LIMIT:
            raise ValueError('object too large')
        z, out = zlib.decompressobj(), b''
        while not z.eof:
            data = os.pread(self.pack, 1 << 16, at)
            if not data:
                raise ValueError('pack ends inside an object')
            at += len(data)
            out += z.decompress(data, size + 1 - len(out))
            if len(out) > size or z.unconsumed_tail:
                raise ValueError('object longer than its header says')
        if len(out) != size:
            raise ValueError('object shorter than its header says')
        return out


class Clone:
    def __init__(self, git):
        folder = pathlib.Path(git) / 'objects/pack'
        self.packs = [Pack(p) for p in sorted(folder.glob('*.idx'))]

    def close(self):
        for p in self.packs:
            p.close()

    def __enter__(self): return self
    def __exit__(self, *_): self.close()

    def _raw(self, name):
        for p in self.packs:
            at = p.find(name)
            if at is not None:
                return self._entry(p, at, 0)
        raise Missing(name.hex())

    def _entry(self, p, at, depth):
        if depth > 100:
            raise ValueError('delta chain too long')
        head, i = os.pread(p.pack, 64, at), 1
        kind, size, shift = head[0] >> 4 & 7, head[0] & 15, 4
        while head[i - 1] & 0x80:
            size |= (head[i] & 0x7f) << shift
            shift, i = shift + 7, i + 1
        if kind in TYPES:
            return TYPES[kind], p.inflate(at + i, size)
        if kind == 6:
            back = head[i] & 0x7f
            while head[i] & 0x80:
                i += 1
                back = (back + 1) << 7 | head[i] & 0x7f
            i += 1
            if not 0 < back < at:
                raise ValueError('delta base outside the pack')
            base = self._entry(p, at - back, depth + 1)
        elif kind == 7:
            base = self._raw(head[i:i + 20])
            i += 20
        else:
            raise ValueError(f'object type {kind}')
        return base[0], delta(base[1], p.inflate(at + i, size))

    def read(self, name, want):
        """The checked contents of one object, by hex id."""
        try:
            kind, data = self._raw(bytes.fromhex(name))
        except (IndexError, OSError, zlib.error) as error:
            raise ValueError(f'{name}: damaged ({error})') from error
        if hashlib.sha1(b'%s %d\0' % (kind.encode(), len(data)) + data).hexdigest() != name or kind != want:
            raise ValueError(f'{name}: damaged, or not a {want}')
        return data

    def tree(self, commit):
        line = self.read(commit, 'commit').split(b'\n', 1)[0]
        return line.removeprefix(b'tree ').decode()

    def file(self, commit, path):
        """(blob id, contents), or raise Missing."""
        name = self.tree(commit)
        parts = path.split('/')
        for i, part in enumerate(parts):
            entry = entries(self.read(name, 'tree')).get(part)
            if entry is None or (entry[0] == '40000') != (i < len(parts) - 1):
                raise Missing(path)
            name = entry[1]
        return name, self.read(name, 'blob')


def entries(data):
    out, at = {}, 0
    while at < len(data):
        end = data.index(b'\0', at)
        mode, name = data[at:end].decode().split(' ', 1)
        out[name] = mode, data[end + 1:end + 21].hex()
        at = end + 21
    return out


def delta(base, d):
    at = 0

    def size():
        nonlocal at
        n = shift = 0
        while True:
            byte = d[at]
            at += 1
            n |= (byte & 0x7f) << shift
            shift += 7
            if not byte & 0x80:
                return n
    if size() != len(base):
        raise ValueError('delta for another base')
    want, out = size(), bytearray()
    if want > LIMIT:
        raise ValueError('object too large')
    while at < len(d):
        op = d[at]
        at += 1
        if op & 0x80:
            start = length = 0
            for bit in range(7):
                if op >> bit & 1:
                    if bit < 4:
                        start |= d[at] << 8 * bit
                    else:
                        length |= d[at] << 8 * (bit - 4)
                    at += 1
            length = length or 0x10000
            if start + length > len(base):
                raise ValueError('delta reads past its base')
            out += base[start:start + length]
        elif op:
            out += d[at:at + op]
            at += op
        else:
            raise ValueError('delta opcode 0')
    if len(out) != want:
        raise ValueError('delta size')
    return bytes(out)
