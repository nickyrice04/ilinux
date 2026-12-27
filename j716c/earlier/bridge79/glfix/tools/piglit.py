#!/usr/bin/python3 -IB
"""piglit (the revision d1c183b2c39's CI pins) and waffle, fetched and built privately for the 14 tests.

  piglit.py plan               sources, pins, options and budget; runs nothing
  piglit.py fetch              (network, light) piglit and waffle commits into private bare repos, the signed
                               Arch Linux ARM python-numpy, cblas, lapack and blas packages (piglit's CMake
                               requires `import numpy`); all verified, nothing installed
  piglit.py build [--jobs N]   (slot) waffle (surfaceless EGL only) and the 14 piglit test targets, sandboxed and
                               guarded like build.py; collected read-only into out/piglit with an inventory
  piglit.py verify             re-hash out/piglit against out/piglit/inventory.json

Trust: piglit 81f9eac8cc0b (d1c .gitlab-ci/container/build-piglit.sh REV) and waffle v1.8.3 (920b709036d7,
upstream release tag, gitlab.freedesktop.org/mesa/waffle) are fetched by commit id over HTTPS; git checks every
object id, and the fetched commit must equal the pin. Packages: the repository database
(the mirror's current database, fetched into scratch/pkg) gives name, file name, size and SHA-256; the archive must match them and carry a valid signature by the Arch Linux
ARM build key 68B3537F39A313B3E574D06777193F152BDBE6A6 from the system's packaged keyring (gpgv; logic adapted
from summit/graphics/src/archpkg.py, not imported). cmake 4.5.1 is the local staged copy recorded in
~/.local/share/eyelinux/cmake-4.5.1+ninja-1.13.2/sources.json (PyPI wheel sha256 6254189b...); its tree hash is
recorded at every build. meson and ninja are the staged, provenance-checked copies build.py uses.
"""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

PIGLIT = dict(url='https://gitlab.freedesktop.org/mesa/piglit.git', commit=C.PIGLIT_COMMIT,
              pin='d1c183b2c39:.gitlab-ci/container/build-piglit.sh REV')
WAFFLE = dict(url='https://gitlab.freedesktop.org/mesa/waffle.git', commit='920b709036d7313b59007435786fc3da61af31ab',
              tag='v1.8.3')
PACKAGES = [('extra', 'python-numpy'), ('extra', 'cblas'), ('extra', 'lapack'), ('extra', 'blas')]
MIRROR = 'https://arm-mirror.omarchy.org/aarch64/'
SYNC = Path('/var/lib/pacman/sync')
RING = Path('/usr/share/pacman/keyrings')
KEY = '68B3537F39A313B3E574D06777193F152BDBE6A6'
CMAKE = Path.home() / '.local/share/eyelinux/cmake-4.5.1+ninja-1.13.2'
PKGDIR = C.SCRATCH / 'pkg'          # verified archives and their unpacked trees (private)
OUTP = C.OUT / 'piglit'
WAFFLE_OPTS = ['--prefix=/opt/piglit/waffle', '--libdir=lib', '--buildtype=release', '--wrap-mode=nodownload',
               '-Dsurfaceless_egl=enabled', '-Dglx=disabled', '-Dx11_egl=disabled', '-Dwayland=disabled',
               '-Dgbm=disabled', '-Dbuild-tests=false', '-Dbuild-manpages=false', '-Dbuild-htmldocs=false',
               '-Dbuild-examples=false']
PIGLIT_OPTS = ['-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_SKIP_RPATH=ON', '-DPIGLIT_USE_WAFFLE=ON',
               '-DPIGLIT_USE_X11=OFF', '-DPIGLIT_USE_WAYLAND=OFF', '-DPIGLIT_USE_GBM=OFF',
               '-DPIGLIT_BUILD_GLX_TESTS=OFF', '-DPIGLIT_BUILD_EGL_TESTS=ON', '-DPIGLIT_BUILD_DMA_BUF_TESTS=OFF',
               '-DPIGLIT_BUILD_GLES1_TESTS=OFF', '-DPIGLIT_BUILD_GLES2_TESTS=OFF', '-DPIGLIT_BUILD_GLES3_TESTS=OFF',
               '-DPIGLIT_BUILD_CL_TESTS=OFF', '-DPIGLIT_BUILD_VK_TESTS=OFF', '-DPYTHON_EXECUTABLE=/usr/bin/python3']


def PIGLIT_COMMIT_INFO():
    return dict(piglit=PIGLIT['commit'], waffle=WAFFLE['commit'], waffle_tag=WAFFLE['tag'])


