#!/usr/bin/python3 -IB
"""Exercise Aura's exact FAT/chainload routines with a synthetic GPT. No device paths accepted."""
import argparse
import binascii
import errno
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import resource
import shutil
import stat
import struct
import subprocess as sp
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent
KERNEL=HERE.parents[1]/'kernel'
ROOT=KERNEL.parents[1]
sys.path[:0]=[str(HERE),str(HERE.parent),str(KERNEL)]
import gpt
import build
import receipts
from build import sha,need
from ktrial import bootchain as bc
from ktrial.fat import Fat

WRITER='a4d674b58c5e2ac4c08ec555d45a74c9bae3fceac3bb08551565e3efc0e03feb'
BASE=ROOT/'kernel/loaders-58-71/aurora/stage2.bin'
DEFAULT='0449c2c5e110719b6e8b64f2d3946435a694f6e60b1e294603806a812509ade7'
V10=ROOT/'kernel/trial-71/fallback/aurora/v10'
TYPE='c12a7328-f81f-11d2-ba4b-00a0c93ec93b'
FAULTS=('normal','write','lost','flush','verify','wrong','changed')
MIB=1<<20
BS=4096
SIZE=300*MIB
FIRST=MIB//BS
SECTORS=SIZE//BS+2*FIRST
DEFAULT_PATH=bc.DEFAULT_STAGE2

def writer():
    path=KERNEL/'tests/fatwriter.py'
    need(sha(path)==WRITER,'test writer changed')
    spec=importlib.util.spec_from_file_location('testwriter',path)
    obj=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

def inputs(name,policy):
    need(re.fullmatch(r'eye[0-9]{2,3}[a-z]?',name) and policy in ('plain','guarded','guarded-legacy'),
         'trial name')
    bundle=KERNEL/'bundles'/name
    path,plan,_,_=receipts.find(name,policy)
    need(sha(bundle/'bundle.json')==plan['bundle']['bundle_json_sha256'],'bundle digest')
    need(sha(BASE)==DEFAULT==plan['base']['default_stage2_sha256'],'different fallback')
    other=bundle/'loaders'/(policy+'.bin')
    name2=bc.stage2_name(plan['slot'])
    meta=plan['efi']['stage2']
    need(meta['path']==name2 and sha(other)==meta['sha256'] and other.stat().st_size==meta['size'],
         'candidate loader')
    base,candidate=bc.parse_stage2(BASE.read_bytes()),bc.parse_stage2(other.read_bytes())
    need(base.kind and base.slot=='aurora/v10' and candidate.kind==base.kind and
         candidate.esp==base.esp and candidate.slot==plan['slot'],'slot or loader mismatch')
    paths={DEFAULT_PATH:BASE,name2:other}
    for src,loader,expected,file in ((V10,base,plan['base'],BASE),
                  (bundle/'efi'/candidate.slot,candidate,plan['expect'],other)):
        entries={k:src/k for k in bc.PAYLOAD}
        measures={k:v for k,v in expected['measurements'].items() if k in
                  ('next-stage','esp-kernel','esp-dtb','esp-initramfs')}
        for rel,f in entries.items():
            h=sha(f)
            if loader==candidate:
                need([h,f.stat().st_size]==plan['efi']['payload'][loader.slot+'/'+rel],'plan vs payload')
        need(bc.measurements(file.read_bytes(),{k:p.read_bytes() for k,p in entries.items()})==measures,
             'measurements')
        paths.update({loader.slot+'/'+k:p for k,p in entries.items()})
    for k in ('armed','spent'):
        need(plan['marker'][k].encode()==bc.marker_bytes(k,name2),'marker differs from plan')
    return dict(plan=sha(path),name=name,policy=policy,marker=name2,base=base,candidate=candidate,
                paths=paths,digests={k:sha(v) for k,v in paths.items()})

def table(identity):
    """One 300 MiB partition on a 4 KiB sector synthetic NVMe namespace."""
    last=FIRST+SIZE//BS-1
    mbr=bytearray(BS)
    struct.pack_into('<B3sB3sII',mbr,446,0,b'\0\x02\0',0xee,b'\xff'*3,1,SECTORS-1)
    mbr[510:512]=b'\x55\xaa'
    entries=bytearray(gpt.COUNT*gpt.STRIDE)
    struct.pack_into(gpt.ROW,entries,0,gpt.guid(TYPE),gpt.guid(identity),FIRST,last,0,'EFI'.encode('utf-16le'))
    def header(h,t,p):
        n=struct.calcsize(gpt.HEADER)
        v=bytearray(BS)
        struct.pack_into(gpt.HEADER,v,0,b'EFI PART',0x10000,n,0,0,h,t,2+gpt.BLOCKS,SECTORS-2-gpt.BLOCKS,
                         gpt.guid(gpt.DISK),p,gpt.COUNT,gpt.STRIDE,binascii.crc32(entries))
        struct.pack_into('<I',v,16,binascii.crc32(v[:n]))
        return v
    return {0:mbr,1:header(1,SECTORS-1,2),2:entries,
            SECTORS-1-gpt.BLOCKS:entries,SECTORS-1:header(SECTORS-1,1,SECTORS-1-gpt.BLOCKS)}

