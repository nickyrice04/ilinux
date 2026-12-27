"""Semantic comparison of two J716c device trees for power, clock and device behaviour.

Raw byte diffs of DTBs are dominated by phandle renumbering, which is a false
positive: the same domain gets a new number. Every reference property below is
resolved to the target node's label (or path) together with its specifier
cells before comparing.
"""
from collections import OrderedDict

from fdt import cells, phandles, status_ok, strings, text

# property -> name of the provider's #cells property (None: bare phandle list)
REF_PROPS = OrderedDict([
    ('power-domains', '#power-domain-cells'),
    ('clocks', '#clock-cells'),
    ('assigned-clocks', '#clock-cells'),
    ('assigned-clock-parents', '#clock-cells'),
    ('resets', '#reset-cells'),
    ('iommus', '#iommu-cells'),
    ('mboxes', '#mbox-cells'),
    ('phys', '#phy-cells'),
    ('dmas', '#dma-cells'),
    ('pwms', '#pwm-cells'),
    ('sound-dai', '#sound-dai-cells'),
    ('mux-controls', '#mux-control-cells'),
    ('interrupt-parent', None),
    ('remote-endpoint', None),
    ('nvmem-cells', None),
    ('msi-parent', '#msi-cells'),
])
PM_FLAGS = ('apple,always-on', 'apple,firmware-owned', 'apple,no-auto-pm', 'apple,min-state')
PM_DEVICE_PROPS = ('apple,keep-live-across-sleep', 'apple,sleep-wakeup-path', 'apple,clock-protection',
                   'apple,fast-die-effort', 'apple,pmp', 'apple,firmware-owned', 'wakeup-source',
                   'apple,always-on')


def node_name(nodes, path):
    props = nodes.get(path, {})
    lab = text(props.get('label', b'')) if 'label' in props else ''
    return lab or path


def resolve(nodes, ph, val, cells_prop):
    """Turn a phandle+specifier list into ['target-label:arg,arg', ...]. Unknown phandles stay visible."""
    vals = cells(val)
    out, i = [], 0
    while i < len(vals):
        target = ph.get(vals[i])
        i += 1
        if target is None:
            out.append(f'?{vals[i-1]}')
            continue
        n = 0
        if cells_prop:
            n = (cells(nodes[target].get(cells_prop, b'')) or [0])[0]
            if cells_prop == '#msi-cells' and cells_prop not in nodes[target]:
                n = 0
        args = vals[i:i + n]
        i += n
        name = node_name(nodes, target)
        out.append(name + (':' + ','.join(str(a) for a in args) if args else ''))
    return out


def gpio_ref(nodes, ph, val):
    vals = cells(val)
    out, i = [], 0
    while i < len(vals):
        target = ph.get(vals[i])
        i += 1
        if target is None:
            out.append(f'?{vals[i-1]}')
            continue
        n = (cells(nodes[target].get('#gpio-cells', b'')) or [2])[0]
        out.append(node_name(nodes, target) + ':' + ','.join(str(a) for a in vals[i:i + n]))
        i += n
    return out


