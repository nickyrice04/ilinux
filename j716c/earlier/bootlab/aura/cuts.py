#!/usr/bin/python3 -IB
"""Load the public synthetic power-loss images with the real Aura FAT code.

Every path and disk layout is a constant. No EFI device, VM, access to
a real boot configuration or actual NVMe I/O. All writes go to scratch RAM.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import resource
import subprocess as sp
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import probe as p
from probe import BS, FIRST, SIZE, build, need, sha
from ktrial.common import Refused
EXPORT=p.KERNEL/'evidence/vfat-rehearsal-20261221'
PIN='2c955e0069e16853a43f32f56ff5aee7baf79d6aa7aebaa5b1af4ee2fb059c19'
SYS=p.KERNEL/'work/vfat'
UID='b5cef206-3ced-40b6-a1b5-6eec76fb36a9'
A='aurora/rehearsal-a.bin'
S='aurora/rehearsal-0.bin'
ARMED=f'armed\n{A}\n'.encode()
OLD=f'spent\n{S}\n'.encode()
STALE=f'armed\n{S}\n'.encode()
DEFAULT=b'synthetic default stage2 '
CANDIDATE=b'synthetic trial stage2 '


def manifest():
    path=EXPORT/'EXPORT.json'
    need(sha(path)==PIN,'export changed')
    d=json.loads(path.read_bytes())
    need(sha(SYS/'wlog.py')==d['tools']['rehearsal_sources']['wlog.py'],'wlog changed')
    sys.path.insert(0,str(SYS))
    import wlog
    sys.path.pop(0)
    need(Path(wlog.__file__)==SYS/'wlog.py','wrong decoder')
    return d['files'],wlog


def source(meta,name):
    src=EXPORT/name
    need(src.resolve()==src and src.is_file() and src.parent==EXPORT and
         src.stat().st_size==meta[name]['bytes'] and sha(src)==meta[name]['sha256'],
         'evidence changed')
    return src


def states(meta,wlog,group,job):
    sn=job['serial']
    src=source(meta,group+'-'+sn+'.wlog.zst')
    data=sp.check_output(['/usr/bin/zstd','-qdc',src],timeout=10,stdin=sp.DEVNULL)
    recs,_=wlog.parse(data)
    events=wlog.events(recs,wlog.Layout(BS,FIRST,SIZE//BS,FIRST+SIZE//BS,256))
    rows,_=wlog.enumerate_states(events,job['stop_mark'],exhaustive_max=10,samples=512)
    return rows


def raw_view(read):
    """Both strict (complete FAT chain) and physically readable one-cluster interpretations."""
    fs=p.Fat(read,SIZE)
    need(fs.kind==32 and fs.bps==fs.cluster_bytes==BS,'expected FAT32 fixture')
    entries=[e for e in fs.entries(fs.root_cluster) if e.matches('aura-try') and not e.is_dir]
    need(len(entries)<=1,'duplicate marker')
    if not entries:
        return 'absent',False,0
    e=entries[0]
    if e.size==0:
        return 'empty',False,0
    need(0<e.size<=BS,'unexpected marker size')
    o=fs.cluster_offset(e.cluster)
    content=read(o,e.size)
    kind={ARMED:'armed',OLD:'spent',STALE:'stale',bytes(len(OLD)):'zeros'}.get(content,'other')
    try:
        need(fs.read_file(e)==content,'inconsistent strict view')
        bad=False
    except Refused:
        bad=True
    return kind,bad,FIRST+o//BS


def packet(folder,sector,armed,trial):
    """Two consecutive Stage 1 starts, the second with the spent marker."""
    main=f'{UID};{p.DEFAULT_PATH}'
    choice=A if trial else ''
    rows=[str(sector),'normal','\t'.join([main,'yes','',choice,'no']),
          '@restart','\t'.join([main,'yes','','','no'])]
    (folder/'requests').write_text('\n'.join(rows)+'\n')
    for name,tag,n in [('0',CANDIDATE,16384) if trial else ('0',DEFAULT,8192),('1',DEFAULT,8192)]:
        (folder/name).write_bytes((tag*(n//len(tag)+1))[:n])
    w=int(armed)
    return [[0,int(trial),0,w,w,w,w],[1,0,0,0,0,0,w]]


def start(disk,expect,sector,armed,trial):
    want=packet(expect,sector,armed,trial)
    cmd=[*build.BOX,'--ro-bind',disk,'/disk','--ro-bind',expect,'/expect',
         '--ro-bind',build.OUT/'selector','/selector','--chdir','/tmp','--','/selector']
    cp=sp.run(cmd,capture_output=True,text=True,timeout=8,stdin=sp.DEVNULL)
    got=[list(map(int,s.split()[1:])) for s in cp.stdout.splitlines() if s.startswith('CHECK ')]
    if cp.returncode or [a[:-1] for a in got]!=want:
        raise RuntimeError('selection or writes differ, status %d, %d complete loads'%
                           (cp.returncode,len(got)))
    return [a[-1] for a in got]


def disk_run(meta,wlog,group,job,count,scan):
    sn=job['serial']
    cases=states(meta,wlog,group,job)
    need(len(cases)==count,'state enumeration changed')
    with tempfile.TemporaryDirectory(dir='/dev/shm',prefix='eye-cut-') as tmp:
        root=Path(tmp)
        expect=root/'expect'
        expect.mkdir()
        before=root/'esp.raw'
        sp.run(['/usr/bin/zstd','--sparse','-qd',source(meta,sn+'.fs.zst'),'-o',before],
               check=True,timeout=15,stdin=sp.DEVNULL)
        disk=p.assemble(root,before,UID)
        disk.chmod(0o600)
        with disk.open('r+b',buffering=0) as d:
            def read(o,n):
                need(0<=o<=SIZE and 0<=n<=SIZE-o,'read outside synthetic FAT')
                return os.pread(d.fileno(),n,FIRST*BS+o)
            def write(b,data):
                need(0<=b<SIZE//BS and len(data)==BS,'bad block')
                need(os.pwrite(d.fileno(),data,(FIRST+b)*BS)==BS,'short fixture write')
            undo={b:read(b*BS,BS) for case in cases for b in case.blocks}
            previous={}
            for case in cases:
                # Apply each state to the same base. Never carry over a write
                # that belongs to another prefix or volatile-cache subset.
                for b in previous.keys()-case.blocks.keys():
                    write(b,undo[b])
                for b,block in case.blocks.items():
                    if previous.get(b)!=block:write(b,block)
                previous=case.blocks
                need(all(read(b*BS,BS)==case.blocks.get(b,v) for b,v in undo.items()),'overlay contamination')
                kind,broken,sector=raw_view(read)
                armed=kind in ('armed','stale')
                trial=kind=='armed'
                checks=None
                if not scan:
                    try:
                        checks=start(disk,expect,sector,armed,trial)
                    except RuntimeError as exc:
                        raise RuntimeError(f'{sn} {case.kind} {case.label} {kind} strict-broken={broken}: {exc}') from exc
                yield dict(disk=sn,group=group,kind=case.kind,label=case.label,state=case.digest(),
                           marker=kind,broken_chain=broken,selected_trial=trial if checks else None,
                           spent=armed if checks else None,reads=checks)


def inventory(rows):
    return {k:dict(Counter(r[k] for r in rows)) for k in ('marker','disk','kind')}


def main():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    os.nice(max(0,19-os.nice(0)))
    need(os.getuid()==os.geteuid()!=0 and __debug__,'use a normal account without -O')
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--scan',action='store_true',help='only inventory marker bytes and strict FAT views')
    opts=ap.parse_args()
    meta,wlog=manifest()
    binary=build.verify()['exe']
    before=time.monotonic()
    rows=[]
    for group in ('cuts','recovery'):
        data=json.loads(source(meta,group+'-manifest.json').read_bytes())
        plan=json.loads(source(meta,group+'-analysis.json').read_bytes())
        counts={d['serial']:d['states_unique'] for d in plan['disks']}
        for job in data['disks']:
            sn=job['serial']
            out=list(disk_run(meta,wlog,group,job,counts.pop(sn),opts.scan))
            print(sn,len(out),'states',sum(r['broken_chain'] for r in out),'broken',flush=True)
            rows+=out
        need(not counts,'missing disk')
    need(len(rows)==884,'total count')
    need(build.verify()['exe']==binary,'selector changed')
    flags=[r for r in rows if r['broken_chain']]
    print('All',inventory(rows))
    print('Broken',inventory(flags))
    if opts.scan:return
    need(all(r['reads'] and len(r['reads'])==2 and min(r['reads'])>0 for r in rows),'incomplete')
    proof=dict(schema=1,script=sha(Path(__file__)),selector=binary,manifest=PIN,
               driver=sha(HERE/'host.rs'),writer=sha(HERE/'probe.py'),parser=sha(SYS/'wlog.py'),
               strict=sha(p.KERNEL/'ktrial/fat.py'),seconds=time.monotonic()-before,
               totals=inventory(rows),broken=inventory(flags),checks=rows)
    folder=Path(tempfile.mkdtemp(dir=HERE,prefix='cuts-'))
    (folder/'result.json').write_text(json.dumps(proof,sort_keys=True,indent=1)+'\n')
    print('OK',len(rows)*2,'calls',folder)


if __name__=='__main__':main()
