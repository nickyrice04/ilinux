#!/usr/bin/python3 -IB
"""Export Mesa d1c183b2c39 into the private tmpfs and make the two source trees.

  src.py check      verify the pinned inputs without exporting (light: reads git objects and two patches)
  src.py export     WORK/src-stock = git archive of the pinned commit, every blob re-hashed against the tree;
                    WORK/src-cand  = a copy with patches 0001 and 0002 applied (no fuzz, no offsets allowed
                    beyond what the dry run reports), then both trees compared: exactly the two patched files
                    may differ, and they must equal summit/graphics/native-fixes/patched/ byte for byte.

Reads the shared clone only through scratch/mesa.git (alternates, no remote, GIT_NO_LAZY_FETCH=1).
Writes scratch/mesa.git (private), WORK/ (tmpfs, 0700) and evidence/src-*.json.
"""
import os
import shutil
import subprocess as sp
import sys
import tarfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

PINS = {
    '0001-asahi-clear-buffer-on-the-CPU-on-M5.patch':
        '6f0dd59f6ed5bd6f00f4f8efd44b275cbe4b3abd15c5730b2629098c405e92ca',
    '0002-asahi-query-buffer-results-on-the-CPU-on-M5.patch':
        'd267b1bab318e4a1cb797c9daff7b26bcb8e475393e9f7f9b3a81f098ff5a8ba',
}
PATCHED = {   # path in the tree -> (patched copy in native-fixes, its sha256)
    'src/gallium/drivers/asahi/agx_pipe.c':
        ('patched/agx_pipe.c', '56f9ad4f4290a19679169c423ca7813abad78b0b41a60483da430e0d098751e5'),
    'src/gallium/drivers/asahi/agx_query.c':
        ('patched/agx_query.c', 'd1000881e591806a202ebc174619256963e57584ba45f52d12515b219ae9211a'),
}
NATIVE = C.GRAPHICS / 'native-fixes'
EXPORT_ATTRS = '* -text -eol -export-subst -export-ignore -filter -ident -working-tree-encoding\n'


def ensure_repo():
    repo = C.SCRATCH / 'mesa.git'
    if not repo.is_dir():
        env = {'PATH': '/usr/bin', 'GIT_NO_LAZY_FETCH': '1', 'HOME': str(C.SCRATCH)}
        sp.run(['git', 'init', '-q', '--bare', str(repo)], check=True, env=env)
        (repo / 'objects/info/alternates').write_text(str(C.MESA_REPO / '.git/objects') + '\n')
        shutil.copyfile(C.MESA_REPO / '.git/shallow', repo / 'shallow')
    C.need(not C.mesa_git('remote').strip(), 'scratch/mesa.git must have no remote')
    alt = (repo / 'objects/info/alternates').read_text().split()
    C.need(alt == [str(C.MESA_REPO / '.git/objects')], 'unexpected alternates')
    # git archive applies the tree's .gitattributes (*.csv and src/amd/ci/vkd3d-*.txt eol=crlf): 33 CI/docs
    # files would leave LF->CRLF converted. info/attributes outranks them, so the export is the blobs, byte for
    # byte, and verify_tree can hash every file against the tree. None of the 33 is a build input.
    attrs = repo / 'info/attributes'
    if not attrs.is_file() or attrs.read_text() != EXPORT_ATTRS:
        attrs.parent.mkdir(exist_ok=True)
        attrs.write_text(EXPORT_ATTRS)
    return repo


def check():
    ensure_repo()
    C.need(C.mesa_git('rev-parse', C.MESA_COMMIT + '^{commit}').strip() == C.MESA_COMMIT, 'commit missing')
    C.need(C.mesa_git('rev-parse', C.MESA_COMMIT + '^{tree}').strip() == C.MESA_TREE, 'tree id differs')
    for name, want in PINS.items():
        C.need(C.sha(C.PATCH_DIR / name) == want, f'patch {name} changed since it was pinned')
    for path, (copy, want) in PATCHED.items():
        C.need(C.sha(NATIVE / copy) == want, f'native-fixes/{copy} changed since it was pinned')
        orig = NATIVE / 'orig-d1c' / Path(path).name
        blob = C.mesa_git('rev-parse', f'{C.MESA_COMMIT}:{path}').strip()
        C.need(C.git_blob_id(orig) == blob, f'native-fixes/orig-d1c/{orig.name} is not the d1c blob')
    entries = C.mesa_git('ls-tree', '-r', '--full-tree', C.MESA_COMMIT).splitlines()
    kinds = {}
    for e in entries:
        mode, kind, _ = e.split('\t', 1)[0].split()
        kinds[kind] = kinds.get(kind, 0) + 1
    C.need(set(kinds) <= {'blob', 'commit'}, f'unexpected tree entries {kinds}')
    return dict(commit=C.MESA_COMMIT, tree=C.MESA_TREE, entries=len(entries), kinds=kinds, patches=PINS,
                patched={k: v[1] for k, v in PATCHED.items()})


