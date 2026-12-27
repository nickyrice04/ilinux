"""Static loop census for one AArch64 ELF object that the project built itself.

Reads bytes only. Nothing is loaded or executed, and no raw code is printed: the
output is counts per function. A loop is a backward conditional branch to an address
inside the same function; an innermost loop contains no other such loop.
"""
import json
import struct
import sys
from pathlib import Path


def sections(data):
    if data[:6] != b'\x7fELF\x02\x01' or struct.unpack_from('<H', data, 18)[0] != 183:
        raise SystemExit('Expected a little-endian AArch64 ELF object')
    off = struct.unpack_from('<Q', data, 40)[0]
    size, count, names = struct.unpack_from('<HHH', data, 58)
    rows = [struct.unpack_from('<IIQQQQIIQQ', data, off + i * size) for i in range(count)]
    table = data[rows[names][4]:rows[names][4] + rows[names][5]]
    return [(table[r[0]:table.index(b'\0', r[0])].decode(), r) for r in rows]


def functions(data):
    parts = sections(data)
    for _, r in parts:
        if r[1] != 2:                                   # SHT_SYMTAB
            continue
        strings = data[parts[r[6]][1][4]:][:parts[r[6]][1][5]]
        for i in range(r[4], r[4] + r[5], 24):
            name, info, _, index, value, size = struct.unpack_from('<IBBHQQ', data, i)
            if info & 15 == 2 and size and index < len(parts):
                body = parts[index][1][4] + value
                label = strings[name:strings.index(b'\0', name)].decode()
                yield label, struct.unpack_from('<%dI' % (size // 4), data, body)


def signed(value, bits):
    return value - (1 << bits) if value >> (bits - 1) & 1 else value


def target(word, i):
    if word & 0xff000010 == 0x54000000 or word & 0x7e000000 == 0x34000000:
        return i + signed(word >> 5 & 0x7ffff, 19)      # b.cond, cbz, cbnz
    if word & 0x7e000000 == 0x36000000:
        return i + signed(word >> 5 & 0x3fff, 14)       # tbz, tbnz
    return None


def classify(word):
    group = word >> 25 & 15
    if group & 5 == 4:                                  # loads and stores
        return 'vector_memory' if word >> 26 & 1 else 'scalar_memory'
    if group & 7 == 7:                                  # SIMD and floating point
        return 'vector'
    if group & 14 == 10:
        return 'branch'
    return 'scalar'


def census(code):
    spans = sorted({(t, i) for i, w in enumerate(code)
                    if (t := target(w, i)) is not None and 0 <= t < i})
    inner = [s for s in spans if not any(o != s and s[0] <= o[0] and o[1] <= s[1] for o in spans)]
    rows = []
    for a, b in inner:
        kinds = {}
        for w in code[a:b + 1]:
            k = classify(w)
            kinds[k] = kinds.get(k, 0) + 1
        rows.append({'instructions': b - a + 1, **dict(sorted(kinds.items()))})
    return rows


def main(path, *wanted):
    data = Path(path).read_bytes()
    out = {name: census(code) for name, code in functions(data)
           if not wanted or any(name.startswith(w) for w in wanted)}
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main(*sys.argv[1:])