def assemble(root,part,identity):
    need(root==root.resolve() and root.parent==Path('/dev/shm') and root.stat().st_uid==os.getuid() and
         not root.stat().st_mode&0o077 and part==root/'esp.raw' and part.resolve()==part and
         part.is_file() and part.stat().st_size==SIZE,'private disposable fixture')
    disk=root/'disk.raw'
    with disk.open('xb') as f,part.open('rb') as src:
        f.truncate(SECTORS*BS)
        for n,blob in table(identity).items():
            f.seek(n*BS)
            f.write(blob)
        pos=0
        while pos<SIZE:
            try:pos=os.lseek(src.fileno(),pos,os.SEEK_DATA)
            except OSError as e:
                if e.errno==errno.ENXIO:break
                raise
            end=os.lseek(src.fileno(),pos,os.SEEK_HOLE)
            need(pos<end<=SIZE,'invalid sparse range')
            f.seek(FIRST*BS+pos)
            while pos<end:
                block=os.pread(src.fileno(),min(MIB,end-pos),pos)
                need(block,'short read')
                f.write(block)
                pos+=len(block)
    disk.chmod(0o400)
    return disk

def scenes(target):
    path=target['marker']
    armed=bc.marker_bytes('armed',path)
    yield 'armed',armed
    yield 'spent',bc.marker_bytes('spent',path)
    yield 'absent',None
    yield 'tiny',b'armed\n'
    yield 'unterminated',armed[:-1]
    yield 'crlf',armed.replace(b'\n',b'\r\n')
    yield 'utf8',b'armed\n\x80\n'
    yield 'semicolon',b'armed\naurora/bad;bad;bad\n'
    yield 'dot',b'armed\naurora/../stage2.bin\n'
    yield 'missing',b'armed\naurora/stage2-missing.bin\n'
    yield 'uppercase',b'armed\n'+path.upper().encode()+b'\n'
    yield 'padded',armed.ljust(BS,b'!')
    yield 'oversized',armed.ljust(BS+1,b'!')
    yield 'later-stage',armed
    yield 'proxy',armed
    yield 'long-name',b'armed\n'+b'k'*128+b'\n'

def fixture(folder,model,kind,contents):
    w=writer()
    esp=w.mkfs(folder/'esp.raw',300,'-F','32','-S','4096','-s','1')
    v=w.Writer(esp)
    try:
        if kind=='proxy':v.write_file('aura-proxy',b'lab\n')
        for dest,src in model['paths'].items():
            v.write_file(dest,src.read_bytes())
        if contents is not None:
            c=v.write_file('aura-try',contents)
            sector=FIRST+v.offset(c)//BS
        else:sector=0
    finally:v.close()
    status,report,files=w.fsck(esp)
    need(status==0,'synthetic fsck.fat failed '+report[-210:])
    with esp.open('rb') as f:
        fat=Fat(lambda o,n:os.pread(f.fileno(),n,o),SIZE)
        need(fat.kind==32 and fat.bps==fat.cluster_bytes==BS,'wrong FAT geometry')
        if contents is not None:
            entry=fat.lookup(bc.MARKER)
            need(fat.read_file(entry)==contents and FIRST+fat.cluster_offset(entry.cluster)//BS==sector,
                 'marker disagrees')
        for p,h in model['digests'].items():
            need(hashlib.sha256(fat.read_file(fat.lookup(p))).hexdigest()==h,'FAT payload differs')
    return assemble(folder,esp,model['base'].esp),sector

def predicted(kind,contents,fault):
    # Return per-boot [selection, writes, flushes, readback, durable spent].
    # The second and third boots use a fresh controller, without injection.
    need(fault in FAULTS,'fault case')
    armed,path=bc.stage1_marker(contents)
    allowed=armed=='armed'
    valid=kind in ('armed','uppercase','padded','later-stage','proxy')
    durable=False
    rows=[]
    for i in range(3):
        problem=fault if i==0 else 'normal'
        taking=allowed and not durable and (i>0 or kind!='later-stage')
        write=taking and problem!='changed'
        flush=write and problem!='write'
        verify=flush and problem!='flush'
        if verify and problem!='lost':durable=True
        chosen=path if taking and valid and problem=='normal' else ''
        rows.append((chosen,int(write),int(flush),int(verify),int(durable)))
    return rows

