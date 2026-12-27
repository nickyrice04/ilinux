"""Kernel module metadata from the ELF .modinfo section, without modinfo, insmod or loading."""
import hashlib
from pathlib import Path
import struct

SIG_MAGIC = b'~Module signature appended~\n'


def _sections(blob):
    if blob[:4] != b'\x7fELF' or blob[4] != 2 or blob[5] != 1:
        raise ValueError('not a little-endian ELF64 object')
    shoff, = struct.unpack_from('<Q', blob, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', blob, 0x3a)
    if not shoff or shentsize != 64 or shstrndx >= shnum or shoff + shnum * 64 > len(blob):
        raise ValueError('bad section table')
    heads = [struct.unpack_from('<IIQQQQIIQQ', blob, shoff + i * 64) for i in range(shnum)]
    strtab = heads[shstrndx]
    names = blob[strtab[4]:strtab[4] + strtab[5]]
    out = {}
    for h in heads:
        name = names[h[0]:names.index(b'\0', h[0])].decode('ascii', 'replace')
        if h[1] != 8:  # SHT_NOBITS has no file data
            out[name] = blob[h[4]:h[4] + h[5]]
    return out


def info(path, strings=()):
    """Return modinfo fields, signature presence, digest and which of `strings` occur in the file."""
    blob = Path(path).read_bytes()
    sections = _sections(blob)
    fields = {}
    for item in sections.get('.modinfo', b'').split(b'\0'):
        if b'=' in item:
            k, v = item.split(b'=', 1)
            fields.setdefault(k.decode('ascii', 'replace'), []).append(v.decode('utf-8', 'replace'))
    return {'sha256': hashlib.sha256(blob).hexdigest(), 'signed': blob.endswith(SIG_MAGIC),
            'vermagic': (fields.get('vermagic') or [None])[0],
            'alias': sorted(set(fields.get('alias', []))), 'firmware': sorted(set(fields.get('firmware', []))),
            'parm': sorted({p.split(':', 1)[0] for p in fields.get('parm', [])}),
            'depends': sorted({d for v in fields.get('depends', []) for d in v.split(',') if d}),
            'strings': {s.decode('ascii'): s in blob for s in strings}}


def of_compatibles(aliases):
    """apple,t6050-avd from of:N*T*Capple,t6050-avd or of:N*T*Capple,t6050-avdC*."""
    out = set()
    for a in aliases:
        if a.startswith('of:') and 'C' in a:
            compat = a.split('C', 1)[1]
            out.add(compat[:-2] if compat.endswith('C*') else compat)
    return sorted(out)
