#!/usr/bin/python3 -IB
"""Build the unchanged b19/b20 Rust image loader, with private memory-backed sector I/O."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess as sp
import tarfile
import tempfile
import tomllib

HERE=Path(__file__).resolve().parent
SUMMIT=HERE.parents[1]
UP=SUMMIT/'kernel/upstream'
RUST=SUMMIT/'toolchain/rust'
TOOL='9c1a38aced9e702a338f691f6a50934dddcf86c83208c743027c6a2068688110'
AURA={'b19':'b226aae125ac8ada2a227a786d1c57aeb9ac99f4',
      'b20':'faaeed17ca249a81b1a377b64afef770c19c7b6b'}
FAT='7d505fbfa37a945af5549517f47c1d2e87a8333e'
PINS={
    'Cargo.lock':'61a96c4e0b89f0ba3f132db5aef0a245bb211454d110a8fcbdd0d2b66c83a078',
    'src/gpt.rs':'6e71a78029598ad362bd2a82b59b840855b262eb5cd0e6a3e40daa091d4a4bb7',
    'src/chainload.rs':'ba6657478883e9d4df2f88d60028b5a48d31b26b399a4804735ca06e5078833a',
    'src/nvme.rs':'3823a3044207bb5f5f62eaa76865b071e597425f2ac7db3d22002619a8a76877',
    'src/trial.rs':'6c6ce0b57f32118462b6d06d34157c08309956c9afb7f2b6c0a4b56c729a7a0e',
}
BOX=['/usr/bin/bwrap','--unshare-all','--new-session','--die-with-parent',
     '--cap-drop','ALL','--ro-bind','/usr','/usr','--symlink','usr/bin','/bin',
     '--symlink','usr/lib','/lib','--dev','/dev','--proc','/proc','--tmpfs','/tmp',
     '--clearenv','--setenv','PATH','/usr/bin','--setenv','LANG','C','--setenv','HOME','/tmp']
DIST=HERE/'crates'
OUT=HERE/'out'
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(p):
    need(p==p.resolve() and stat.S_ISREG(p.stat().st_mode),'input type '+p.name)
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def git(path,*args):
    return sp.check_output(['/usr/bin/git','-C',path,*args],env={'HOME':'/nonexistent','PATH':'/usr/bin'},
                           timeout=8)
def deps():
    for branch,rev in AURA.items():
        path=UP/('aura-'+branch)
        need(git(path,'rev-parse','HEAD').decode().strip()==rev,'wrong Aura tree')
        for relative,key in PINS.items():
            need(sha(path/'rust'/relative)==key,'changed '+relative)
    dep=tomllib.loads((UP/'aura-b19/rust/Cargo.lock').read_text())['package']
    need(any(x['name']=='fatfs' and x['source'].endswith('#'+FAT) for x in dep),'fatfs version')
    records={x['name']:(x['version'],x['checksum']) for x in dep if x['name'] in ('log','bitflags','uuid')}
    need(set(records)=={'bitflags','log','uuid'},'missing crate')
    return records
def prepare():
    DIST.mkdir(mode=0o700,exist_ok=True)
    need(DIST==DIST.resolve(),'crate path')
    for name,(version,pin) in deps().items():
        filename=f'{name}-{version}.crate'
        dest=DIST/filename
        if not os.path.lexists(dest):
            url=f'https://static.crates.io/crates/{name}/{filename}'
            data=sp.check_output(['/usr/bin/curl','-qfsS','--proto','=https','--connect-timeout','10',
                      '--max-time','35','--retry','2','--max-filesize','2500000',url],timeout=118)
            need(hashlib.sha256(data).hexdigest()==pin,'download hash')
            with dest.open('xb') as fp:fp.write(data)
        need(sha(dest)==pin,'crate changed')
        print(name,version,pin[:12])
def unpack(data,target):
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        items=t.getmembers()
        need(0<len(items)<2000 and sum(v.size for v in items)<24000000 and
             all(v.isfile() or v.isdir() for v in items),'unexpected archive')
        t.extractall(target,filter='data')
def inventory():
    records=deps()
    for name,(version,h) in records.items():
        need(sha(DIST/f'{name}-{version}.crate')==h,'unverified crate '+name)
    need(sha(RUST/'bin/rustc')==TOOL,'compiler changed')
    return dict(compiler=TOOL,Aura=AURA,modules=PINS,crates=records,fatfs=FAT,
                wrapper=sha(HERE/'host.rs'),builder=sha(Path(__file__)))
def compile_in(work):
    spec=inventory()
    src=work/'src'
    src.mkdir()
    for key in PINS:
        if key.startswith('src/'):
            shutil.copyfile(UP/'aura-b19/rust'/key,src/Path(key).name)
    shutil.copyfile(HERE/'host.rs',src/'host.rs')
    unpack(git(UP/'fatfs-7d505fbf','archive',FAT,'src','Cargo.toml'),src/'fatfs')
    crates=[]
    for name,(version,pin) in spec['crates'].items():
        data=(DIST/f'{name}-{version}.crate').read_bytes()
        need(hashlib.sha256(data).hexdigest()==pin,'crate hash')
        unpack(data,src)
        crates.append((name,f'{name}-{version}'))
    crates.append(('fatfs','fatfs'))
    target=work/'out'
    target.mkdir()
    host=[*BOX,'--ro-bind',src,'/src','--ro-bind',RUST,'/rust','--bind',target,'/out',
          '--chdir','/out','--setenv','LD_LIBRARY_PATH','/rust/lib','--setenv','CARGO_PKG_VERSION','0',
          '--','/rust/bin/rustc','--sysroot=/rust','-C','opt-level=1','-C','codegen-units=1',
          '-C','debuginfo=0','-C','panic=abort','-L','dependency=/out']
    def rust(*args):sp.run([*host,*args],check=True,timeout=65)
    def link(name):return ['--extern',f'{name}=/out/lib{name}.rlib']
    for name,folder in crates:
        pkg=tomllib.loads((src/folder/'Cargo.toml').read_text())['package']
        extras=[]
        if name=='fatfs':
            extras+=link('log')+link('bitflags')
            for feature in ('lfn','alloc','explicit-fat32'):
                extras+=['--cfg',f'feature="{feature}"']
        rust('--crate-name',name,'--crate-type=lib','--edition='+pkg['edition'],
             *extras,'/src/'+folder+'/src/lib.rs')
    rust('--crate-name','selector','--edition=2021',*link('uuid'),*link('fatfs'),
         '/src/host.rs','-o','selector')
    need(spec==inventory(),'inputs changed during build')
    spec['exe']=sha(target/'selector')
    with tempfile.TemporaryDirectory(dir=HERE) as tm:
        t=Path(tm)/'publish'
        t.mkdir()
        shutil.copyfile(target/'selector',t/'selector')
        (t/'selector').chmod(0o500)
        (t/'receipt.json').write_text(json.dumps(spec,indent=2)+'\n')
        need(not os.path.lexists(OUT),'existing output')
        t.rename(OUT)
def verify():
    info=inventory()
    info['exe']=sha(OUT/'selector')
    need(json.loads(json.dumps(info))==json.loads((OUT/'receipt.json').read_bytes()),'selector changed')
    return info
if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('prepare','build','verify'))
    a=p.parse_args()
    if a.action=='prepare':prepare()
    else:
        if a.action=='build':
            need(not os.path.lexists(OUT),'an existing selector is preserved')
            with tempfile.TemporaryDirectory(dir='/dev/shm') as t:compile_in(Path(t))
        print(verify()['exe'])