def check_one(disk,sector,m,kind,contents,fault):
    expect=predicted(kind,contents,fault)
    with tempfile.TemporaryDirectory(dir=disk.parent) as temp:
        folder=Path(temp)
        lines=[str(sector),fault]
        target=[]
        def row(path,loader,enable,chosen,proxy,counts):
            number=len(target)
            lines.append('\t'.join([loader.esp+';'+path,'yes' if enable else 'no','',chosen,'yes' if proxy else 'no']))
            target.append([number,int(bool(chosen)),int(proxy),*counts])
        for j,(chosen,*counts) in enumerate(expect):
            if j:lines.append('@restart')
            active=m['candidate'] if chosen else m['base']
            loader=m['marker'] if chosen else DEFAULT_PATH
            shutil.copyfile(m['paths'][loader],folder/str(len(target)))
            row(DEFAULT_PATH,active,j>0 or kind!='later-stage',chosen,kind=='proxy',counts)
            # Follow the two exact config lines parsed by ktrial. Exercise
            # each referenced file through Aura's own GPT and FAT code.
            if kind=='armed' and fault=='normal' and j<2:
                for p in active.paths():
                    shutil.copyfile(m['paths'][p],folder/str(len(target)))
                    row(p,active,False,'',False,counts)
        (folder/'requests').write_text('\n'.join(lines)+'\n')
        cmd=[*build.BOX,'--ro-bind',disk,'/disk','--ro-bind',folder,'/expect',
             '--ro-bind',build.OUT/'selector','/selector','--chdir','/tmp','--','/selector']
        p=sp.run(cmd,capture_output=True,text=True,timeout=20,stdin=sp.DEVNULL)
        if p.returncode:
            # The loader prints partition identities. Only retain a generic failure.
            raise RuntimeError(f'{kind} {fault}: isolated loader returned {p.returncode}')
        got=[list(map(int,line.split()[1:])) for line in p.stdout.splitlines() if line.startswith('CHECK ')]
        need([x[:-1] for x in got]==target,f'{kind} {fault}: observed {got}, expected {target}')
        need(all(a[-1]<b[-1] for a,b in zip(got,got[1:])),'no additional disk reads')
        return dict(scene=kind,fault=fault,reads=got[-1][-1],calls=len(got),selected=[bool(v[0]) for v in expect],
                    first_spent=bool(expect[0][-1]),first_writes=expect[0][1],first_flushes=expect[0][2])

def run(name,policy,full):
    need(os.getuid()==os.geteuid()==1000 and sys.flags.isolated and sha(BASE)==DEFAULT,'owner only')
    need(shutil.disk_usage('/dev/shm').free>2**30,'insufficient tmpfs')
    lease=Path('/run/user/1000/eyelinux-v10.lock')
    fd=os.open(lease,os.O_CLOEXEC|os.O_NOFOLLOW|os.O_RDWR)
    try:
        s=os.fstat(fd)
        need(stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and s.st_nlink==1,'shared lock')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        proof=build.verify()
        m=inputs(name,policy)
        results=[]
        started=time.monotonic()
        for kind,contents in scenes(m):
            if kind!='armed' and not full:continue
            need(time.monotonic()-started<140,'time budget')
            with tempfile.TemporaryDirectory(dir='/dev/shm') as t:
                disk,sector=fixture(Path(t),m,kind,contents)
                for fault in (FAULTS if full and kind=='armed' else ['normal']):
                    result=check_one(disk,sector,m,kind,contents,fault)
                    print(kind,fault,' → '.join('trial' if a else 'default' for a in result['selected']),flush=True)
                    results.append(result)
        need(build.verify()==proof and m==inputs(name,policy),'changed evidence')
        return dict(version=1,key=name,policy=policy,full=full,plan=m['plan'],build=proof,writer=WRITER,
                    probe=sha(Path(__file__)),payload=m['digests'],results=results,
                    elapsed=time.monotonic()-started,calls=sum(r['calls'] for r in results))
    finally:os.close(fd)

if __name__=='__main__':
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--policy',default='guarded')
    p.add_argument('--full',action='store_true')
    a=p.parse_args()
    out=run(a.name,a.policy,a.full)
    proof=Path(tempfile.mkdtemp(dir=HERE,prefix='proof-'+a.name+'-'))/'report.json'
    proof.write_text(json.dumps(out,indent=2)+'\n')
    print(proof,out['calls'],'calls in %.1fs'%out['elapsed'])
