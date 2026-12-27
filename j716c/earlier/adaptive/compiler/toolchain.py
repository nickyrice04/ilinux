"""Private, verified compiler for a source-identical comparison. No package installation."""
from pathlib import Path
import base64,hashlib,json,os,subprocess as sp,sys,tempfile
D=Path(__file__).resolve().parent
BASE=Path.home()/'eyelinux/build/night'
SIGNED_BY='68B3537F39A313B3E574D06777193F152BDBE6A6'
MIRROR='https://arm-mirror.omarchy.org/aarch64/extra/'
ARCHIVE={
 'clang':(23146868,'d3b3acd0424d89a3e492f4a8cf2b91243e07c3f67a69b806b64323e5fa6c4173'),
 'clang-libs':(29299636,'c09a7335b9480f2ea43199346d8e49e389138781ebf1843c46d35f0e83eecef8'),
 'compiler-rt':(2382376,'556f478b940e7377490250fc275a27b5442ce0dfae65f40ca03c8caf85bd995f'),
 'llvm-libs':(37605744,'219b45309f06a02907d47876f104c920534f4b54a99bf926915ad93c674850d8')}
def need(v,msg):
    if not v:raise ValueError(msg)
def digest(file):
    with file.open('rb')as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def root():
    p=Path((D/'folder').read_text().strip())
    need(os.getuid()==os.geteuid()==1000 and p.parent==BASE and p.name.startswith('toolchains.') and
         p.is_dir() and not p.is_symlink() and p.stat().st_uid==os.getuid() and
         p.stat().st_mode&0o077==0,'private folder required')
    return p
def verify(name):
    p=root()
    size,pin=ARCHIVE[name]
    fields=dict(v.split('\n',1)for v in (p/(name+'.desc')).read_text().strip().split('\n\n'))
    fn=name+'-23.1.7-1.2-aarch64.pkg.tar.xz'
    need(fields['%FILENAME%']==fn and int(fields['%CSIZE%'])==size and
         fields['%SHA256SUM%']==pin,'different repository metadata')
    file=p/fn
    if not file.exists():
        with tempfile.TemporaryDirectory(dir=p)as here:
            local=Path(here)/fn
            sp.run(['/usr/bin/curl','--disable','--proto','=https','--silent','--show-error','--fail',
                    '--max-time','85','--max-filesize',str(size),'-o',str(local),MIRROR+fn],check=True,timeout=93)
            need(digest(local)==pin,'download checksum')
            local.replace(file)
    need(file.is_file() and not file.is_symlink() and file.stat().st_size==size and digest(file)==pin,'archive hash')
    ring=Path('/usr/share/pacman/keyrings/archlinuxarm.gpg')
    need(SIGNED_BY in ring.with_name('archlinuxarm-trusted').read_text() and
         SIGNED_BY not in ring.with_name('archlinuxarm-revoked').read_text(),'unexpected signing key')
    sig=base64.b64decode(fields['%PGPSIG%'],validate=True)
    with tempfile.TemporaryDirectory(dir=p) as here:
        binary=ring
        if ring.read_bytes().startswith(b'-----BEGIN PGP PUBLIC KEY BLOCK-----'):
            binary=Path(here)/'archlinuxarm.gpg'
            sp.run(['/usr/bin/gpg','--no-options','--homedir',here,'--batch','--no-autostart',
                    '--output',binary,'--dearmor',ring],timeout=5,check=True)
        result=sp.run(['/usr/bin/gpgv','--homedir',here,'--status-fd','1','--keyring',str(binary),'-',file],
                      input=sig,stdout=sp.PIPE,stderr=sp.PIPE,timeout=20)
        valid=[row.split()[2] for row in result.stdout.splitlines() if row.startswith(b'[GNUPG:] VALIDSIG ')]
        need(result.returncode==0 and valid==[SIGNED_BY.encode()],'missing official Arch Linux ARM signature')
    print(name,'size, SHA-256 and signature verified',flush=True)
    return file
def env(prefix):
    return dict(PATH='/usr/bin:/bin',HOME=str(root()),LANG='C.UTF-8',TMPDIR=str(root()),
                LD_LIBRARY_PATH=str(prefix/'usr/lib'))
def build():
    p=root()
    need(not (p/'toolchain').exists(),'existing private compiler')
    verified=[verify(name)for name in ARCHIVE]
    with tempfile.TemporaryDirectory(dir=p) as here:
        prefix=Path(here)/'tools'
        prefix.mkdir()
        for file in verified:
            sp.run(['/usr/bin/bsdtar','-xf',file,'-C',prefix,'--no-same-owner','--no-same-permissions',
                    '--no-xattrs','usr'],timeout=65,check=True)
        cli=prefix/'usr/bin/clang'
        need(cli.resolve().is_relative_to(prefix) and cli.is_file(),'local clang executable')
        version=sp.check_output([cli,'--version'],env=env(prefix),text=True,timeout=6)
        print(version.splitlines()[0],flush=True)
        need('23.1.7' in version and 'aarch64' in version,'unexpected compiler')
        receipt=dict(compiler=version.splitlines()[0],binary=digest(cli),signed_by=SIGNED_BY,
                     archives={f.name:digest(f) for f in verified})
        (prefix/'toolchain.json').write_text(json.dumps(receipt,indent=2)+'\n')
        prefix.rename(p/'toolchain')
if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]!=['--prepare']:raise SystemExit('Pass --prepare to verify the private compiler.')
    build()
