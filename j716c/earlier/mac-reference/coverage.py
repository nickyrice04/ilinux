"""Offline-only component identities. All inputs are pinned before native decompression."""
import ctypes as C
import hashlib
import json
from pathlib import Path
import re
from struct import unpack_from
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog import BUILDS, HERE, ROOT, catalog, need, read, verify
from inventory import inventory

PREFLIGHT = HERE.parent / 'ane/evidence/preflight-20261221T022737.json'


def field(data, start, tag):
    need(0 <= start <= len(data)-2 and data[start] == tag, 'IM4P field')
    size = data[start+1]
    pos = start+2
    if size >= 128:
        n = size-128
        need(1 <= n <= 4 and pos+n <= len(data), 'IM4P length')
        size = int.from_bytes(data[pos:pos+n], 'big')
        pos += n
    need(pos+size <= len(data), 'IM4P bounds')
    return pos, pos+size


def payload(data, kind):
    pos, end = field(data, 0, 0x30)
    need(end == len(data), 'IM4P size')
    for label in (b'IM4P', kind, None):
        a, pos = field(data, pos, 0x16)
        need(label is None or data[a:pos] == label, 'IM4P type')
    return field(data, pos, 4)


def expand(raw, kind):
    a, b = payload(raw, kind)
    need(raw[a:a+4] == b'bvx2' and raw[b-4:b] == b'bvx$', 'LZFSE stream')
    i, end = field(raw, b, 0x30)
    i, j = field(raw, i, 2)
    need(raw[i:j] == b'\1', 'compression type')
    i, j = field(raw, j, 2)
    need(j == end and 1 <= j-i <= 4, 'length metadata')
    n = int.from_bytes(raw[i:j], 'big')
    need(0 < n <= (120 << 20 if kind == b'krnl' else 2 << 20), 'output cap')
    result = bytearray(n+1)
    decode = C.CDLL('/usr/lib/liblzfse.so').lzfse_decode_buffer
    decode.restype = C.c_size_t
    decode.argtypes = [C.c_void_p, C.c_size_t, C.c_char_p, C.c_size_t, C.c_void_p]
    dest = C.addressof(C.c_ubyte.from_buffer(result))
    need(decode(dest, n+1, raw[a:b], b-a, None) == n, 'LZFSE size')
    del result[-1]
    return result


def commands(data, base=0):
    magic, cpu, _, _, count, length = unpack_from('<6I', data, base)
    need(magic == 0xfeedfacf and cpu == 0x100000c, 'ARM64 Mach-O')
    pos = base+32
    end = pos+length
    need(0 < count < 10000 and 8*count <= length and end <= len(data), 'header')
    for _ in range(count):
        need(pos+8 <= end, 'command header')
        command, size = unpack_from('<II', data, pos)
        need(8 <= size <= end-pos, 'load command')
        yield command, data[pos:pos+size]
        pos += size
    need(pos == end, 'load command size')


def fileset(data):
    entries = {}
    for cmd, raw in commands(data):
        if cmd != 0x80000035:  # LC_FILESET_ENTRY
            continue
        offset, i = unpack_from('<QI', raw, 16)
        need(32 <= i < len(raw) and 0 in raw[i:], 'entry name')
        name = raw[i:raw.index(0, i)].decode('ascii')
        uuids = [c[8:].hex() for code, c in commands(data, offset) if code == 27]
        need(name and name not in entries and len(uuids) == 1 and len(uuids[0]) == 32, 'UUID')
        entries[name] = uuids[0]
    need('com.apple.kernel' in entries, 'kernel entry')
    return entries


def ane_digest(raw):
    # Mirror ane_fw_platform.h's code identity. Only the copy in memory is normalized.
    a, b = payload(raw, b'anef')
    data = raw[a:b]
    segments = [s for cmd, s in commands(data) if cmd == 25 and s[8:15] == b'__TEXT\0']
    need(len(segments) == 1, 'ANE text segment')
    seg = segments[0]
    base, size, _, _, n = unpack_from('<QQIII', seg, 40)
    need(len(seg) == 72+n*80 and 0 < size <= len(data)-base, 'ANE sections')
    text = bytearray(data[base:base+size])
    fields = set()
    for i in range(72, len(seg), 80):
        name = seg[i:i+16].split(b'\0')[0]
        if name in (b'text_env', b'ce_env'):
            length, off = unpack_from('<QI', seg, i+40)
            need(0 < length <= size and base <= off <= base+size-length, 'ANE environment')
            text[off-base:off-base+length] = bytes(length)
            fields.add(name)
    need(len(fields) == 2, 'ANE environment fields')
    return hashlib.sha256(text).hexdigest()


def inspect(build, local, pin):
    meta = catalog(build)
    def get(name):
        row = meta['members'][name]
        data = read(ROOT / (build + '-J716c') / Path(row['path']).name, row['size'])
        verify(data, row['size'], row['sha384'])
        return data

    tree = expand(get('DeviceTree'), b'dtre')
    need(all(x in tree for x in (b'Mac17,6', b'J716cAP', b't6050')), 'device tree identity')
    code = ane_digest(get('ANE'))
    kernel = expand(get('KernelCache'), b'krnl')
    entries = fileset(kernel)
    version = re.search(rb'Darwin Kernel Version [^\0\n]{1,240}?root:(xnu-[\d.]+~\d+)', kernel)
    need(version is not None, 'XNU build')
    matches = {k: name for k, v in local.items() if v['kind'] == 'kext'
               for name, uid in entries.items() if uid == v['image_uuid']}
    return dict(xnu=version[1].decode(), model='Mac17,6', component_count=len(entries),
                kernel_sha256=hashlib.sha256(kernel).hexdigest(), ane_normalized_text_sha256=code,
                ane_matches_linux_preflight=code == pin, archived_kext_uuid_matches=matches,
                components=entries)


def main():
    local = inventory()
    need(local == json.loads((HERE.parent / 'efficiency/metal/inventory.json').read_text())['images'],
         'archived Mac images changed')
    snap = json.loads(PREFLIGHT.read_text())
    check = snap['checks']['firmware_code_pin_matches_driver']
    need(check['ok'] and 'apple,j716c' in snap['board'], 'ANE baseline')
    results = {k: inspect(k, local, check['detail']['code_sha256']) for k in BUILDS}
    print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
