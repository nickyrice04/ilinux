#!/usr/bin/python3 -IB
"""Hash inventory of the private runtime trees out/stock and out/cand.

  inventory.py show VARIANT          print the recorded inventory
  inventory.py verify VARIANT        re-hash out/VARIANT against evidence/inventory-VARIANT.json (exit 0/1)
  inventory.py diff                  stock vs cand: the identical-control rule (exit 0 holds, 1 broken)
  inventory.py system                compare both against the installed /usr/lib Mesa files (information)

An inventory lists every file and symbolic link: sha256, size, mode, link target, and for ELF objects the
SONAME, NEEDED, RPATH/RUNPATH, GNU build-id, compiler (.comment) and whether the private version tag is
embedded. The identical-control rule: the two trees have the same file list and link targets, the same ELF
dependency metadata, and identical bytes everywhere except the library that compiles the patched files
(libgallium-*.so), which must differ.
"""
import hashlib
import json
import os
import re
import subprocess as sp
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

TAG = b'git-d1c183b2c3+glfix'
PATCHED_LIB = re.compile(r'^usr/lib/libgallium-[0-9][^/]*\.so$')


def elf_info(p):
    with open(p, 'rb') as f:
        if f.read(4) != b'\x7fELF':
            return None
    d = sp.run(['readelf', '-W', '-d', '-n', '-p', '.comment', str(p)], capture_output=True, text=True,
               env={'PATH': '/usr/bin', 'LC_ALL': 'C'}).stdout
    pick = lambda kind: [l.split('[', 1)[1].split(']', 1)[0] for l in d.splitlines() if f'({kind})' in l]
    bid = re.search(r'Build ID: ([0-9a-f]+)', d)
    comment = sorted(set(re.findall(r'\]\s+(GCC: .*|clang version .*)', d)))
    return dict(soname=pick('SONAME'), needed=pick('NEEDED'), rpath=pick('RPATH'), runpath=pick('RUNPATH'),
                build_id=bid.group(1) if bid else None, comment=comment, tag=TAG in Path(p).read_bytes())


def scan(root):
    files = {}
    for dp, dn, fn in os.walk(root):
        dn.sort()
        for n in sorted(fn):
            p = Path(dp) / n
            rel = str(p.relative_to(root))
            if p.is_symlink():
                files[rel] = dict(link=os.readlink(p))
                continue
            st = os.stat(p)
            rec = dict(sha256=C.sha(p), size=st.st_size, exec=bool(st.st_mode & 0o100))
            e = elf_info(p)
            if e:
                rec['elf'] = e
            files[rel] = rec
    return files


def digest(files):
    flat = {k: v.get('sha256') or ('link:' + v['link']) for k, v in files.items()}
    return hashlib.sha256(json.dumps(flat, sort_keys=True).encode()).hexdigest()


def path(variant):
    return C.EVIDENCE / f'inventory-{variant}.json'


def write(variant):
    files = scan(C.OUT / variant)
    inv = dict(variant=variant, root=f'out/{variant}', mesa=C.MESA_COMMIT, files=files, digest=digest(files))
    C.dump(path(variant), inv)
    return inv


def load(variant):
    return json.loads(path(variant).read_text())


def verify(variant, quick=False):
    """Problems (empty list: the tree is exactly the inventory). quick skips ELF parsing."""
    inv = load(variant)
    root = C.OUT / variant
    problems = []
    seen = set()
    for dp, dn, fn in os.walk(root):
        for n in fn:
            seen.add(str((Path(dp) / n).relative_to(root)))
    for extra in sorted(seen - set(inv['files'])):
        problems.append(f'unexpected file {extra}')
    for rel, rec in inv['files'].items():
        p = root / rel
        if 'link' in rec:
            if not p.is_symlink() or os.readlink(p) != rec['link']:
                problems.append(f'link changed {rel}')
        elif p.is_symlink() or not p.is_file():
            problems.append(f'missing {rel}')
        elif C.sha(p) != rec['sha256']:
            problems.append(f'hash changed {rel}')
        elif os.stat(p).st_mode & 0o222:
            problems.append(f'writable {rel}')
    if not quick and digest(inv['files']) != inv['digest']:
        problems.append('inventory digest does not match its own file list')
    return problems


def diff(a, b):
    """The identical-control rule for inventories a (stock) and b (cand). Returns (ok, report)."""
    fa, fb = a['files'], b['files']
    rep = dict(only_stock=sorted(set(fa) - set(fb)), only_cand=sorted(set(fb) - set(fa)), differ=[], same=0,
               problems=[])
    for rel in sorted(set(fa) & set(fb)):
        x, y = fa[rel], fb[rel]
        if x == y:
            rep['same'] += 1
            continue
        rep['differ'].append(rel)
        if 'link' in x or 'link' in y:
            rep['problems'].append(f'link differs: {rel}')
            continue
        ex, ey = x.get('elf') or {}, y.get('elf') or {}
        for k in ('soname', 'needed', 'rpath', 'runpath', 'comment', 'tag'):
            if ex.get(k) != ey.get(k):
                rep['problems'].append(f'{rel}: {k} differs')
        if not PATCHED_LIB.match(rel):
            rep['problems'].append(f'{rel} differs but does not compile the patched files')
    if rep['only_stock'] or rep['only_cand']:
        rep['problems'].append('file lists differ')
    patched = [r for r in rep['differ'] if PATCHED_LIB.match(r)]
    if len(patched) != 1:
        rep['problems'].append(f'expected exactly one differing libgallium, got {patched}')
    for inv in (a, b):
        for rel, rec in inv['files'].items():
            e = rec.get('elf')
            if e and (e['rpath'] or e['runpath']):
                rep['problems'].append(f"{inv['variant']}:{rel} has RPATH/RUNPATH (routing would bypass the launcher)")
        g = [r for r in inv['files'] if PATCHED_LIB.match(r)]
        if len(g) != 1 or not inv['files'][g[0]].get('elf', {}).get('tag'):
            rep['problems'].append(f"{inv['variant']}: libgallium without the private version tag")
    return not rep['problems'], rep


def system_compare(inv):
    """Which private files have an installed counterpart, and whether the bytes match (information only)."""
    out = {}
    for rel, rec in inv['files'].items():
        sysp = Path('/') / rel
        if 'link' in rec or not sysp.is_file():
            continue
        out[rel] = 'identical to installed' if C.sha(sysp) == rec['sha256'] else 'differs from installed'
    return out


def main(argv):
    cmd = argv[0] if argv else ''
    if cmd == 'show' and len(argv) == 2:
        print(json.dumps(load(argv[1]), indent=1))
    elif cmd == 'verify' and len(argv) == 2:
        p = verify(argv[1])
        print('verified' if not p else '\n'.join(p))
        sys.exit(1 if p else 0)
    elif cmd == 'diff':
        ok, rep = diff(load('stock'), load('cand'))
        rep['ok'] = ok
        C.dump(C.EVIDENCE / 'inventory-diff.json', rep)
        print(json.dumps(rep, indent=1))
        sys.exit(0 if ok else 1)
    elif cmd == 'system':
        print(json.dumps({v: system_compare(load(v)) for v in C.VARIANTS}, indent=1))
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
