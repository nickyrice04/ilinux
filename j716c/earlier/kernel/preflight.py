"""Read only the relevant EFI files. Save a verified loader copy in the private project."""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare as p
from prepare import need, digest

EFI=Path('/boot/efi')
STAGE='aurora/stage2.bin'
NEXT='aurora/stage2-eye71.bin'
LOCAL=p.HERE/'loaders-58-71'
MANIFEST='5ad950899f8b748a8f72cc7722b118635f802a1211c7ef1dc7bf55eb4d36ddd0'
BOARD=p.TREE
OLD='aurora/v10'
CHUNK=3899392
BODY='9212c5b3e78e7d9ce3899f69226fdf30e03cc8818155b4746ce7e9a18adc2f58'

def paths(slot):
    return b';'.join((slot+'/'+leaf).encode() for leaf in ('Image.gz',BOARD,'initramfs.cpio.gz'))

def convert(suffix,esp,root):
    before=b'boot='+esp.encode()+b';'+paths(OLD)+b'\nchosen.bootargs='
    need(suffix.startswith(before) and re.fullmatch(rb'[ -~]+\n',suffix[len(before):]),'Unexpected stage 2 format')
    args=suffix[len(before):-1].decode().split()
    need([x for x in args if x.startswith('root=')]==['root=PARTUUID='+root] and
         [x for x in args if x.startswith('rootflags=')]==['rootflags=subvol=@,noatime,compress=zstd'] and
         'rdinit=/init' in args and suffix.count(paths(OLD))==1,'Wrong root partition or flags')
    after=suffix.replace(paths(OLD),paths(p.SLOT),1)
    need(after.replace(paths(p.SLOT),paths(OLD),1)==suffix and paths(OLD) not in after,'Unexpected edits')
    return after

def derive(data):
    rec=p.system_checks()
    need(digest(data)==rec['stage2_files'][rec['committed']] and
         digest(data[:CHUNK])==BODY,'EFI loader differs from boot measurement')
    ids={}
    for line in Path('/etc/fstab').read_text().splitlines():
        items=line.split()
        if len(items)>2 and items[1] in ('/','/boot/efi') and items[0].startswith('PARTUUID='):
            value=items[0].split('=')[1]
            need(re.fullmatch('[0-9a-f-]{36}',value) and items[1] not in ids,'Unexpected partition map')
            ids[items[1]]=value
    return data[:CHUNK]+convert(data[CHUNK:],ids[str(EFI)],ids['/'])

def checked():
    p.authenticate()
    p.read(p.OUT/'manifest.json',MANIFEST)
    return p.verify(p.OUT)

def classify(marker):
    if marker is None:
        return 'absent'
    if re.fullmatch(rb'spent\naurora/[a-zA-Z0-9_-]{1,80}\.bin\n',marker):
        return 'spent'
    if marker.startswith(b'armed\n'):
        return 'armed'
    return 'unrecognized'

def firmware():
    need(p.run('/usr/bin/findmnt','-no','SOURCE,FSTYPE','--mountpoint',EFI).strip()=='/dev/nvme0n1p3 vfat',
         'Unexpected EFI mount')
    # Only read fixed, absolute names. Python, including all parsing and writing, stays unprivileged.
    sudo=['/usr/bin/sudo','--']
    def absent(name):
        result=subprocess.run([*sudo,'/usr/bin/test','!','-e',EFI/name],cwd='/',timeout=120)
        if result.returncode==0:return True
        subprocess.run([*sudo,'/usr/bin/test','-e',EFI/name],check=True,cwd='/',timeout=120)
        return False
    def marker():
        if absent('aura-try'):return None
        return subprocess.check_output([*sudo,'/usr/bin/head','-c','256','--',EFI/'aura-try'],cwd='/',timeout=120)
    previous=marker()
    state=classify(previous)
    print('Aura trial marker:',state,flush=True)
    free=absent(NEXT) and absent(p.SLOT)
    def cat(name):
        return subprocess.check_output([*sudo,'/usr/bin/cat','--',EFI/name],cwd='/',timeout=120)
    rec=p.system_checks()
    original=cat(STAGE)
    modified=derive(original)
    for name,pin in rec['files'].items():
        need(digest(cat(OLD+'/'+name))==pin,'Current EFI differs from measured boot at '+name)
    need(cat(STAGE)==original and marker()==previous,'Boot selection changed during read')
    snapshot={'marker':state,'free':free,'efi_checked':True,'selection_changed':False}
    if previous is not None:
        snapshot['sample_sha256']=digest(previous)
        snapshot['sample_length']=len(previous)
        if re.fullmatch(rb'(?:spent|armed)\naurora/[a-zA-Z0-9_-]{1,80}\.bin\n',previous):
            snapshot['target']=previous.splitlines()[1].decode()
    return {STAGE:original,NEXT:modified},snapshot

