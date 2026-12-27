#!/usr/bin/python3 -IB
"""Compile a mock driver and exercise its runtime links in an ARM64 guest only."""
from pathlib import Path
import datetime,hashlib,json,os,re,subprocess as sp,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare import HERE, OUT, HELPER, SRC, SOURCE, require, digest
sys.path.insert(0,str(HERE.parent/'toolchain'))
from smc import Controller

B=HERE.parent/'sleep/build'
K=B/'kvirt'
IMG=K/'arch/arm64/boot/Image'
QEMU=B/'qemu-src/build/qemu-system-aarch64'
TEST=HERE/'src/qpm'

def thermal():
    require(Path('/sys/class/power_supply/macsmc-ac/online').read_text().strip()=='1','need AC')
    die,power=Controller().read()
    require(die<60 and power<128,'cool first')

def main():
    os.umask(0o077)
    require(os.getuid()==os.geteuid()==1000,'run unprivileged')
    require((K/'include/config/kernel.release').read_text().strip()=='7.3.0','test kernel')
    require((TEST/'link_flags.h').read_text()==HELPER and HELPER in (SRC/SOURCE).read_text(),
            'wrong test function')
    thermal()
    d=Path(tempfile.mkdtemp(prefix='virt-',dir=HERE/'lab'))
    print(d,flush=True)
    env=dict(PATH=str(B/'tools/bin')+':/usr/bin',HOME=str(d),LC_ALL='C',ARCH='arm64',TMPDIR=str(d))
    def run(*argv,out,timeout=50):
        thermal()
        with (d/out).open('xb') as log:
            sp.run(['/usr/bin/nice','-n','19',*argv],cwd=d,env=env,stdin=sp.DEVNULL,
                    stdout=log,stderr=sp.STDOUT,timeout=timeout,check=True)
    run('make','-C',K,'M='+str(TEST),'MO='+str(d),'-j1','W=1','modules',out='build.log')
    run('gcc','-static','-Os','-Wall','-Wextra','-Werror','-o',d/'init',TEST/'init.c',out='init.log')
    ko=d/'avd_link_test.ko'
    with (d/'list').open('x') as f:
        f.write('dir /dev 0755 0 0\nnod /dev/console 0600 0 0 c 5 1\n')
        f.write(f'file /init {d}/init 0755 0 0\nfile /{ko.name} {ko} 0644 0 0\n')
    run(K/'usr/gen_init_cpio',d/'list',out='guest.cpio')
    # No disk, host filesystem, accelerated execution, networking or monitor.
    run(QEMU,'-M','virt','-cpu','max,pauth-impdef=on','-accel','tcg','-smp','1','-m','512',
           '-nodefaults','-no-user-config','-net','none','-display','none','-monitor','none',
           '-no-reboot','-serial','stdio','-kernel',IMG,'-initrd',d/'guest.cpio',
           '-append','console=ttyAMA0 rdinit=/init loglevel=8 panic=1',out='guest.log')
    data=(d/'guest.log').read_text()
    for line in data.splitlines():
        if 'AVD_LINK:' in line or '@@ J716C' in line:print(line)
    require('@@ J716C_LINK PASSED' in data and re.search(r'AVD_LINK: checks=\d+ errors=0',data)
            and not re.search(r'WARNING:|BUG:|Oops:|Call trace:|Kernel panic|failure line=', data),
            'failed guest check')
    require(not re.search('warning:|error:',(d/'build.log').read_text()),'compiler warning')
    files=[OUT,TEST/'link_flags.h',TEST/'init.c',TEST/'avd_link_test.c',Path(__file__),
           K/'.config',IMG,QEMU,d/'guest.log',d/'build.log',ko,d/'guest.cpio']
    result={'time':datetime.datetime.now(datetime.timezone.utc).isoformat(),'guest':str(d),
            'sha256':{p.name:digest(p.read_bytes()) for p in files}}
    with (HERE/'evidence'/(d.name+'.json')).open('x') as f:json.dump(result,f,indent=2)

if __name__=='__main__':main()
