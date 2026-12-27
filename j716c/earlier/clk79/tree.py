#!/usr/bin/python3 -IB
"""Stage the digest-pinned 79 source and signed-package inputs. Does not compile or install."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess as sp
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from sources import ALLOWED,BASE,DATA,ROOT,SERIES,blob,check,save
ARCHIVE='ed68174a79b93cbd464c6dedbf283dbf6b5a507c018777cf9f1f828de86fea3f'
PACKAGE='5e0762f460a45239fa3bf199d69f263c43e3ccee9b3008c40176af9f10b9d3a6'
CONFIG='410a1bff3f619ef0464e7e1b2b8279246bc6da536eeae5a0b7a1ebc0fc171c38'
BOARD='t6050-j716c.dtb'
STAMP='3381876363ae3e1d3bc5cd977a963b2e9c6219f0947c2e0610ad5c98dc8d89c4'
REL='7.3.0-1-79-clk1-ARCH'
STOCK='7.3.0-1-79-ARCH'
PKG=ROOT/'kernel/upstream/pkg-79'
ORIGIN=PKG/'root/usr/lib/modules'/STOCK
RECIPE=ROOT/'kernel/upstream/2026-12-21-pkgbuilds/PKGBUILD.testing-20261219.7'
RAM=Path('/dev/shm')
SAFE=dict(PATH='/usr/bin',LANG='C',GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='/dev/null',
          GIT_ALLOW_PROTOCOL='')
PATCH=HERE/'patches/0001-T6050-J716c-adopt-CLKREQ-on-79.patch'
# Pin only the reviewed branch adaptation. A changed patch needs a new review.
PATCH_SHA='7f5ad430294917b70cfced47734b7a276074c845f348ce9281d857631a801761'
INPUTS_SHA='a19306a0673fde50aed2fe76592662694a003d237f7d861fce9fbd906ec9607e'


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def identity():
    check(os.getuid()==os.geteuid()==1000 and HERE==Path.home()/'Projects/eyelinux/summit/clk79',
          'account or project')
    check(os.uname().release=='7.3.0-1-58-ARCH' and
          b'apple,j716c' in Path('/proc/device-tree/compatible').read_bytes().split(b'\0'),'host')
    check(RAM.resolve()==RAM and os.path.ismount(RAM) and
          sp.check_output(['/usr/bin/findmnt','-nro','FSTYPE','-T',RAM],text=True).strip()=='tmpfs',
          'tmpfs scratch required')


def private(root):
    st=root.lstat()
    check(root.parent==RAM and re.fullmatch('eyelinux-clk79-[a-z0-9_]{8}',root.name) and
          stat.S_ISDIR(st.st_mode) and stat.S_IMODE(st.st_mode)==0o700 and
          st.st_uid==os.getuid() and root.resolve()==root and st.st_dev==RAM.stat().st_dev,
          'private RAM workspace expected')
    marker=root/'input'
    check(marker.resolve()==marker and marker.read_text()==BASE+'\n','different source scratch')
    for part in ('linux','out','stage','tmp','home','archive.tar.gz'):
        check((root/part).resolve()==root/part,'symlinked scratch object')


@contextlib.contextmanager
def lock(root):
    private(root)
    with (root/'input').open('rb') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        private(root)
        yield


def inputs():
    recipe=RECIPE.read_text()
    check('_commit='+BASE+'\n' in recipe and '_sha256='+ARCHIVE+'\n' in recipe and
          'pkgrel=79\n' in recipe and 'codeload.github.com/aurora-silicon/linux/tar.gz/' in recipe,
          'distribution recipe')
    pkg=PKG/'linux-aurora-7.3.0.aurora1-79-aarch64.pkg.tar.xz'
    check(sha(pkg)==PACKAGE and sha(ORIGIN/'config')==CONFIG and
          sha(ORIGIN/'dtbs'/BOARD)==STAMP and (ORIGIN/'dtb-abi').read_bytes()==b'1\n',
          'baseline files')
    raw=json.loads((ROOT/'kernel/bundles/eye79/bundle.json').read_bytes())
    p=raw['provenance']
    check(raw['release']==STOCK and p['kernel_commit']==BASE and p['package_sha256']==PACKAGE and
          p['board']['source_sha256']==STAMP,'signed bundle origin changed')
    return pkg


def acquire(root):
    archive=root/'archive.tar.gz'
    if not os.path.lexists(archive):
        url='https://codeload.github.com/aurora-silicon/linux/tar.gz/'+BASE
        with tempfile.TemporaryDirectory(dir=root) as scratch:
            partial=Path(scratch)/'kernel'
            sp.run(['/usr/bin/curl','-q','--proto','=https','-fsS','--max-time','180',
                    '--retry','1','--retry-max-time','205','--max-filesize',str(350<<20),
                    '--connect-timeout','12','-o',partial,url],check=True,timeout=395,stdin=sp.DEVNULL)
            check(sha(partial)==ARCHIVE,'unverified source archive')
            partial.chmod(0o400)
            os.link(partial,archive)
    check(archive.is_file() and sha(archive)==ARCHIVE,'archive drift')
    return archive


def records():
    path=DATA/'port.json'
    check(PATCH_SHA and sha(PATCH)==PATCH_SHA and sha(path)==INPUTS_SHA,'series not reviewed')
    files=json.loads(path.read_bytes())
    check(len(files)==len(ALLOWED) and {x['path'] for x in files}==ALLOWED,'incomplete series')
    check({(x['pr'],x['commit']) for x in files}==set(SERIES),'different series')
    return files


def check_tree(tree,key):
    for r in records():
        path=tree/r['path']
        check(path.resolve()==path and path.is_file() and blob(path.read_bytes())==r[key],
              key+' mismatch in '+r['path'])


def prepare(root):
    check(shutil.disk_usage(root).free>18*2**30,'tmpfs space')
    records()
    inputs()
    archive=acquire(root)
    here=root/'linux'
    check(not os.path.lexists(here),'source tree already staged')
    with tempfile.TemporaryDirectory(dir=root) as temp:
        # The distribution archive is digest checked before extraction. Expose
        # only this scratch directory for extraction and disable networking.
        folder=Path(temp)
        cmd=['/usr/bin/bwrap','--unshare-all','--die-with-parent','--new-session','--cap-drop','ALL',
             '--ro-bind','/usr','/usr','--symlink','usr/lib','/lib','--symlink','usr/bin','/bin',
             '--proc','/proc','--dev','/dev','--bind',folder,'/work','--chdir','/work',
             '--ro-bind',archive,'/archive','--','/usr/bin/tar','--no-same-owner',
             '--no-same-permissions','-xzf','/archive']
        sp.run(cmd,env=SAFE,check=True,timeout=150,stdin=sp.DEVNULL)
        tree=folder/('linux-'+BASE)
        check(list(folder.iterdir())==[tree] and tree.resolve()==tree and
              (tree/'Makefile').is_file() and not (tree/'.config').exists(),'archive layout')
        check_tree(tree,'base')
        cmd=['/usr/bin/git','apply','--whitespace=error-all']
        listing=sp.check_output(cmd+['--numstat','-z',PATCH],cwd=tree,env=SAFE)
        names=[r.split(b'\t',2)[2].decode() for r in listing.split(b'\0') if r]
        check(len(names)==len(ALLOWED) and set(names)==ALLOWED,'patch file list')
        for opts in [['--check'],[]]:
            sp.run(cmd+opts+[PATCH],cwd=tree,env=SAFE,check=True,stdin=sp.DEVNULL)
        check_tree(tree,'result')
        save(tree/'localversion.10-pkgrel',b'-1-79\n')
        save(tree/'rust-toolchain.toml',(ROOT/'toolchain/pkg58/rust-toolchain.toml').read_bytes())
        tree.rename(here)
    for child in ('out','tmp','home'):
        (root/child).mkdir(mode=0o700)
    print('Private release',REL,'source ready',flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work',type=Path,help='resume a download into a previously allocated private directory')
    p.add_argument('--download-only',action='store_true')
    args=p.parse_args()
    os.umask(0o077)
    identity()
    if args.work:
        root=args.work
    else:
        root=Path(tempfile.mkdtemp(prefix='eyelinux-clk79-',dir=RAM))
        save(root/'input',BASE.encode()+b'\n')
    print(root,flush=True)
    with lock(root):
        if args.download_only:
            inputs()
            print(acquire(root))
        else:prepare(root)


if __name__=='__main__':main()
