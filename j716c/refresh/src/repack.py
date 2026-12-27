#!/usr/bin/python3 -I
"""repack.py NAME OUTDIR: rebuild a package archive from its unmodified installed files and its pacman record. Used only
for the two rollback packages that no mirror keeps any more. The result is unsigned; its digest is recorded instead."""
import hashlib, io, subprocess as sp, sys, tarfile
from pathlib import Path
name, out = sys.argv[1], Path(sys.argv[2])
chk = sp.run(['pacman', '-Qkk', name], capture_output=True, text=True, env={'LC_ALL': 'C', 'PATH': '/usr/bin'})
if chk.returncode or '0 altered files' not in chk.stdout: raise SystemExit(f'{name}: installed files are altered or missing')
ver = sp.run(['pacman', '-Q', name], capture_output=True, text=True, check=True).stdout.split()[1]
rec = Path(f'/var/lib/pacman/local/{name}-{ver}'); d, key = {}, None
for line in (rec / 'desc').read_text().splitlines():
    if line.startswith('%') and line.endswith('%'): key = line.strip('%'); d[key] = []
    elif line: d[key].append(line)
info = [('pkgname', d['NAME']), ('pkgbase', d.get('BASE')), ('xdata', d.get('XDATA')), ('pkgver', d['VERSION']), ('pkgdesc', d.get('DESC')), ('url', d.get('URL')),
        ('builddate', d['BUILDDATE']), ('packager', d.get('PACKAGER')), ('size', d.get('SIZE')), ('arch', d['ARCH']), ('license', d.get('LICENSE')), ('replaces', d.get('REPLACES')),
        ('conflict', d.get('CONFLICTS')), ('provides', d.get('PROVIDES')), ('depend', d.get('DEPENDS')), ('optdepend', d.get('OPTDEPENDS'))]
if (rec / 'install').exists() or 'BACKUP' in d: raise SystemExit('package with a script or backup files: not handled')
text = ''.join(f'{k} = {v}\n' for k, vs in info for v in vs or []).encode()
files = sp.run(['pacman', '-Qlq', name], capture_output=True, text=True, check=True).stdout.splitlines()
dest = out / f"{name}-{ver.replace(':', '_')}-{d['ARCH'][0]}.pkg.tar.xz"
def own(t): t.uid = t.gid = 0; t.uname = t.gname = 'root'; return t
with tarfile.open(dest, 'w:xz', format=tarfile.PAX_FORMAT) as t:
    h = tarfile.TarInfo('.PKGINFO'); h.size = len(text); h.mode = 0o644; h.mtime = int(d['BUILDDATE'][0]); t.addfile(own(h), io.BytesIO(text))
    m = rec / 'mtree'
    if m.exists():
        b = m.read_bytes(); h = tarfile.TarInfo('.MTREE'); h.size = len(b); h.mode = 0o644; h.mtime = int(d['BUILDDATE'][0]); t.addfile(own(h), io.BytesIO(b))
    for f in files: t.add(f.rstrip('/'), arcname=f.strip('/'), recursive=False, filter=own)
print(hashlib.sha256(dest.read_bytes()).hexdigest(), dest)