def git(repo, *args, net=False):
    env = {'PATH': '/usr/bin', 'GIT_DIR': str(repo), 'GIT_NO_LAZY_FETCH': '1', 'GIT_CONFIG_NOSYSTEM': '1',
           'HOME': str(C.SCRATCH), 'GIT_TERMINAL_PROMPT': '0', 'LC_ALL': 'C'}
    return sp.run(['git', '-c', 'protocol.allow=never', '-c', 'protocol.https.allow=always', *args], env=env,
                  capture_output=True, text=True, check=True, timeout=600 if net else 120).stdout


def fetch_git(name, spec):
    repo = C.SCRATCH / f'{name}.git'
    if not repo.exists():
        sp.run(['git', 'init', '--bare', '-q', str(repo)], check=True, env={'PATH': '/usr/bin', 'HOME': str(C.SCRATCH)})
        git(repo, 'config', 'gc.auto', '0')
        git(repo, 'config', 'maintenance.auto', 'false')
        git(repo, 'config', 'transfer.fsckObjects', 'true')
    have = sp.run(['git', 'cat-file', '-e', spec['commit'] + '^{commit}'], env={'PATH': '/usr/bin', 'GIT_DIR': str(repo)},
                  capture_output=True).returncode == 0
    if not have:
        git(repo, 'fetch', '--no-tags', '--depth', '1', spec['url'], spec['commit'], net=True)
        C.need(git(repo, 'rev-parse', 'FETCH_HEAD').strip() == spec['commit'], f'{name}: fetched another commit')
    if 'tag' in spec:   # the release tag must still name the pinned commit upstream
        refs = git(repo, 'ls-remote', spec['url'], f"refs/tags/{spec['tag']}^{{}}", f"refs/tags/{spec['tag']}", net=True)
        peeled = [l.split()[0] for l in refs.splitlines() if l.endswith('^{}')] or [l.split()[0] for l in refs.splitlines()]
        C.need(peeled and peeled[0] == spec['commit'], f"{name}: tag {spec['tag']} no longer names {spec['commit']}")
    git(repo, 'update-ref', 'refs/heads/pinned', spec['commit'])
    git(repo, 'fsck', '--no-dangling', '--connectivity-only', spec['commit'])
    return dict(repo=str(repo.relative_to(C.GLFIX)), commit=spec['commit'],
                tree=git(repo, 'rev-parse', spec['commit'] + '^{tree}').strip(),
                date=git(repo, 'log', '-1', '--format=%cI', spec['commit']).strip())


# ------------------------------------------------------------------------------------------------ packages
def database(repo):
    """The mirror's current repository database (the local pacman copy can be stale), fetched once over HTTPS
    into scratch/pkg. Unsigned like pacman's; it only names the file, size and SHA-256 the archive must match,
    and the archive's own signature is checked against the system keyring."""
    C.need(repo in ('core', 'extra', 'alarm'), 'repo')
    PKGDIR.mkdir(parents=True, exist_ok=True)
    db = PKGDIR / f'{repo}.db'
    if not db.exists():
        with tempfile.TemporaryDirectory(dir=PKGDIR) as t:
            curl(MIRROR + repo + '/' + repo + '.db', Path(t) / 'db', 64 << 20)
            os.link(Path(t) / 'db', db)
    return db


def sync_desc(repo, name):
    with tarfile.open(database(repo)) as f:
        for it in f:
            if it.name.endswith('/desc') and it.name.split('/')[0].rsplit('-', 2)[0] == name:
                d = dict(s.split('\n', 1) for s in f.extractfile(it).read().decode().strip().split('\n\n'))
                C.need(d['%NAME%'] == name, 'name mismatch')
                return d
    raise SystemExit(f'glfix: {name} not in the local {repo} sync database')


def curl(url, out, limit):
    sp.run(['/usr/bin/curl', '--disable', '--proto', '=https', '--proto-redir', '=https', '--fail', '--silent',
            '--show-error', '--location', '--retry', '2', '--connect-timeout', '15', '--max-time', '600',
            '--max-filesize', str(limit), '--output', str(out), url], check=True, timeout=700, stdin=sp.DEVNULL)


