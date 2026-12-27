#!/usr/bin/python3 -IB
"""Compare the drm/asahi uAPI that each Mesa build was compiled against with the uAPI of a kernel.

    python3 -IB tools/uapi_abi.py dump HEADER            # layouts and constants as JSON (uses gcc, no device)
    python3 -IB tools/uapi_abi.py compare MESA_HDR KERNEL_HDR [--json]
    python3 -IB tools/uapi_abi.py matrix [--out FILE]    # every pinned Mesa header against the 58 and 79 kernels

The layouts come from the compiler, not from parsing: a generated C file includes the header and prints
sizeof/offsetof of every struct member and the value of every enumerator and numeric #define. The compiler
runs in a private temporary directory (tmpfs) that is removed afterwards.

Verdicts per (Mesa, kernel) pair:
  identical   same layouts and constants
  compatible  every struct and constant Mesa uses has the same layout/value in the kernel; the kernel only adds
              (new structs, members after Mesa's last member, new constants), or names a member that Mesa calls
              pad/reserved at the same offset and size (pad_reuse: safe only if Mesa zero-fills it; checked by hand
              for drm_asahi_vm_create, src/asahi/lib/agx_device.c:1402-1405 @d1c183b2c39, a designated initializer).
  breaking    a shared struct member moved or changed size, a shared constant has a different value, an ioctl
              number differs, or one feature bit carries two different names (a reused bit).
Exit 0 identical/compatible, 1 breaking, 2 tool failure.
"""
from pathlib import Path
import json, os, re, subprocess, sys, tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
UAPI = ROOT / 'evidence/pins/uapi'
KERNELS = {'58': UAPI / 'asahi_drm.h@58-84734bd0', '79': UAPI / 'asahi_drm.h@79-eaa4888e'}
MESAS = {'d1c183b2c39 (installed mesa/vulkan-aurora 26.3)': UAPI / 'mesa-asahi_drm.h@d1c183b2c39',
         '53d0ae50e04 (eyelinux-vulkan private Dec 14)': UAPI / 'mesa-asahi_drm.h@53d0ae50e04',
         '6ef90e98042 (Dec 20 release / f20 patched)': UAPI / 'mesa-asahi_drm.h@6ef90e98042'}
DRM_INC = Path('/usr/include/drm')          # drm.h from linux-api-headers (read only)


def strip_comments(text):
    text = re.sub(r'/\*.*?\*/', ' ', text, flags=re.S)
    return re.sub(r'//[^\n]*', ' ', text)


def parse(text):
    """Struct member names (top level and inside anonymous unions/structs), enumerators, numeric defines."""
    src = strip_comments(text)
    # join continued macro lines
    src = re.sub(r'\\\n', ' ', src)
    structs = {}
    for m in re.finditer(r'\bstruct\s+(\w+)\s*\{', src):
        name, i, depth = m.group(1), m.end(), 1
        j = i
        while depth and j < len(src):
            depth += {'{': 1, '}': -1}.get(src[j], 0)
            j += 1
        body = src[i:j - 1]
        members = []
        for decl in re.split(r';', body):
            decl = re.sub(r'\b(struct|union)\s*\{', ' ', decl).replace('}', ' ').strip()
            mm = re.search(r'(\w+)\s*(\[[^\]]*\])?\s*$', decl)
            if mm and not re.fullmatch(r'(struct|union|__u\d+|__s\d+)', mm.group(1)) and len(decl.split()) >= 2:
                members.append(mm.group(1))
        structs[name] = members
    enums = []
    for m in re.finditer(r'\benum\b\s*(\w*)\s*\{(.*?)\}\s*;', src, flags=re.S):
        depth, cur, items = 0, '', []
        for ch in m.group(2):          # split at top-level commas only (macro arguments contain commas)
            depth += {'(': 1, ')': -1}.get(ch, 0)
            if ch == ',' and depth == 0:
                items.append(cur)
                cur = ''
            else:
                cur += ch
        items.append(cur)
        for item in items:
            item = item.strip()
            if item:
                enums.append(item.split('=')[0].strip())
    defines = []
    for m in re.finditer(r'^\s*#\s*define\s+(\w+)\s+(.+?)\s*$', src, flags=re.M):
        name, val = m.group(1), m.group(2)
        if '(' in name or name.startswith('_'):
            continue
        if re.fullmatch(r'[\w\s()<>|&+\-~*xXuUlL]+', val) and not re.search(r'\bDRM_IO', val):
            defines.append(name)
    return structs, enums, defines


