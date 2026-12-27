#!/usr/bin/python3 -I
"""Fetch one Arch Linux ARM package, verify it with the system's packaged keyring and unpack it privately.

Nothing is installed and the system keyring is only read. Archives land in summit/graphics/dist/arch,
trees in summit/graphics/bin/sys/<name>-<version>. Usage:

  python3 -I -B src/archpkg.py fetch REPO NAME     # e.g. extra libdisplay-info
  python3 -I -B src/archpkg.py verify DIR
"""
from pathlib import Path
import base64, hashlib, json, os, re, subprocess as sp, sys, tarfile, tempfile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist' / 'arch'
SYS = ROOT / 'bin' / 'sys'
MIRROR = 'https://arm-mirror.omarchy.org/aarch64/'
RING = Path('/usr/share/pacman/keyrings')
KEY = '68B3537F39A313B3E574D06777193F152BDBE6A6'  # Arch Linux ARM Build System


def need(ok, msg):
    if not ok:
        raise SystemExit('refused: ' + msg)


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def curl(url, out, limit):
    sp.run(['/usr/bin/curl', '--disable', '--proto', '=https', '--proto-redir', '=https', '--fail', '--silent',
            '--show-error', '--location', '--retry', '2', '--connect-timeout', '15', '--max-time', '900',
            '--max-filesize', str(limit), '--output', str(out), url], check=True, timeout=1000, stdin=sp.DEVNULL)


def database(repo):
    need(repo in ('core', 'extra', 'alarm'), 'repo')
    DIST.mkdir(parents=True, exist_ok=True)
    db = DIST / (repo + '.db')
    if not db.exists():
        with tempfile.TemporaryDirectory(dir=DIST) as t:
            tmp = Path(t) / 'db'
            curl(MIRROR + repo + '/' + repo + '.db', tmp, 64 << 20)
            os.link(tmp, db)
    return db


def query(db, name):
    with tarfile.open(db) as f:
        for it in f:
            if it.name.endswith('/desc') and it.name.split('/')[0].rsplit('-', 2)[0] == name:
                d = dict(s.split('\n', 1) for s in f.extractfile(it).read().decode().strip().split('\n\n'))
                need(d['%NAME%'] == name, 'name mismatch')
                return d
    raise SystemExit('not found: ' + name)


def gpgv(home, archive, sig):
    need(KEY in (RING / 'archlinuxarm-trusted').read_text() and KEY not in (RING / 'archlinuxarm-revoked').read_text(),
         'keyring trust changed')
    db = RING / 'archlinuxarm.gpg'
    if db.read_bytes().startswith(b'-----BEGIN PGP'):
        dest = home / 'ring.gpg'
        sp.run(['/usr/bin/gpg', '--no-options', '--homedir', home, '--batch', '--no-autostart', '--output', dest,
                '--dearmor', db], timeout=20, check=True)
        db = dest
    p = sp.run(['/usr/bin/gpgv', '--homedir', home, '--status-fd', '1', '--keyring', db, '-', archive],
               input=sig, stdout=sp.PIPE, stderr=sp.PIPE, timeout=60)
    valid = [s.split() for s in p.stdout.decode().splitlines() if s.startswith('[GNUPG:] VALIDSIG ')]
    need(p.returncode == 0 and len(valid) == 1 and KEY in (valid[0][2], valid[0][-1]), 'signature')


def fetch(repo, name):
    os.umask(0o077)
    need(os.getuid() == os.geteuid() != 0, 'user only')
    d = query(database(repo), name)
    fn = d['%FILENAME%']
    need(re.fullmatch(r'[A-Za-z0-9+\-:._]+-(aarch64|any)\.pkg\.tar\.(xz|zst)', fn) and fn.startswith(name + '-'),
         'filename')
    size, pin = int(d['%CSIZE%']), d['%SHA256SUM%']
    need(0 < size < 300e6 and re.fullmatch('[0-9a-f]{64}', pin), 'size or digest')
    dest = SYS / fn.split('.pkg.tar')[0]
    if dest.exists():
        print('present', dest)
        return dest
    archive = DIST / fn
    if not archive.exists():
        with tempfile.TemporaryDirectory(dir=DIST) as t:
            tmp = Path(t) / 'a'
            curl(MIRROR + repo + '/' + fn, tmp, size + 1)
            need(tmp.stat().st_size == size and sha(tmp) == pin, 'payload mismatch')
            os.link(tmp, archive)
    need(sha(archive) == pin, 'cached mismatch')
    SYS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SYS) as t:
        work = Path(t)
        if '%PGPSIG%' in d:
            sig = base64.b64decode(d['%PGPSIG%'], validate=True)
        else:
            curl(MIRROR + repo + '/' + fn + '.sig', work / 'sig', 65536)
            sig = (work / 'sig').read_bytes()
        gpgv(work, archive, sig)
        tree = work / 'tree'
        tree.mkdir()
        sp.run(['/usr/bin/bsdtar', '-xf', archive, '-C', tree, '--no-same-owner', '--no-same-permissions',
                '--no-xattrs', 'usr'], check=True, timeout=300)
        files = {str(p.relative_to(tree)): sha(p) for p in sorted(tree.rglob('*')) if p.is_file() and not p.is_symlink()}
        links = {str(p.relative_to(tree)): os.readlink(p) for p in sorted(tree.rglob('*')) if p.is_symlink()}
        need(files, 'empty package')
        (tree / 'verified.json').write_text(json.dumps(dict(name=name, repo=repo, url=MIRROR + repo + '/' + fn,
                                                            package=pin, key=KEY, files=files, links=links),
                                                       indent=1) + '\n')
        for p in sorted(tree.rglob('*'), reverse=True):
            if not p.is_symlink():
                p.chmod(0o500 if p.is_dir() else (0o500 if os.access(p, os.X_OK) else 0o400))
        tree.chmod(0o700)
        tree.rename(dest)
    print('verified', fn, len(files), 'files', flush=True)
    return dest


def verify(d):
    d = Path(d).resolve()
    need(d.parent == SYS.resolve(), 'not a private package tree')
    rec = json.loads((d / 'verified.json').read_bytes())
    bad = [k for k, h in rec['files'].items() if not (d / k).is_file() or sha(d / k) != h]
    need(not bad, 'changed: ' + ', '.join(bad[:5]))
    print('ok', d.name, len(rec['files']), 'files')


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == 'fetch':
        fetch(a[1], a[2])
    elif len(a) == 2 and a[0] == 'verify':
        verify(a[1])
    else:
        raise SystemExit(__doc__)