def gpgv(home, archive, sig):
    C.need(KEY in (RING / 'archlinuxarm-trusted').read_text() and KEY not in (RING / 'archlinuxarm-revoked').read_text(),
           'keyring trust changed')
    db = RING / 'archlinuxarm.gpg'
    if db.read_bytes().startswith(b'-----BEGIN PGP'):
        dest = Path(home) / 'ring.gpg'
        sp.run(['/usr/bin/gpg', '--no-options', '--homedir', str(home), '--batch', '--no-autostart', '--output',
                str(dest), '--dearmor', str(db)], timeout=20, check=True, capture_output=True)
        db = dest
    p = sp.run(['/usr/bin/gpgv', '--homedir', str(home), '--status-fd', '1', '--keyring', str(db), '-', str(archive)],
               input=sig, capture_output=True, timeout=60)
    valid = [s.split() for s in p.stdout.decode().splitlines() if s.startswith('[GNUPG:] VALIDSIG ')]
    C.need(p.returncode == 0 and len(valid) == 1 and KEY in (valid[0][2], valid[0][-1]), f'bad signature on {archive}')
    return valid[0][2]


def fetch_package(repo, name):
    d = sync_desc(repo, name)
    fn, size, pin = d['%FILENAME%'], int(d['%CSIZE%']), d['%SHA256SUM%']
    C.need(re.fullmatch(r'[A-Za-z0-9+\-:._]+-(aarch64|any)\.pkg\.tar\.(xz|zst)', fn) and fn.startswith(name + '-'),
           'file name')
    C.need(0 < size < 200e6 and re.fullmatch('[0-9a-f]{64}', pin), 'size or digest')
    PKGDIR.mkdir(parents=True, exist_ok=True)
    archive = PKGDIR / fn
    if not archive.exists():
        with tempfile.TemporaryDirectory(dir=PKGDIR) as t:
            tmp = Path(t) / 'a'
            curl(MIRROR + repo + '/' + fn, tmp, size + 1)
            C.need(tmp.stat().st_size == size and C.sha(tmp) == pin, f'{fn}: payload mismatch')
            os.link(tmp, archive)
    C.need(C.sha(archive) == pin, f'{fn}: cached archive changed')
    with tempfile.TemporaryDirectory(dir=PKGDIR) as t:
        if '%PGPSIG%' in d:
            sig = base64.b64decode(d['%PGPSIG%'], validate=True)
        else:
            curl(MIRROR + repo + '/' + fn + '.sig', Path(t) / 'sig', 65536)
            sig = (Path(t) / 'sig').read_bytes()
        signer = gpgv(t, archive, sig)
    tree = PKGDIR / fn.split('.pkg.tar')[0]
    if not tree.exists():
        tmp = Path(tempfile.mkdtemp(dir=PKGDIR))
        sp.run(['/usr/bin/bsdtar', '-xf', str(archive), '-C', str(tmp), '--no-same-owner', '--no-same-permissions',
                '--no-xattrs', 'usr'], check=True, timeout=300)
        for p in sorted(tmp.rglob('*'), reverse=True):
            if not p.is_symlink():
                p.chmod(0o500 if p.is_dir() or os.access(p, os.X_OK) else 0o400)
        tmp.chmod(0o500)
        tmp.rename(tree)
    return dict(name=name, repo=repo, file=fn, sha256=pin, size=size, signer=signer, version=d['%VERSION%'],
                tree=str(tree.relative_to(C.GLFIX)))


def fetch():
    ok, why = C.light_ok()
    C.need(ok, 'fetch needs a light window or a slot: ' + why)
    C.contained('fetch')      # no session has network, so this refuses until one is reviewed
    rec = dict(piglit=fetch_git('piglit', PIGLIT), waffle=fetch_git('waffle', WAFFLE),
               packages=[fetch_package(r, n) for r, n in PACKAGES], time=time.strftime('%Y-%m-%dT%H:%M:%S'))
    C.dump(C.EVIDENCE / 'piglit-sources.json', rec)
    return rec


# ------------------------------------------------------------------------------------------------ build
def tree_hash(root):
    out = {}
    for dp, dn, fn in os.walk(root):
        dn.sort()
        for n in sorted(fn):
            p = Path(dp) / n
            out[str(p.relative_to(root))] = ('link:' + os.readlink(p)) if p.is_symlink() else C.sha(p)
    return hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()


def export(name, commit):
    dest = C.WORK / f'{name}-src'
    if dest.exists():
        for dp, dn, fn in os.walk(dest):
            os.chmod(dp, 0o700)
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    repo = C.SCRATCH / f'{name}.git'
    tar = C.WORK / f'{name}.tar'
    with open(tar, 'wb') as f:
        sp.run(['git', 'archive', '--format=tar', commit], stdout=f, check=True,
               env={'PATH': '/usr/bin', 'GIT_DIR': str(repo), 'GIT_NO_LAZY_FETCH': '1', 'HOME': str(C.SCRATCH)})
    with tarfile.open(tar) as t:
        t.extractall(dest, filter='tar')
    tar.unlink()
    for dp, dn, fn in os.walk(dest):
        for x in fn:
            p = Path(dp) / x
            if not p.is_symlink():
                os.chmod(p, os.stat(p).st_mode & 0o555)
        os.chmod(dp, 0o555)
    return dest