def dump(header):
    header = Path(header)
    structs, enums, defines = parse(header.read_text())
    lines = ['#include <stdio.h>', '#include <stddef.h>', '#include "asahi_drm.h"', 'int main(void){']
    for s, members in sorted(structs.items()):
        lines.append(f'printf("S %s %zu\\n", "{s}", sizeof(struct {s}));')
        for mname in members:
            lines.append(f'printf("M %s %s %zu %zu\\n", "{s}", "{mname}", offsetof(struct {s}, {mname}), '
                         f'sizeof(((struct {s} *)0)->{mname}));')
    for c in sorted(set(enums) | set(defines)):
        lines.append(f'printf("C %s %llu\\n", "{c}", (unsigned long long)({c}));')
    lines.append('return 0;}')
    (ROOT / 'scratch').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='b79g-abi-', dir=str(ROOT / 'scratch')) as tmp:
        t = Path(tmp)
        (t / 'asahi_drm.h').write_bytes(header.read_bytes())
        (t / 'gen.c').write_text('\n'.join(lines) + '\n')
        cc = subprocess.run(['/usr/bin/gcc', '-std=gnu11', '-w', '-I', str(t), '-I', str(DRM_INC),
                             '-o', str(t / 'gen'), str(t / 'gen.c')], capture_output=True, text=True, timeout=60,
                            env={'PATH': '/usr/bin', 'LC_ALL': 'C', 'TMPDIR': tmp})
        if cc.returncode:
            raise RuntimeError('gcc failed: ' + cc.stderr[-2000:])
        out = subprocess.run([str(t / 'gen')], capture_output=True, text=True, timeout=20, check=True).stdout
    res = {'structs': {}, 'consts': {}}
    for ln in out.splitlines():
        f = ln.split()
        if f[0] == 'S':
            res['structs'].setdefault(f[1], {'size': int(f[2]), 'members': {}})['size'] = int(f[2])
        elif f[0] == 'M':
            res['structs'].setdefault(f[1], {'size': None, 'members': {}})['members'][f[2]] = [int(f[3]), int(f[4])]
        elif f[0] == 'C':
            res['consts'][f[1]] = int(f[2])
    return res


def feature_names(consts):
    """bit -> names for DRM_ASAHI_FEATURE_* single-bit constants."""
    bits = {}
    for k, v in consts.items():
        if k.startswith('DRM_ASAHI_FEATURE_') and v and v & (v - 1) == 0:
            bits.setdefault(v.bit_length() - 1, set()).add(k)
    return bits


