#!/usr/bin/python3 -IB
"""Finite, supervised 79-clk1 compile in private RAM. No installer or boot commands."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys

HERE=Path(__file__).resolve().parent
TOOLS=HERE.parent/'toolchain'
sys.path[:0]=[str(HERE),str(TOOLS)]
import tree
from tree import ORIGIN,REL,ROOT,STOCK,BOARD,check,sha,save
import env
import limit
from driver import cfg

GENERATOR='ed0b40d417230528791434c09b9ceffdfc1196ec9e5a6790460ae5ff69a86c59'
LOCK=Path('/run/user/1000/eyelinux-v10.lock')
HOST_TESTS=('pcie-adopted-clkpm-tests.py','pciec-policy-tests.py','centauri-recovery-tests.py')
LOOKUP=('RUST','DRM_ASAHI_M5','ARCH_APPLE','ARM64_16K_PAGES','ARM64_CTXR_EXECMEM','APPLE_DART',
        'CC_IS_CLANG','PCIE_APPLE','PCIEASPM','APPLE_CENTAURI_T6050_WIFI','MODULE_SIG_ALL',
        'IKCONFIG','BLK_DEV_INITRD','RD_GZIP','DEVTMPFS','APPLE_WATCHDOG','WATCHDOG_HANDLE_BOOT_ENABLED')
MODULES=('DRM_ASAHI','APPLE_CENTAURI_T6050','BTRFS_FS','NVME_APPLE','APPLE_SART')


def verify_inputs(root):
    tree.private(root)
    tree.inputs()
    k=root/'linux'
    tree.check_tree(k,'result')
    check((k/'localversion.10-pkgrel').read_bytes()==b'-1-79\n' and
          sha(k/'rust-toolchain.toml')==env.DIGESTS['rust-toolchain.toml'] and
          not os.path.lexists(k/'.config'),'contaminated source')
    proof=json.loads((TOOLS/'patched/result.json').read_bytes())
    check(proof['binary']==str(env.PRIVATE) and proof['binary_sha256']==GENERATOR==sha(env.PRIVATE)
          and proof['status']=='BUILT_AND_COMPILE_TESTED' and
          proof['source_manifest_sha256']==sha(k/'tools/aurora-bindgen/sources.json') and
          proof['tests_manifest_sha256']==sha(TOOLS/'patched/tests/result.json'),'unqualified generator')
    check(shutil.disk_usage(root).free>10*2**30,'RAM scratch too full')


def desired():
    config=(ORIGIN/'config').read_bytes()
    check(hashlib.sha256(config).hexdigest()==tree.CONFIG and config.count(b'CONFIG_LOCALVERSION="-ARCH"')==1,
          'baseline configuration')
    return config.replace(b'CONFIG_LOCALVERSION="-ARCH"',b'CONFIG_LOCALVERSION="-clk1-ARCH"')


def validate(path):
    actual=cfg(path)
    original=cfg(ORIGIN/'config')
    changes={k:[original.get(k),actual.get(k)] for k in sorted(set(original)|set(actual))
             if original.get(k)!=actual.get(k)}
    check(changes=={'LOCALVERSION':['"-ARCH"','"-clk1-ARCH"']},
          'unexpected Kconfig changes '+json.dumps(changes)[:800])
    check(all(actual[k]=='y' for k in LOOKUP) and all(actual[k]=='m' for k in MODULES)
          and actual.get('CMDLINE_FORCE','n')=='n','hardware or boot policy drift')
    return changes


def environment(root):
    e=env.compiler()
    e.update(HOME=str(root/'home'),TMPDIR=str(root/'tmp'),CARGO_NET_OFFLINE='true',
             PYTHONDONTWRITEBYTECODE='1',CC='clang',LC_ALL='C',LANG='C')
    return e


def wrapped(root,args,work=None):
    work=work or root/'linux'
    check(work.is_relative_to(root) and work.resolve()==work,'work path')
    cmd=['/usr/bin/bwrap','--die-with-parent','--unshare-all','--new-session','--cap-drop','ALL',
         '--ro-bind','/usr','/usr','--symlink','usr/lib','/lib','--symlink','usr/bin','/bin',
         '--symlink','usr/bin','/sbin','--proc','/proc','--dev','/dev','--tmpfs','/tmp',
         '--dir','/run','--ro-bind',root,root,'--chdir',work]
    # Keep personal files, the live system, earlier builds and the network out of this namespace.
    for path in [env.P,env.RUST,TOOLS/'pkg58',env.PRIVATE,Path('/etc/ssl'),Path('/etc/ld.so.cache')]:
        check(path.resolve()==path and path.exists(),'tool location '+str(path))
        cmd+=['--ro-bind',path,path]
    for name in ('tmp','home','out','stage'):
        path=root/name
        if path.is_dir():
            check(path.resolve()==path and path.stat().st_uid==os.getuid(),'scratch link')
            cmd+=['--bind',path,path]
    return cmd+['--',*args]


def job(root,e,label,args,timeout=240,work=None):
    return limit.run('clk79-'+label,wrapped(root,args,work),HERE,e,deadline=timeout)


def make(root,e,label,args,jobs,timeout=240):
    cmd=['/usr/bin/make','-C',root/'linux','O='+str(root/'out'),'LLVM=1','ARCH=arm64','LOCALVERSION=',
         'BINDGEN='+str(TOOLS/'pkg58/bindgen-kernel.py'),'-j'+str(jobs),*args]
    return job(root,e,label,cmd,timeout)


def host(root,e):
    proofs=[]
    for tool in HOST_TESTS:
        evidence=job(root,e,tool[:-3],['/usr/bin/python3','-IB',root/'linux/tools/asahi'/tool])
        log=evidence/'build.log'
        check(log.stat().st_size>0,'empty host test')
        proofs.append(dict(file=tool,source=sha(root/'linux/tools/asahi'/tool),
                           evidence=str(evidence.relative_to(ROOT)),log=sha(log)))
    save(root/'host.json',(json.dumps(proofs,indent=2)+'\n').encode())


def ready(root):
    conf=root/'out/.config'
    validate(conf)
    check((root/'out/include/config/kernel.release').read_text().strip()==REL,'release mismatch')
    data=json.loads((root/'host.json').read_bytes())
    check(tuple(r['file'] for r in data)==HOST_TESTS,'test set')
    for item in data:
        path=ROOT/item['evidence']
        check(path.parent==TOOLS/'logs' and sha(path/'build.log')==item['log'] and
              json.loads((path/'result.json').read_text())['rc']==0 and
              sha(root/'linux/tools/asahi'/item['file'])==item['source'],'test evidence changed')


def setup(root,e,jobs):
    if not (root/'host.json').exists():host(root,e)
    conf=root/'out/.config'
    if not os.path.lexists(conf):
        conf.write_bytes(desired())
    validate(conf)
    make(root,e,'rust',['rustavailable'],jobs)
    make(root,e,'config',['olddefconfig'],jobs)
    print('Config',validate(conf),flush=True)
    job(root,e,'validate',['/usr/bin/python3','-IB',TOOLS/'pkg58/validate-config.py',
          root/'linux/arch/arm64/configs/asahi.config',conf])
    make(root,e,'prepare',['prepare'],jobs)
    ready(root)


def objects(root,e,jobs):
    ready(root)
    targets=['drivers/pci/controller/pcie-apple.o',
             'drivers/net/wireless/apple/centauri/t6050/centauri_pci.o','apple/'+BOARD]
    make(root,e,'changes',targets,jobs,timeout=540)
    items=['arch/arm64/boot/dts/'+t if t.endswith('.dtb') else t for t in targets]
    results={p:sha(root/'out'/p) for p in items}
    check(results[items[-1]]!=tree.STAMP,'unchanged DTB')
    save(root/'objects.json',(json.dumps(results,indent=2)+'\n').encode())


def compile_all(root,e,jobs):
    ready(root)
    rows=json.loads((root/'objects.json').read_bytes())
    check(len(rows)==3 and all(sha(root/'out'/p)==v for p,v in rows.items()),'objects changed')
    make(root,e,'full',['Image','modules','dtbs'],jobs,timeout=2200)
    ready(root)


@contextlib.contextmanager
def exclusive():
    fd=os.open(LOCK,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        st=os.fstat(fd)
        check(st.st_uid==os.getuid() and stat.S_ISREG(st.st_mode) and st.st_nlink==1,'accelerator lock')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
    finally:os.close(fd)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('action',choices=['host','prepare','objects','compile','stage','verify'])
    p.add_argument('--jobs',type=int,choices=range(1,9),default=1)
    args=p.parse_args()
    os.umask(0o077)
    tree.identity()
    r=args.root
    with tree.lock(r),exclusive():
        e=environment(r)
        verify_inputs(r)
        if args.action=='host':host(r,e)
        elif args.action=='prepare':setup(r,e,args.jobs)
        elif args.action=='objects':objects(r,e,args.jobs)
        elif args.action=='compile':compile_all(r,e,args.jobs)
        elif args.action=='stage':
            import evidence
            evidence.stage(r,e,args.jobs)
        else:ready(r)


if __name__=='__main__':main()