def sandbox(argv, binds):
    import build as B
    b = C.BUILDENV
    cmd = ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--cap-drop', 'ALL',
           '--ro-bind', '/usr', '/usr', '--symlink', 'usr/bin', '/bin', '--symlink', 'usr/lib', '/lib',
           '--proc', '/proc', '--dev', '/dev', '--size', C.TMP_SIZE, '--tmpfs', '/tmp', '--dir', '/tmp/builduser',
           '--ro-bind', '/etc/os-release', '/etc/os-release',
           '--ro-bind', str(b / 'meson/usr'), '/opt/meson', '--ro-bind', str(b / 'tools'), '/opt/tools',
           '--ro-bind', str(CMAKE), '/opt/cmake']
    for kind, host, inside in binds:
        cmd += ['--ro-bind' if kind == 'ro' else '--bind', str(host), inside]
    rec = json.loads((C.EVIDENCE / 'piglit-sources.json').read_text())
    pyp = [f"/opt/pkg/{Path(p['tree']).name}/usr/lib/python3.14/site-packages" for p in rec['packages']
           if p['name'] == 'python-numpy']
    mako = [f'/opt/deps/{k}/usr/lib/python3.14/site-packages' for k in ('python-mako', 'python-markupsafe')]
    ld = [f"/opt/pkg/{Path(p['tree']).name}/usr/lib" for p in rec['packages'] if p['name'] in ('cblas', 'lapack', 'blas')]
    cmd += ['--ro-bind', str(PKGDIR), '/opt/pkg', '--ro-bind', str(b / 'deps'), '/opt/deps', '--chdir', '/build',
            '--clearenv']
    env = dict(PATH='/opt/cmake/bin:/opt/tools/bin:/opt/meson/bin:/usr/bin', HOME='/tmp/builduser', LC_ALL='C.UTF-8',
               LANG='C.UTF-8', TMPDIR='/tmp', TZ='UTC', PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1',
               PYTHONPATH=':'.join(['/opt/meson/lib/python3/dist-packages', *pyp, *mako]), LD_LIBRARY_PATH=':'.join(ld),
               CC='gcc', CXX='g++', CFLAGS=B.MAKEPKG_C, CXXFLAGS=B.MAKEPKG_C, LDFLAGS=B.MAKEPKG_LD,
               SOURCE_DATE_EPOCH=B.EPOCH, PKG_CONFIG_PATH='/opt/piglit/waffle/lib/pkgconfig')
    for k, v in env.items():
        cmd += ['--setenv', k, v]
    return ['/usr/bin/ionice', '-c', '3'] + cmd + ['--'] + argv


def build(jobs):
    import build as B
    import runner as R
    blocked, why = C.blocked_now()
    C.need(not blocked, 'not inside a granted build slot: ' + why)
    C.contained('build')
    rec = json.loads((C.EVIDENCE / 'piglit-sources.json').read_text())
    for p in rec['packages']:
        C.need(C.sha(C.GLFIX / 'scratch/pkg' / p['file']) == p['sha256'], f"{p['file']} changed")
    B.check_env()
    run = C.EVIDENCE / f"build-piglit-{time.strftime('%Y%m%d-%H%M%S')}"
    run.mkdir(parents=True)
    psrc, wsrc = export('piglit', PIGLIT['commit']), export('waffle', WAFFLE['commit'])
    bw, bp, wi = C.WORK / 'b-waffle', C.WORK / 'b-piglit', C.WORK / 'waffle-inst'
    for d in (bw, bp, wi):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir()
    binds = [('ro', psrc, '/build/piglit-src'), ('ro', wsrc, '/build/waffle-src'), ('rw', bw, '/build/b-waffle'),
             ('rw', bp, '/build/b-piglit'), ('rw', wi, '/build/waffle-inst')]
    sw = lambda argv: sandbox(argv, binds)
    # piglit sees the installed waffle at its prefix, so waffle-1.pc's paths resolve inside the sandbox
    sp_ = lambda argv: sandbox(argv, binds + [('ro', wi / 'opt/piglit/waffle', '/opt/piglit/waffle')])
    steps = [B.step(run, 'waffle-config', sw(['meson', 'setup', *WAFFLE_OPTS, '/build/b-waffle', '/build/waffle-src']), 600),
             B.step(run, 'waffle-build', sw(['ninja', '-C', '/build/b-waffle', '-j', str(jobs)]), 900),
             B.step(run, 'waffle-install', sw(['meson', 'install', '-C', '/build/b-waffle', '--no-rebuild', '--destdir',
                                               '/build/waffle-inst', '--quiet']), 300)]
    C.need((wi / 'opt/piglit/waffle/lib/pkgconfig/waffle-1.pc').is_file(), 'waffle-1.pc missing after install')
    steps += [B.step(run, 'piglit-config', sp_(['cmake', '-S', '/build/piglit-src', '-B', '/build/b-piglit', *PIGLIT_OPTS]), 900),
              B.step(run, 'piglit-build', sp_(['ninja', '-C', '/build/b-piglit', '-j', str(jobs), *R.PIGLIT_TESTS]), 1800)]
    col = collect(bp, wi)
    C.dump(run / 'report.json', dict(sources=rec, cmake=dict(path=str(CMAKE), tree=tree_hash(CMAKE),
                                                              sources_json=json.loads((CMAKE / 'sources.json').read_text())),
                                     waffle_options=WAFFLE_OPTS, piglit_options=PIGLIT_OPTS, steps=steps, collected=col))
    print('done', run)


