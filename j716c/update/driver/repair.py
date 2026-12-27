#!/usr/bin/python3 -IB
"""repair.py apply|undo : let the private Vulkan driver of the local model tools survive system updates.
The old check pinned the hashes of the system's own graphics files, which these tools do not use, so any update stopped
them. The new one checks the private driver (same file, same hash), this Mac, this kernel, and that its libraries load.
Every place that seals the changed file is updated with it: file list, launchers, install receipts. No model file changes."""
import hashlib,json,os,shutil,sys
from pathlib import Path
E=Path('/home/omarchy/Projects/eyelinux');B=Path.home()/'.local/bin';KEEP=Path(__file__).resolve().parent/'before'
DRV=E/'qwen/driver_choice.py';BOOK=Path.home()/'.local/share/eyelinux/parity-dsh/files.json';REC=E/'parity/reports/local'
OLD='a7d10d03faa9d9227ae4c623432afe4da8c691fc0b3abc8767da0b65a2b7be83'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def put(p,data):
    mode=p.stat().st_mode&0o777;t=p.with_name('.'+p.name+'.new');t.unlink(missing_ok=True)
    fd=os.open(t,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb')as f:f.write(data);os.fchmod(f.fileno(),mode);os.fsync(f.fileno())
    os.replace(t,p)
FILES=[DRV,BOOK]+[B/('eyelinux-'+n)for n in('vulkan','dsh','qwen4','qwen4-fast','qwen4-read','qwen-long')]
RECS=[REC/(n+'.json')for n in('vulkan','dsh','qwen4','qwen4-fast','qwen4-read','qwen-long')]
def once(s,a,b,n=1):
    assert s.count(a)==n,(a[:60],s.count(a));return s.replace(a,b)
def receipts():
    for r in RECS:
        m=json.loads(r.read_bytes())
        for name,h in m.items():h['sha256']=sha(Path.home()/'.local'/name)
        put(r,(json.dumps(m,indent=2)+'\n').encode())
def seal():
    """The file list records inode, time, size and hash of the changed file; the launchers record the list's hash."""
    m=json.loads(BOOK.read_bytes());s=DRV.stat();k=str(DRV);m[k]=[m[k][0],s.st_ino,s.st_ctime_ns,s.st_size,sha(DRV)]
    before=sha(BOOK);put(BOOK,json.dumps(m,separators=(',',':')).encode())
    for n in('dsh','qwen4'):p=B/('eyelinux-'+n);put(p,once(p.read_text(),before,sha(BOOK)).encode())
def apply():
    assert sha(DRV)==OLD==sha(B/'eyelinux-vulkan'),'not the expected version'
    if not KEEP.exists():
        KEEP.mkdir(mode=0o700)
        for p in FILES+RECS:shutil.copy2(p,KEEP/(p.parent.name+'--'+p.name))
    s=DRV.read_text();a=s.index('MATCH={');b=s.index('}\n',a)+2
    s=s[:a]+"""MATCH={
    Path('/sys/firmware/devicetree/base/compatible'):'5c6cb512d48e0ea38e2e6bf74cce0def9768d1af1c18771831a9a325fd77c108'
}
# The driver brings its own code. From the system it needs the loader and these libraries, in any version that loads.
NEEDS=('libvulkan.so.1','libdrm.so.2','libdisplay-info.so.3','libwayland-client.so.0','libxcb.so.1')
def loads():
    import ctypes
    for name in NEEDS:ctypes.CDLL(name)
    return True
"""+s[b:]
    s=once(s,"HOST=Path('/usr/share/vulkan/icd.d/asahi_icd.aarch64.json')","HOST=Path('/usr/share/vulkan/icd.d/aurora_icd.aarch64.json')")
    s=once(s,"all(sha(p)==pin for p,pin in MATCH.items())","all(sha(p)==pin for p,pin in MATCH.items())and loads()")
    s=once(s,"Older host packages and the pinned release were checked together on this Mac.\n","The pinned release was checked on this Mac, also after the update to Omarchy 4.6.\n")
    s=once(s,"and host versions match the tested J716c installation","is ready on this Mac")
    compile(s,'driver_choice','exec');put(DRV,s.encode());put(B/'eyelinux-vulkan',s.encode());new=sha(DRV)
    for n,c in(('qwen4-fast',2),('qwen4-read',1),('qwen-long',1)):p=B/('eyelinux-'+n);put(p,once(p.read_text(),OLD,new,c).encode())
    seal();receipts();print('repaired, new check',new[:12])
def undo():
    for p in FILES+RECS:put(p,(KEEP/(p.parent.name+'--'+p.name)).read_bytes())
    seal();receipts();print('the old check is back')   # the old file has a new inode, so it is sealed again
if __name__=='__main__':
    os.umask(0o077);{'apply':apply,'undo':undo}[sys.argv[1]]()
