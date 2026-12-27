#!/usr/bin/python3 -IB
"""Reconstruct the trial kernel pair and boot it and the fallback only in a disposable QEMU guest."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import signal
import subprocess as sp
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path[:0]=[str(HERE),str(ROOT/'bootlab'),str(ROOT/'kernel')]
import tree,build,receipt
from tree import STOCK,REL,sha,check
from ktrial import cli,payload
import run as vm

PROGRAMS={
    'bootlab/run.py':'3717253e123f860569a7948af8539c81f913fc4334757c7cf3a03b856d1d70ec',
    'bootlab/gpt.py':'bcb1fe7e6639a847e7b99da148ad7a1f66c1a746cc15cf33670838de31738546',
    'bootlab/witness.c':'c326fdfc89fee42cf8101217f4ddb0dbff35d14de7f0117d5444b2e5dae2937e',
    'kernel/ktrial/payload.py':'7988a35994d412d9ec82704b688e99476c287628114f0ef22ff04f1a11abcc93'}
KTOOL='d6e7c4ad830dbdc7939eaec54feee7e560b4eba6b817e6b1028159def535dc9f'
FILES=('kernel/drivers/soc/apple/apple-sart.ko','kernel/drivers/nvme/host/nvme-apple.ko',
       'kernel/lib/raid/raid6/raid6_pq.ko','kernel/lib/raid/xor/xor.ko','kernel/fs/btrfs/btrfs.ko')
KEY='clk79'
ACTIONS=((KEY,'stage'),('v10','recover'),(KEY,'negative'),('v10','recover'))
CONTROL=ROOT/'kernel/bundles/eye79'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def check_inputs():
    for name,value in PROGRAMS.items():
        check(sha(ROOT/name)==value,'different boot harness '+name)
    check(cli.tool_digest()==KTOOL and sha(vm.VM)==vm.VM_SHA,'different trial tool or emulator')


def control():
    m=json.loads(receipt.regular(CONTROL/'bundle.json'))
    prefix=f'root/usr/lib/modules/{STOCK}/'
    check(m['release']==STOCK and m['provenance']['package_sha256']==tree.PACKAGE and
          m['provenance']['kind']=='upstream-signed','signed-package control')
    table={name[len(prefix):]:row[0] for name,row in m['files'].items() if name.startswith(prefix)}
    return CONTROL/'root/usr/lib/modules'/STOCK,table


def root_modules(raw,release,table):
    def read(*args):
        return sp.run(['/usr/bin/bsdtar',*args],input=raw,check=True,stderr=sp.PIPE,
                      stdout=sp.PIPE,env=vm.ENV,timeout=10).stdout
    lines=read('-tf','-').decode().splitlines()
    prefix=f'usr/lib/modules/{release}/'
    check([s for s in lines if s.endswith('.ko')]==[prefix+x for x in FILES],
          'unexpected initramfs module names or order')
    check(lines.count('init')==1,'init entry')
    init=read('-xOf','-','init')
    positions=[]
    digests={}
    for rel in FILES:
        path=prefix+rel
        value=digest(read('-xOf','-',path))
        check(value==table[rel],'root module differs '+rel)
        digests[rel]=value
        needle=('insmod /'+path+' || ').encode()
        check(init.count(needle)==1,'expected insmod command')
        positions.append(init.index(needle))
    check(positions==sorted(positions) and b'switch_root' in init and b'root=PARTUUID=' in init,
          'wrong early boot actions')
    return digests


def reconstruct(work,release,source,table):
    check(release in (STOCK,REL) and source.name==release and source.resolve()==source,'module source')
    target=work/'input'
    target.mkdir()
    # Copied into a private merged-usr view. Never run depmod on a live tree.
    root=work/'root'
    dest=root/'usr/lib/modules'/release
    shutil.copytree(source,dest,symlinks=True)
    for p in dest.rglob('*'):
        check(not p.is_symlink(),'link in copied module tree')
        if not p.is_dir():
            check(p.is_file() and sha(p)==table[str(p.relative_to(dest))],'changed source '+p.name)
    check(sum(1 for p in dest.rglob('*') if p.is_file())==len(table),'incomplete isolated copy')
    (root/'lib').symlink_to('usr/lib')
    prior=payload.HOME
    try:
        # Only the factory's temporary staging location changes. All tool,
        # program, module and boot-record checks remain those of ktrial.
        payload.HOME=work
        (work/'rehearsal/tmp').mkdir(parents=True)
        _,_,builder=payload.tools()
        initramfs=payload.ramdisk(builder,root,release,payload.record())
        kernel=payload.image_gz(dest)
    finally:
        payload.HOME=prior
    image=gzip.decompress(kernel)
    check(image[56:60]==b'ARM\x64' and digest(image)==table['vmlinuz'],'ARM64 payload')
    pins=(release,digest(kernel),digest(initramfs))
    if release==STOCK:check(pins==vm.CANDIDATES['eye79'],'control reconstruction')
    modules=root_modules(initramfs,release,table)
    for name,raw in zip((*vm.FILES,'Image'),(kernel,initramfs,image)):
        tree.save(target/name,raw)
    return target,pins,modules


def verify_trial(row,pins,action):
    rel,kernel,initrd=pins
    check(row['release']==rel and row['kernel_gz']==kernel and row['initramfs']==initrd,
          'other payload in guest')
    check(row['action']==action and 0<row['seconds']<121 and 0<row['peak_C']<72,'run bounds')
    if action=='negative':
        check(row['witness']==[vm.BADROOT] and 'rootflags=subvol=@missing ' in row['line'],
              'bad subvolume should not boot')
    else:
        expected=[f'WITNESS root={rel} page=16384 nvme=4096 subvol=@ pid=1',
                  *(f'WITNESS module={m} live signed' for m in vm.NAMES),'WITNESS PASS '+action]
        check(row['rc']==0 and row['witness']==expected and 'rootflags=subvol=@ ' in row['line'],
              'incomplete proof for '+action)
    check(' module.sig_enforce=1 ' in row['line'] and 'bootlab.release='+rel+' ' in row['line'],
          'guest boot arguments')


def cold_sequence(work,log,controller,doc,pair,pins):
    check(pins[0]==REL and KEY not in vm.CANDIDATES,'unexpected boot profile')
    # Only an in-process entry for the VM runner. No ktrial slot or hardware
    # installer is registered. The virtual machine has no access to the ESP.
    vm.CANDIDATES[KEY]=pins
    try:
        target=work/'virtual'
        target.mkdir()
        disk,doc['fixture']=vm.prepare(target)
        inputs={KEY:pair,'v10':vm.pair(target,'v10')}
        for i,(name,action) in enumerate(ACTIONS):
            folder=log/str(i)
            folder.mkdir()
            expected=vm.CANDIDATES[name]
            check(tuple(sha(inputs[name]/f) for f in vm.FILES)==expected[1:] and
                  (inputs[name]/'Image').read_bytes()==gzip.decompress((inputs[name]/'Image.gz').read_bytes()),
                  'changed artifact before guest start')
            outcome=vm.boot(target,name,inputs[name],action,disk,controller,folder)
            verify_trial(outcome,expected,action)
            check(outcome['key']==name and outcome['line']==vm.commandline(name,action),'command mismatch')
            doc['trials'].append(outcome)
    finally:
        vm.CANDIDATES.pop(KEY)


def settings():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    for sig in (signal.SIGHUP,signal.SIGTERM):
        signal.signal(sig,signal.default_int_handler)
    tree.identity()
    check_inputs()
    check(shutil.disk_usage(tree.RAM).free>3*2**30,'private tmpfs too full')


def validate(doc,ids,table):
    receipt.pinned(doc,dict(complete=True,hardware=False,installer=False,source=ids,tool=KTOOL,vm=vm.VM_SHA,
                           harness=PROGRAMS,module_bytes={k:table[k] for k in FILES}))
    pins=tuple(doc['pins'])
    check(len(pins)==3 and pins[0]==REL and
          all(len(x)==64 and all(c in '0123456789abcdef' for c in x) for x in pins[1:]),'candidate hashes')
    check([(t['key'],t['action']) for t in doc['trials']]==list(ACTIONS),'sequence changed')
    for t,(key,action) in zip(doc['trials'],ACTIONS):
        verify_trial(t,pins if key==KEY else vm.CANDIDATES['v10'],action)


def program():
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--control',action='store_true',help='rebuild the signed 79 control pair, no VM')
    group.add_argument('--test',action='store_true',help='boot local and fallback in QEMU')
    group.add_argument('--verify',type=Path,help='rebuild local payload and compare saved VM evidence')
    args=p.parse_args()
    settings()
    with build.exclusive(),tempfile.TemporaryDirectory(prefix='clk-boot-',dir=tree.RAM) as tmp:
        work=Path(tmp)
        ctr=vm.Controller()
        check(vm.sample(ctr)[1]<60,'start below 60 C')
        if args.control:
            _,pins,modules=reconstruct(work,STOCK,*control())
            print('Reproduced stock 79 pair',pins,'and',len(modules),'root modules')
            return
        ids,table=receipt.inspect()
        pair,pins,modules=reconstruct(work,REL,receipt.MODULE_BASE,table)
        if args.verify:
            path=args.verify.absolute()
            check(path.name=='guest.json' and path.parent.parent==ROOT/'logs' and
                  path.parent.name.startswith('clkboot-'),'wrong proof path')
            doc=json.loads(receipt.regular(path))
            validate(doc,ids,table)
            check(tuple(doc['pins'])==pins and doc['module_bytes']==modules and
                  doc['runner']==sha(Path(__file__)),'different reconstruction')
            for i,t in enumerate(doc['trials']):
                raw=receipt.regular(path.parent/str(i)/(t['key']+'-'+t['action']+'.log'))
                check(digest(raw)==doc['logs'][i],'changed guest output')
                check(all(s in raw.decode().splitlines() or (s==vm.BADROOT and s in raw.decode())
                          for s in t['witness']),'witness absent from guest output')
            print('Verified offline trial and two recoveries',pins)
            return
        log=Path(tempfile.mkdtemp(prefix='clkboot-',dir=ROOT/'logs'))
        print('Output',log,flush=True)
        doc=dict(complete=False,hardware=False,installer=False,vm=vm.VM_SHA,harness=PROGRAMS,
                 tool=KTOOL,source=ids,pins=list(pins),runner=sha(Path(__file__)),
                 module_bytes=modules,trials=[])
        cold_sequence(work,log,ctr,doc,pair,pins)
        doc['logs']=[sha(log/str(i)/(k+'-'+a+'.log')) for i,(k,a) in enumerate(ACTIONS)]
        doc['complete']=True
        validate(doc,ids,table)
        tree.save(log/'guest.json',(json.dumps(doc,indent=2)+'\n').encode())
        print('Verified virtual trial, stock recovery, missing root and second stock recovery')


if __name__=='__main__':program()