def verify_tree(root):
    """Every regular file and symlink of the export must be the blob the commit's tree names."""
    bad, n = [], 0
    for line in C.mesa_git('ls-tree', '-r', '-z', '--full-tree', C.MESA_COMMIT).split('\0'):
        if not line:
            continue
        meta, path = line.split('\t', 1)
        mode, kind, oid = meta.split()
        if kind != 'blob':
            continue                   # submodule gitlinks are not exported
        p = root / path
        n += 1
        if mode == '120000':
            ok = p.is_symlink() and C.git_blob_id_bytes(os.readlink(p).encode()) == oid
        else:
            ok = p.is_file() and not p.is_symlink() and C.git_blob_id(p) == oid
            ok = ok and bool(os.stat(p).st_mode & 0o100) == (mode == '100755')
        if not ok:
            bad.append(path)
    return n, bad


def export():
    info = check()
    C.WORK.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(C.WORK, 0o700)
    stock, cand = C.WORK / 'src-stock', C.WORK / 'src-cand'
    for d in (stock, cand):
        if d.exists():
            for dp, dn, fn in os.walk(d):
                os.chmod(dp, 0o700)
            shutil.rmtree(d)
    t0 = time.monotonic()
    tar = C.WORK / 'd1c.tar'
    env = {'PATH': '/usr/bin', 'GIT_DIR': str(C.SCRATCH / 'mesa.git'), 'GIT_NO_LAZY_FETCH': '1',
           'GIT_CONFIG_NOSYSTEM': '1', 'HOME': str(C.SCRATCH), 'LC_ALL': 'C'}
    with open(tar, 'wb') as f:
        sp.run(['git', 'archive', '--format=tar', C.MESA_COMMIT], stdout=f, env=env, check=True)
    stock.mkdir(mode=0o700)
    with tarfile.open(tar) as t:
        t.extractall(stock, filter='tar')
    tar.unlink()
    n, bad = verify_tree(stock)
    C.need(not bad, f'export differs from the commit in {len(bad)} files, e.g. {bad[:3]}')
    shutil.copytree(stock, cand, symlinks=True)
    applied = []
    for name in PINS:
        argv = ['patch', '-p1', '-d', str(cand), '--forward', '--no-backup-if-mismatch', '-F0', '-i',
                str(C.PATCH_DIR / name)]
        dry = sp.run(argv + ['--dry-run'], capture_output=True, text=True)
        C.need(dry.returncode == 0 and 'offset' not in dry.stdout and 'fuzz' not in dry.stdout,
               f'{name} does not apply exactly: {dry.stdout.strip()} {dry.stderr.strip()}')
        sp.run(argv, check=True, capture_output=True)
        applied.append(dict(patch=name, output=dry.stdout.strip()))
    diff = sp.run(['diff', '-rq', '--no-dereference', str(stock), str(cand)], capture_output=True, text=True)
    changed = sorted(l.split()[1][len(str(stock)) + 1:] for l in diff.stdout.splitlines() if l.startswith('Files '))
    others = [l for l in diff.stdout.splitlines() if not l.startswith('Files ')]
    C.need(changed == sorted(PATCHED) and not others, f'unexpected tree difference: {changed} {others}')
    for path, (copy, want) in PATCHED.items():
        C.need(C.sha(cand / path) == want, f'{path} after patching differs from native-fixes/{copy}')
    for d in (stock, cand):                 # read-only sources: the build cannot modify them
        for dp, dn, fn in os.walk(d):
            for x in fn:
                p = Path(dp) / x
                if not p.is_symlink():
                    os.chmod(p, os.stat(p).st_mode & 0o555)
            os.chmod(dp, 0o555)
    rec = dict(info, exported_files=n, seconds=round(time.monotonic() - t0, 1), applied=applied,
               changed=changed, work=str(C.WORK))
    C.dump(C.EVIDENCE / 'src-export.json', rec)
    return rec


if __name__ == '__main__':
    os.umask(0o077)
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'check':
        r = check()
        print('sources verified:', r['commit'], r['entries'], 'entries', r['kinds'])
    elif cmd == 'export':
        ok, why = C.light_ok()
        C.need(ok, 'export needs a light window or a slot: ' + why)
        C.contained('light', 'build')
        r = export()
        print('exported', r['exported_files'], 'files in', r['seconds'], 's; changed:', r['changed'])
    else:
        raise SystemExit(__doc__)
