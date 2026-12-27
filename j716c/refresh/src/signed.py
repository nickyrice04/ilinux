#!/usr/bin/python3 -I
"""Fetch, verify and privately unpack signed Aurora packages for per-process tests.

Nothing is installed. No package hooks run. The system keyring is not touched.
Every file lands under summit/rollout/refresh/pkg (archives and trees). Adapted from summit/graphics/src/signed.py.

  python3 -I -B src/signed.py fetch TAG NAME [NAME ...]   # e.g. testing-20261221.5 vulkan-aurora mesa-aurora
  python3 -I -B src/signed.py verify DIR                     # recheck every unpacked file against its receipt
"""
from pathlib import Path
import hashlib, json, os, re, subprocess as sp, sys, tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / 'pkg' / 'archives'
SYS = ROOT / 'lab' / 'bin' / 'sys'
# Same publisher key the earlier lab pinned (parity/dist/aurora/aurora.key), copied read-only.
KEY_SRC = ROOT.parents[2] / 'parity' / 'dist' / 'aurora' / 'aurora.key'
KEY_SHA = '61958de67d68a099bb73075da94b244223d811a80e65edd512403a147734236d'
SIGNER = 'A33623FB30665BEFAA0FFB6DE35EC749219B20F7'
API = 'https://api.github.com/repos/aurora-silicon/alarm-aurora/releases/tags/'
DL = 'https://github.com/aurora-silicon/alarm-aurora/releases/download/'


def need(ok, msg):
    if not ok:
        raise SystemExit('refused: ' + msg)


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def curl(url, out, limit):
    need(url.startswith('https://'), 'https only')
    sp.run(['/usr/bin/curl', '--disable', '--proto', '=https', '--proto-redir', '=https', '--max-redirs', '6',
            '--fail', '--silent', '--show-error', '--location', '--connect-timeout', '15', '--max-time', '1500',
            '--retry', '2', '--max-filesize', str(limit), '--output', str(out), url],
           check=True, timeout=1600, stdin=sp.DEVNULL)


def release(tag):
    need(re.fullmatch(r'testing-\d{8}\.\d+', tag), 'tag')
    DIST.mkdir(parents=True, exist_ok=True)
    meta = DIST / (tag + '.json')
    if not meta.exists():
        with tempfile.TemporaryDirectory(dir=DIST) as t:
            part = Path(t) / 'r.json'
            curl(API + tag, part, 4 << 20)
            os.link(part, meta)
    r = json.loads(meta.read_bytes())
    need(r['tag_name'] == tag, 'release identity')
    return r, meta


def key():
    need(sha(KEY_SRC) == KEY_SHA, 'signing key changed')
    return KEY_SRC


def fetch(tag, names):
    os.umask(0o077)
    need(os.getuid() == os.geteuid() != 0, 'user only')
    r, meta = release(tag)
    assets = {a['name']: a for a in r['assets']}
    for name in names:
        pat = re.escape(name) + r'-[0-9][A-Za-z0-9_.+-]*-(aarch64|any)\.pkg\.tar\.(xz|zst)$'
        choices = [n for n in assets if re.match(pat, n)]
        need(len(choices) == 1, 'no unique package for ' + name)
        fn = choices[0]
        for part in (fn, fn + '.sig'):
            a = assets[part]
            pin = a['digest'].removeprefix('sha256:')
            need(re.fullmatch('[0-9a-f]{64}', pin) and 0 < a['size'] < 400e6, 'asset metadata')
            target = DIST / part
            if not target.exists():
                with tempfile.TemporaryDirectory(dir=DIST) as t:
                    tmp = Path(t) / 'a'
                    curl(DL + tag + '/' + part, tmp, a['size'] + 1)
                    need(sha(tmp) == pin and tmp.stat().st_size == a['size'], 'payload mismatch ' + part)
                    os.link(tmp, target)
            need(sha(target) == pin, 'cached mismatch ' + part)
        dest = SYS / fn.split('.pkg.tar')[0]
        if dest.exists():
            print('present', dest)
            continue
        SYS.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SYS) as t:
            wd = Path(t)
            sp.run(['/usr/bin/gpg', '--batch', '--no-options', '--no-autostart', '--homedir', wd,
                    '--dearmor', '--output', wd / 'key.gpg', key()], check=True, timeout=20)
            v = sp.run(['/usr/bin/gpgv', '--homedir', wd, '--keyring', wd / 'key.gpg', '--status-fd', '1',
                        DIST / (fn + '.sig'), DIST / fn], check=True, timeout=60, stdout=sp.PIPE, text=True)
            lines = [ln.split() for ln in v.stdout.splitlines() if ln.startswith('[GNUPG:] VALIDSIG ')]
            need(len(lines) == 1 and SIGNER in (lines[0][2], lines[0][-1]), 'untrusted signer')
            out = wd / 'root'
            out.mkdir()
            sp.run(['/usr/bin/bsdtar', '-xf', DIST / fn, '-C', out, '--no-xattrs', '--no-same-owner',
                    '--no-same-permissions', 'usr', '.PKGINFO'], check=True, timeout=300)
            files = {str(p.relative_to(out)): sha(p) for p in sorted(out.rglob('*'))
                     if not p.is_symlink() and p.is_file()}
            links = {str(p.relative_to(out)): os.readlink(p) for p in sorted(out.rglob('*')) if p.is_symlink()}
            (out / 'verified.json').write_text(json.dumps(dict(
                tag=tag, url=DL + tag + '/' + fn, release=sha(meta), package=sha(DIST / fn), key=SIGNER,
                signature=sha(DIST / (fn + '.sig')), files=files, links=links), indent=1) + '\n')
            for p in sorted(out.rglob('*'), reverse=True):
                if not p.is_symlink():
                    p.chmod(0o500 if p.is_dir() else (0o500 if os.access(p, os.X_OK) else 0o400))
            out.chmod(0o700)
            out.rename(dest)
        print('verified', fn, len(files), 'files', flush=True)


def verify(d):
    d = Path(d).resolve()
    need(d.parent == SYS.resolve(), 'not a private package tree')
    rec = json.loads((d / 'verified.json').read_bytes())
    bad = [k for k, h in rec['files'].items() if not (d / k).is_file() or sha(d / k) != h]
    need(not bad, 'changed: ' + ', '.join(bad[:5]))
    need(sha(DIST / rec['url'].rsplit('/', 1)[1]) == rec['package'], 'archive changed')
    print('ok', d.name, len(rec['files']), 'files')


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == 'fetch':
        fetch(a[1], a[2:])
    elif len(a) == 2 and a[0] == 'verify':
        verify(a[1])
    else:
        raise SystemExit(__doc__)