def local_files():
    need(LOCAL.resolve()==LOCAL,'Unexpected loader path')
    data=(LOCAL/STAGE).read_bytes()
    expected={STAGE:digest(data),NEXT:digest(derive(data))}
    need(p.inventory(LOCAL)==expected,'Loader readback failed')

def inspect():
    checked()
    blobs,snapshot=firmware()
    if not os.path.lexists(LOCAL):
        with tempfile.TemporaryDirectory(dir=p.HERE) as td:
            dest=Path(td)/'loaders'
            (dest/'aurora').mkdir(parents=True)
            for name,data in blobs.items():
                (dest/name).write_bytes(data)
            need(not os.path.lexists(LOCAL),'Local copy already exists')
            dest.rename(LOCAL)
    local_files()
    with tempfile.NamedTemporaryFile(mode='w',dir=p.HERE,delete=False) as f:
        json.dump(snapshot,f,indent=2)
        f.write('\n')
    os.replace(f.name,p.HERE/'efi-check.json')
    print('EFI default and three v10 files verified. Both loader copies are in the private project.')
    print('No EFI or system files changed. No trial selected by this command.')
    if snapshot['marker'] not in ('absent','spent') or not snapshot['free']:
        raise SystemExit('Stop before reboot. A trial may already be queued or a slot occupied. Leave EFI alone.')

def test():
    for data,expected in [(None,'absent'),(b'spent\naurora/stage2-v10-j716s.bin\n','spent'),
                          (b'armed\naurora/other.bin\n','armed'),(b'spent\n','unrecognized'),
                          (b'spent\naurora/test.bin\narmed\n','unrecognized')]:
        need(classify(data)==expected,'Trial state')
    esp='e'*36
    root='1'*36
    args=b'rdinit=/init root=PARTUUID='+root.encode()+b' rootflags=subvol=@,noatime,compress=zstd'
    base=b'boot='+esp.encode()+b';'+paths(OLD)+b'\nchosen.bootargs='+args+b'\n'
    out=convert(base,esp,root)
    need(out.endswith(args+b'\n') and out.count(p.SLOT.encode()+b'/')==3,'Unexpected conversion')
    for wrong in (base+b'\n',base.replace(b'v10',b'v9'),base.replace(b'rdinit=/init',b''),
                  base.replace(root.encode(),esp.encode()),base.replace(esp.encode(),root.encode()),
                  base.replace(b'@,',b'@home,'),base[:-1]+b' root=other\n'):
        try:convert(wrong,esp,root)
        except ValueError:continue
        raise ValueError('Unexpected acceptance')
    print('Three-path replacement and seven malformed boot records checked.')

if __name__=='__main__':
    os.umask(0o077)
    need(os.getuid()==os.geteuid()!=0,'Start without sudo')
    if sys.argv[1:]==['--read-efi']:inspect()
    elif sys.argv[1:]==['--verify-copy']:checked();local_files()
    elif sys.argv[1:]==['--test']:test();checked()
    else:raise SystemExit('Use --test, --read-efi, or --verify-copy')