class Tree:
    def __init__(self, nodes):
        self.nodes = nodes
        self.ph = phandles(nodes)

    def domains(self):
        """pmgr power states keyed by node path suffix (stable across builds: block@reg)."""
        out = {}
        for path, props in self.nodes.items():
            if 'pmgr-pwrstate' not in ' '.join(strings(props.get('compatible', b''))):
                continue
            key = '/'.join(path.split('/')[-2:])
            rec = {
                'label': text(props.get('label', b'')),
                'enabled': status_ok(props),
                'parents': resolve(self.nodes, self.ph, props['power-domains'], '#power-domain-cells')
                if 'power-domains' in props else [],
            }
            for f in PM_FLAGS:
                if f in props:
                    v = cells(props[f])
                    rec[f.split(',', 1)[1]] = v[0] if v else True
            out[key] = rec
        return out

    def floors(self):
        out = {}
        for path, props in self.nodes.items():
            if 'apple,rail' in props or 'apple,level' in props:
                out[path] = {'label': text(props.get('label', b'')),
                             'rail': (cells(props.get('apple,rail', b'')) or [None])[0],
                             'level': (cells(props.get('apple,level', b'')) or [None])[0]}
        return out

    def devices(self):
        """Every node with a compatible, outside the pmgr itself: status, resolved refs, PM props."""
        out = {}
        for path, props in self.nodes.items():
            comp = strings(props.get('compatible', b''))
            if not comp or 'pmgr-pwrstate' in ' '.join(comp):
                continue
            rec = {'compatible': comp[0], 'enabled': status_ok(props)}
            for p, cp in REF_PROPS.items():
                if p in props:
                    rec[p] = resolve(self.nodes, self.ph, props[p], cp)
            for p in props:
                if p.endswith('-supply') and len(props[p]) == 4:
                    rec[p] = resolve(self.nodes, self.ph, props[p], None)
                elif p.endswith('-gpios') or p == 'gpios':
                    rec[p] = gpio_ref(self.nodes, self.ph, props[p])
            for p in PM_DEVICE_PROPS:
                if p in props:
                    v = cells(props[p])
                    rec[p] = v if v else True
            if 'clock-frequency' in props:
                rec['clock-frequency'] = cells(props['clock-frequency'])
            if 'power-domain-names' in props:
                rec['power-domain-names'] = strings(props['power-domain-names'])
            out[path] = rec
        return out

    def thermal(self):
        out = {}
        for path, props in self.nodes.items():
            if not path.startswith('/thermal-zones/'):
                continue
            rec = {}
            for k, v in props.items():
                if k == 'phandle':
                    continue
                if k in ('cooling-device',):
                    rec[k] = resolve(self.nodes, self.ph, v, '#cooling-cells')
                elif k in ('thermal-sensors', 'trip'):
                    rec[k] = resolve(self.nodes, self.ph, v, '#thermal-sensor-cells' if k != 'trip' else None)
                elif k == 'type':
                    rec[k] = text(v)
                else:
                    rec[k] = [c if c < 0x80000000 else c - 0x100000000 for c in cells(v)] or text(v)
            out[path] = rec
        return out

    def hwmon(self):
        out = {}
        for path, props in self.nodes.items():
            if '/hwmon/' not in path or 'apple,key-id' not in props:
                continue
            key = text(props['apple,key-id'])
            out[key] = {'node': path.rsplit('/', 1)[-1], 'label': text(props.get('label', b''))}
        return out

    def clock_providers(self):
        out = {}
        for path, props in self.nodes.items():
            if '#clock-cells' in props:
                rec = {'compatible': text(props.get('compatible', b'')), 'enabled': status_ok(props)}
                if 'clock-frequency' in props:
                    rec['clock-frequency'] = cells(props['clock-frequency'])
                if 'clock-output-names' in props:
                    rec['outputs'] = strings(props['clock-output-names'])
                out[path] = rec
        return out


def dict_diff(a, b):
    """Changes between two {key: record} maps: added, removed, changed{key: {field: [old, new]}}."""
    added = sorted(set(b) - set(a))
    removed = sorted(set(a) - set(b))
    changed = {}
    for k in sorted(set(a) & set(b)):
        ra, rb = a[k], b[k]
        fields = {}
        for f in sorted(set(ra) | set(rb)):
            if ra.get(f) != rb.get(f):
                fields[f] = [ra.get(f), rb.get(f)]
        if fields:
            changed[k] = fields
    return {'added': added, 'removed': removed, 'changed': changed}


def raw_ref_changes(na, nb):
    """How many reference properties differ byte-wise: the naive diff's false positives."""
    n = 0
    for p in set(na) & set(nb):
        for k in REF_PROPS:
            if k in na[p] and k in nb[p] and na[p][k] != nb[p][k]:
                n += 1
    return n


def compare(na, nb):
    ta, tb = Tree(na), Tree(nb)
    dev = dict_diff(ta.devices(), tb.devices())
    semantic_ref_changes = sum(1 for k, f in dev['changed'].items() for p in f if p in REF_PROPS)
    return OrderedDict([
        ('domains', dict_diff(ta.domains(), tb.domains())),
        ('floors', dict_diff(ta.floors(), tb.floors())),
        ('devices', dev),
        ('clock_providers', dict_diff(ta.clock_providers(), tb.clock_providers())),
        ('thermal', dict_diff(ta.thermal(), tb.thermal())),
        ('hwmon', dict_diff(ta.hwmon(), tb.hwmon())),
        ('phandle_noise', {'raw_reference_changes': raw_ref_changes(na, nb),
                           'semantic_reference_changes': semantic_ref_changes}),
    ])
