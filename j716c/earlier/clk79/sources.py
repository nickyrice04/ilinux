#!/usr/bin/python3 -IB
"""Recover the four upstream commits by object ID and compare the touched files with the 79 tree."""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
DATA=HERE/'sources'
HIST=ROOT/'sleep/upstream/adjacent/git/aurora-silicon-linux.git'
BASE_REPO=ROOT/'kernel/upstream/linux-delta/.git'
BASE='eaa4888ea110be7d054c0d8c04de44b90971fc0d'
SERIES=(
    (6510,'520e173f368e80beb41bb8b67224023aac7aa7f8'),
    (6510,'8392bb34b0f9ad2a0f2fc350c877d519faabda7c'),
    (6511,'e4022eee8891b2eb06dbfb08e16d67b2e8385ab9'),
    (6512,'6ae28f54df7b212526c058ead7edaa1b5a1a1cc3'),
)
ENV=dict(PATH='/usr/bin',LC_ALL='C',GIT_OPTIONAL_LOCKS='0',GIT_NO_LAZY_FETCH='1',
         GIT_CONFIG_GLOBAL='/dev/null',GIT_CONFIG_NOSYSTEM='1',GIT_NO_REPLACE_OBJECTS='1',
         GIT_ALLOW_PROTOCOL='')
ALLOWED={
    'drivers/pci/controller/pcie-apple-test.c','drivers/pci/controller/pcie-apple.c',
    'tools/asahi/pcie-adopted-clkpm-tests.py','tools/asahi/pciec-policy-tests.py',
    'tools/asahi/centauri-physical-recovery-tests.c','tools/asahi/centauri-recovery-tests.py',
    'arch/arm64/boot/dts/apple/t6050-j716c.dts',
    *('drivers/net/wireless/apple/centauri/t6050/'+x for x in
      ['centauri_pci.c','centauri_pci_test.c','centauri_t6050.h'])
}


def check(ok,why):
    if not ok:raise ValueError(why)


def git(repo,*args):
    return sp.check_output(['/usr/bin/git','--git-dir='+str(repo),*args],
                           env=ENV,stdin=sp.DEVNULL,timeout=10,stderr=sp.PIPE)


def blob(data):
    return sp.check_output(['/usr/bin/git','hash-object','--stdin'],input=data,env=ENV).decode().strip()


def save(path,data):
    check(path.resolve()==path,'unexpected symlink')
    if os.path.lexists(path):
        check(path.is_file() and path.read_bytes()==data,'existing file differs: '+path.name)
        return
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open('xb') as f:
        f.write(data)
        os.fchmod(f.fileno(),0o400)


def origin(repo,rev,path,online):
    check(path in ALLOWED and re.fullmatch('[0-9a-f]{40}',rev),'source identity')
    raw=git(repo,'ls-tree',rev,'--',path).decode().strip()
    mode,kind,oid,name=raw.split()
    check(name==path and mode in ('100644','100755') and kind=='blob','upstream type')
    dest=DATA/'blobs'/oid
    if dest.is_file():data=dest.read_bytes()
    else:
        for db in (repo,HIST if repo!=HIST else BASE_REPO):
            try:
                data=git(db,'cat-file','blob',oid)
                break
            except sp.CalledProcessError:pass
        else:
            check(online,'missing blob '+oid+' for '+path)
            url='https://raw.githubusercontent.com/aurora-silicon/linux/'+rev+'/'+path
            print('Fetching',oid[:10],path,flush=True)
            data=sp.check_output(['/usr/bin/curl','-q','--proto','=https','--max-time','32',
                                  '--retry','1','--max-filesize','1048576','-fsS',url],stdin=sp.DEVNULL)
    check(len(data)<1048576 and blob(data)==oid,'wrong blob '+path)
    save(dest,data)
    return data


def merge(path,base,old,new):
    if base==old:return new
    with tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
        names=[Path(tmp)/k for k in ('release79','parent','upstream')]
        for name,data in zip(names,(base,old,new),strict=True):name.write_bytes(data)
        proc=sp.run(['/usr/bin/git','merge-file','--diff3','-p',*names],env=ENV,
                    stdout=sp.PIPE,stdin=sp.DEVNULL,timeout=5)
        if proc.returncode:
            check(0<proc.returncode<128 and b'<<<<<<< ' in proc.stdout,'merge error')
            text=proc.stdout
            for name in names:text=text.replace(os.fsencode(name),name.name.encode())
            save(DATA/'overlap'/path,text)
            return None
        return proc.stdout


def diff(path,before,after):
    return b''.join(difflib.diff_bytes(difflib.unified_diff,before.splitlines(True),
        after.splitlines(True),fromfile=b'a/'+path.encode(),tofile=b'b/'+path.encode()))


def records(online):
    seen=set()
    for i,(pr,head) in enumerate(SERIES,1):
        parent=git(HIST,'rev-parse',head+'^').decode().strip()
        subject=git(HIST,'show','-s','--format=%s',head).decode().strip()
        files=git(HIST,'diff-tree','--no-commit-id','-r','--name-only',head).decode().splitlines()
        for path in files:
            check(path in ALLOWED and path not in seen,'scope or order change')
            seen.add(path)
            old=origin(HIST,parent,path,online)
            new=origin(HIST,head,path,online)
            base=origin(BASE_REPO,BASE,path,online)
            edited=merge(path,base,old,new)
            print(i,'conflict' if edited is None else ('clean' if base==old else 'three-way'),path)
            row=dict(index=i,pr=pr,commit=head,parent=parent,path=path,title=subject,
                     old=blob(old),new=blob(new),base=blob(base))
            save(DATA/'review'/('upstream-'+str(i))/(path+'.diff'),diff(path,old,new))
            if base!=old:
                save(DATA/'review'/('branch-'+str(i))/(path+'.diff'),diff(path,old,base))
            if edited is not None:
                check(edited!=base,'empty change')
                save(DATA/'review'/('merged-'+str(i))/(path+'.diff'),diff(path,base,edited))
                save(DATA/'blobs'/blob(edited),edited)
                row['result']=blob(edited)
            yield row
    check(seen==ALLOWED,'missing change')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fetch',action='store_true')
    args=p.parse_args()
    os.umask(0o077)
    rows=list(records(args.fetch))
    body=(json.dumps(rows,indent=2)+'\n').encode()
    save(DATA/'origins.json',body)
    print('origins',hashlib.sha256(body).hexdigest())


if __name__=='__main__':main()
