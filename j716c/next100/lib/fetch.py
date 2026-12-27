#!/usr/bin/python3 -IB
"""Fetch the signed release files of build 100 by exact name and digest. Digests: release list saved in dl/github/releases-p1.json (GitHub API, December 26).
The kernel source is pinned by the package recipe (alarm-aurora 70498a3, PKGBUILD _sha256)."""
import hashlib, json, pathlib, subprocess, sys
HERE = pathlib.Path(__file__).resolve().parent.parent / 'dl'
TAG = 'testing-20261225.10'
WANT = {'pkg': ['linux-aurora-7.3.0.aurora1-100-aarch64.pkg.tar.xz', 'aurora-userpages-7.3.0.aurora1-100-aarch64.pkg.tar.xz'],
        'headers': ['linux-aurora-headers-7.3.0.aurora1-100-aarch64.pkg.tar.xz']}
SOURCE = ('https://codeload.github.com/aurora-silicon/linux/tar.gz/1ce5def3908e21552866975449f133e45f7e7183', 'linux-100.tar.gz',
          '273f343d16ac2065d9fe7f727e559ec8dfc6b9345aac58ca855398eb0fb9fb6b')
rel = {r['tag_name']: {a['name']: a for a in r['assets']} for r in json.loads((HERE / 'github/releases-p1.json').read_bytes())}
def get(url, out, limit):
    if not out.exists():
        part = pathlib.Path(str(out) + '.part')
        subprocess.run(['/usr/bin/curl', '-fsSL', '--proto', '=https', '--max-filesize', str(limit), '-A', 'curl', '-o', str(part), url], check=True); part.rename(out)
    return hashlib.sha256(out.read_bytes()).hexdigest()
def ok(got, want, out):
    if got != want: out.rename(str(out) + '.BAD'); sys.exit(f'STOP {out.name}: digest {got}, expected {want}')
    print('ok', got, out.name)
for group in sys.argv[1:]:
    if group == 'source': out = HERE / 'source' / SOURCE[1]; ok(get(SOURCE[0], out, 400_000_000), SOURCE[2], out); continue
    for n in WANT[group]:
        for name in (n, n + '.sig'):
            a = rel[TAG][name]; out = HERE / group / name
            ok(get(f'https://github.com/aurora-silicon/alarm-aurora/releases/download/{TAG}/{name}', out, a['size'] + 1), a['digest'].removeprefix('sha256:'), out)
            if out.stat().st_size != a['size']: sys.exit(f'STOP {name}: size')
