"""Install or remove just the CPU placement option in the local x264 launcher."""
import hashlib,os,stat,subprocess as sp,sys,tempfile
from pathlib import Path
D=Path(__file__).resolve().parent
A=D.parent
DIR=A.parent/'cpu/codec'
BIN=DIR/'ffmpeg.py'
LAUNCH=Path.home()/'.local/bin/eyelinux-ffmpeg'
ORIGINAL=A/'before/ffmpeg.py'
NEW=D/'ffmpeg.py'
OLD='07b013accaa7cfdc1c43d5190053c6902ba9e60a24488ac15a93ec162606a733'
UPDATED='6d2026b7bab14bb8f7e4397fe4743451758c98427abf5a6ca307b95351a66f79'
CODEC='72bc3e6e2cc2b09a0a5d3df75568c906d0000dcee3dd77090dcbf34c5ad8f4f4'

def check(v,why):
    if not v:raise RuntimeError(why)
def verify_file(p,digest):
    x=p.lstat()
    check(stat.S_ISREG(x.st_mode) and x.st_nlink==1 and x.st_uid==os.getuid() and x.st_mode&0o022==0,
          'unexpected file '+str(p))
    check(hashlib.sha256(p.read_bytes()).hexdigest()==digest,'changed file '+str(p))
def replace(src,dest):
    with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False)as tmp:
        tmp.write(src.read_bytes())
        os.fchmod(tmp.fileno(),0o700)
        tmp.flush()
        os.fsync(tmp.fileno())
    try:os.replace(tmp.name,dest)
    finally:Path(tmp.name).unlink(missing_ok=True)
def common():
    check(os.getuid()==os.geteuid()==1000 and LAUNCH.is_symlink() and LAUNCH.resolve()==BIN,
          'expected the existing user command')
    s=DIR.lstat()
    check(stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and s.st_mode&0o022==0,'wrong folder')
    verify_file(ORIGINAL,OLD)
    verify_file(DIR/'selected/libx264.so.165',CODEC)
def test(active):
    verify_file(BIN,UPDATED if active else OLD)
    for args in ([[],['--efficient']] if active else [[]]):
        sp.run([str(LAUNCH),*args,'--check'],stdin=sp.DEVNULL,timeout=8,check=True)
def change(active):
    common()
    verify_file(NEW,UPDATED)
    test(not active)
    replace(NEW if active else ORIGINAL,BIN)
    try:test(active)
    except BaseException:
        verify_file(BIN,UPDATED if active else OLD)
        replace(ORIGINAL if active else NEW,BIN)
        raise
if __name__=='__main__':
    os.umask(0o077)
    if os.getuid()!=1000 or os.geteuid()!=1000:raise SystemExit('Run without sudo.')
    sys.path.insert(0,str(A))
    from trial import lease
    with lease():
        if sys.argv[1:]==['install']:change(True)
        elif sys.argv[1:]==['remove']:change(False)
        elif sys.argv[1:]==['check']:common();test(True)
        else:raise SystemExit('Specify install, remove or check.')