def collect(bp, wi):
    import runner as R
    import inventory
    if OUTP.exists():
        for dp, dn, fn in os.walk(OUTP):
            os.chmod(dp, 0o700)
        shutil.rmtree(OUTP)
    (OUTP / 'bin').mkdir(parents=True)
    for t in R.PIGLIT_TESTS:
        C.need((bp / 'bin' / t).is_file(), f'{t} was not built')
        shutil.copy2(bp / 'bin' / t, OUTP / 'bin' / t)
    shutil.copytree(bp / 'lib', OUTP / 'lib', symlinks=True)
    shutil.copytree(wi / 'opt/piglit/waffle/lib', OUTP / 'waffle/lib', symlinks=True)
    files = inventory.scan(OUTP)
    for rel, r in files.items():
        e = r.get('elf')
        C.need(not e or not (e['rpath'] or e['runpath']), f'{rel} has RPATH/RUNPATH')
    inv = dict(root='out/piglit', files=files, digest=inventory.digest(files), sources=PIGLIT_COMMIT_INFO())
    for dp, dn, fn in os.walk(OUTP, topdown=False):
        for name in fn:
            p = Path(dp) / name
            if not p.is_symlink():
                os.chmod(p, 0o500 if os.stat(p).st_mode & 0o100 else 0o400)
    os.chmod(OUTP, 0o700)
    C.dump(OUTP / 'inventory.json', inv)
    C.dump(C.EVIDENCE / 'inventory-piglit.json', inv)
    os.chmod(OUTP / 'inventory.json', 0o400)
    for dp, dn, fn in os.walk(OUTP, topdown=False):
        os.chmod(dp, 0o500)
    return dict(files=len(files), digest=inv['digest'])


def verify():
    inv = json.loads((C.EVIDENCE / 'inventory-piglit.json').read_text())
    bad = []
    for rel, r in inv['files'].items():
        p = OUTP / rel
        if 'link' in r:
            if not p.is_symlink() or os.readlink(p) != r['link']:
                bad.append('link ' + rel)
        elif not p.is_file() or C.sha(p) != r['sha256']:
            bad.append('changed ' + rel)
    seen = {str(Path(dp, n).relative_to(OUTP)) for dp, dn, fn in os.walk(OUTP) for n in fn}
    bad += ['unexpected ' + x for x in sorted(seen - set(inv['files']) - {'inventory.json'})]
    return bad


def main(argv):
    os.umask(0o077)
    C.need(os.geteuid() == os.getuid() != 0, 'run as the unprivileged user')
    cmd = argv[0] if argv else ''
    jobs = int(argv[argv.index('--jobs') + 1]) if '--jobs' in argv else 3
    C.need(1 <= jobs <= 6, 'jobs 1-6')
    if cmd == 'plan':
        import runner as R
        print(json.dumps(dict(piglit=PIGLIT, waffle=WAFFLE, packages=PACKAGES, tests=R.PIGLIT_TESTS,
                              waffle_options=WAFFLE_OPTS, piglit_options=PIGLIT_OPTS, cmake=str(CMAKE)), indent=1))
    elif cmd == 'fetch':
        print(json.dumps(fetch(), indent=1))
    elif cmd == 'build':
        build(jobs)
    elif cmd == 'verify':
        bad = verify()
        print('verified' if not bad else '\n'.join(bad))
        sys.exit(1 if bad else 0)
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
