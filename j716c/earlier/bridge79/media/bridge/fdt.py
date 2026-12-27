"""Flattened device tree reader (DTB file or the live /proc/device-tree). Pure Python, read-only."""
import os
from pathlib import Path
import struct

MAGIC = 0xd00dfeed


class Tree:
    """Nodes keyed by absolute path; each holds a dict of raw property bytes."""

    def __init__(self, nodes):
        self.nodes = nodes
        self.phandles = {}
        for path, props in nodes.items():
            for key in ('phandle', 'linux,phandle'):
                if len(props.get(key, b'')) == 4:
                    self.phandles[struct.unpack('>I', props[key])[0]] = path

    def strings(self, path, prop):
        raw = self.nodes.get(path, {}).get(prop)
        return [] if raw is None else [s.decode('ascii', 'replace') for s in raw.split(b'\0') if s]

    def text(self, path, prop):
        found = self.strings(path, prop)
        return found[0] if found else None

    def cells(self, path, prop):
        raw = self.nodes.get(path, {}).get(prop) or b''
        return list(struct.unpack('>%dI' % (len(raw) // 4), raw[:len(raw) // 4 * 4]))

    def find(self, compatible_prefix):
        """Paths whose compatible list contains an entry starting with the prefix."""
        return sorted(p for p, props in self.nodes.items()
                      if any(c.startswith(compatible_prefix) for c in self.strings(p, 'compatible')))

    def find_exact(self, compatible):
        """Paths whose first compatible is exactly this string."""
        return sorted(p for p in self.nodes if self.strings(p, 'compatible')[:1] == [compatible])

    def enabled(self, path):
        return self.text(path, 'status') in (None, 'okay', 'ok')

    def label(self, phandle):
        path = self.phandles.get(phandle)
        return path.rsplit('/', 1)[-1] if path else f'unresolved:{phandle}'

    SPECIFIERS = {'interrupts-extended': '#interrupt-cells', 'dmas': '#dma-cells', 'iommus': '#iommu-cells',
                  'resets': '#reset-cells', 'clocks': '#clock-cells', 'mboxes': '#mbox-cells',
                  'power-domains': '#power-domain-cells', 'phys': '#phy-cells', 'sound-dai': '#sound-dai-cells',
                  'pwms': '#pwm-cells', 'io-channels': '#io-channel-cells'}

    def resolve(self, path, prop):
        """Render a phandle-bearing property with target node names instead of phandle numbers.

        Returns None when the property is not a recognised reference list or cannot be parsed."""
        cells = self.cells(path, prop)
        if not cells:
            return None
        if prop in self.SPECIFIERS or prop.endswith('-gpios') or prop == 'gpios':
            key = self.SPECIFIERS.get(prop, '#gpio-cells')
            out, i = [], 0
            while i < len(cells):
                target = self.phandles.get(cells[i])
                if target is None:
                    return None
                n = (self.cells(target, key) or [0])[0]
                out.append([target.rsplit('/', 1)[-1], *cells[i + 1:i + 1 + n]])
                i += 1 + n
            return out if i == len(cells) else None
        if prop.endswith('-supply') or prop in ('memory-region', 'interrupt-parent') or (
                all(c in self.phandles for c in cells) and len(cells) <= 4 and prop.startswith('apple,')):
            if all(c in self.phandles for c in cells):
                return [self.phandles[c].rsplit('/', 1)[-1] for c in cells]
        return None

    def power_domains(self, path):
        """Power-domain provider node names. Apple PMGR providers use zero extra cells."""
        out = []
        for ph in self.cells(path, 'power-domains'):
            provider = self.phandles.get(ph)
            if provider is None:
                out.append(f'unresolved:{ph}')
                continue
            extra = self.cells(provider, '#power-domain-cells')
            out.append(provider.rsplit('/', 1)[-1] + ('' if not extra or extra == [0] else '+args'))
        return out


def parse(blob):
    if len(blob) < 40:
        raise ValueError('short device tree')
    (magic, total, off_struct, off_strings, _rsv, version, _last, _boot, size_strings,
     size_struct) = struct.unpack_from('>10I', blob)
    if magic != MAGIC or total > len(blob) or version < 17:
        raise ValueError('not a version 17 flattened device tree')
    strings = blob[off_strings:off_strings + size_strings]
    pos, end = off_struct, off_struct + size_struct
    stack, nodes = [], {}

    def path():
        return '/' + '/'.join(stack[1:]) if len(stack) > 1 else '/'

    while pos < end:
        (token,) = struct.unpack_from('>I', blob, pos)
        pos += 4
        if token == 1:
            stop = blob.index(b'\0', pos)
            stack.append(blob[pos:stop].decode('ascii', 'replace'))
            pos = (stop + 4) & ~3
            nodes.setdefault(path(), {})
        elif token == 2:
            if not stack:
                raise ValueError('unbalanced device tree')
            stack.pop()
        elif token == 3:
            length, nameoff = struct.unpack_from('>II', blob, pos)
            pos += 8
            name = strings[nameoff:strings.index(b'\0', nameoff)].decode('ascii', 'replace')
            nodes[path()][name] = bytes(blob[pos:pos + length])
            pos = (pos + length + 3) & ~3
        elif token == 4:
            continue
        elif token == 9:
            break
        else:
            raise ValueError(f'bad device tree token {token}')
    if stack:
        raise ValueError('unterminated device tree')
    return Tree(nodes)


def load(path):
    return parse(Path(path).read_bytes())


def live(root='/proc/device-tree', wanted=None):
    """Read the running tree. `wanted` limits the walk to node paths starting with those prefixes."""
    base = Path(root)
    nodes = {}
    for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
        rel = '/' + str(Path(dirpath).relative_to(base)) if Path(dirpath) != base else '/'
        rel = rel.replace('/.', '/') if rel == '/.' else rel
        if wanted and rel != '/' and not any(rel.startswith(w) or w.startswith(rel + '/') for w in wanted):
            dirnames[:] = []
            continue
        props = nodes.setdefault(rel, {})
        for name in filenames:
            try:
                props[name] = (Path(dirpath) / name).read_bytes()
            except OSError:
                pass
    return Tree(nodes)