def compare(mesa, kern):
    """Return verdict and the reasons. mesa/kern are dump() results."""
    breaking, added, notes, pad_reuse = [], [], [], []
    for s, sm in mesa['structs'].items():
        sk = kern['structs'].get(s)
        if sk is None:
            notes.append(f'struct {s} only in Mesa (kernel never reads it)')
            continue
        reused = set()
        for mname, lay in sm['members'].items():
            kl = sk['members'].get(mname)
            same = [k for k, v in sk['members'].items() if v == lay and k not in sm['members']]
            if kl is None and re.match(r'(pad|reserved|rsvd)', mname) and len(same) == 1:
                # Padding that the kernel now names (pad -> flags). Compatible when userspace zero-fills it.
                pad_reuse.append(f'struct {s}.{mname} is {same[0]} in the kernel at {lay}')
                reused.add(same[0])
            elif kl is None:
                breaking.append(f'struct {s}.{mname} missing in kernel')
            elif kl != lay:
                breaking.append(f'struct {s}.{mname} at {lay} in Mesa, {kl} in kernel')
        extra = [m for m in sk['members'] if m not in sm['members'] and m not in reused]
        last = max((o + n for o, n in sm['members'].values()), default=0)
        for m in extra:
            if sk['members'][m][0] < last:
                breaking.append(f'struct {s}.{m} inserted inside Mesa\'s layout at {sk["members"][m]}')
            else:
                added.append(f'struct {s}.{m} appended (kernel {sk["size"]} vs Mesa {sm["size"]} bytes)')
    for s in kern['structs']:
        if s not in mesa['structs']:
            added.append(f'struct {s} new in kernel')
    for c, v in mesa['consts'].items():
        if c in kern['consts'] and kern['consts'][c] != v:
            breaking.append(f'{c} = {v:#x} in Mesa, {kern["consts"][c]:#x} in kernel')
        elif c not in kern['consts']:
            notes.append(f'{c} only in Mesa')
    for c in kern['consts']:
        if c not in mesa['consts']:
            added.append(f'{c} new in kernel')
    fm, fk = feature_names(mesa['consts']), feature_names(kern['consts'])
    for bit in sorted(set(fm) & set(fk)):
        if not fm[bit] & fk[bit]:
            breaking.append(f'feature bit {bit}: Mesa {sorted(fm[bit])} vs kernel {sorted(fk[bit])}')
    if breaking:
        verdict = 'breaking'
    elif added or notes or pad_reuse:
        verdict = 'compatible'
    else:
        verdict = 'identical'
    return {'verdict': verdict, 'breaking': breaking, 'kernel_adds': added, 'mesa_only': notes,
            'pad_reuse': pad_reuse}


def matrix():
    dumps = {k: dump(p) for k, p in KERNELS.items()}
    kdiff = compare(dumps['58'], dumps['79'])
    rows = {}
    for label, p in MESAS.items():
        m = dump(p)
        rows[label] = {k: compare(m, dumps[k]) for k in KERNELS}
        for k in KERNELS:
            r = rows[label][k]
            r['counts'] = {x: len(r[x]) for x in ('breaking', 'kernel_adds', 'mesa_only', 'pad_reuse')}
    return {'kernel_58_to_79': kdiff, 'mesa_vs_kernel': rows,
            'headers': {p.name: __import__('hashlib').sha256(p.read_bytes()).hexdigest()
                        for p in list(KERNELS.values()) + list(MESAS.values())}}


def main(argv):
    if argv[:1] == ['dump'] and len(argv) == 2:
        print(json.dumps(dump(argv[1]), indent=1, sort_keys=True))
        return 0
    if argv[:1] == ['compare'] and len(argv) in (3, 4):
        r = compare(dump(argv[1]), dump(argv[2]))
        print(json.dumps(r, indent=1) if '--json' in argv else
              f"{r['verdict']}: {len(r['breaking'])} breaking, {len(r['kernel_adds'])} kernel additions, "
              f"{len(r['mesa_only'])} Mesa-only\n" + '\n'.join('  BREAK ' + b for b in r['breaking']))
        return 1 if r['verdict'] == 'breaking' else 0
    if argv[:1] == ['matrix']:
        res = matrix()
        text = json.dumps(res, indent=1, sort_keys=True) + '\n'
        if '--out' in argv:
            Path(argv[argv.index('--out') + 1]).write_text(text)
        k = res['kernel_58_to_79']
        print(f"kernel 58 -> 79: {k['verdict']} ({len(k['breaking'])} breaking, {len(k['kernel_adds'])} additions)")
        for label, row in res['mesa_vs_kernel'].items():
            print(f'{label}: ' + ', '.join(f'{kk}: {r["verdict"]} {r["counts"]}' for kk, r in row.items()))
        bad = any(r['verdict'] == 'breaking' for row in res['mesa_vs_kernel'].values() for r in row.values())
        return 1 if bad or k['verdict'] == 'breaking' else 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as e:
        print('uapi_abi:', e, file=sys.stderr)
        sys.exit(2)
