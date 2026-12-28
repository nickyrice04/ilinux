#!/usr/bin/python3 -IB
"""Our own kernel for daily sleep: Aurora's 7.3 branch (kernel 100 and what they merged after it) with five reviewed fixes. Builds only; installs nothing.
  config   checks source and tools, writes the configuration of the signed kernel 100 with our name (light, also on battery)
  objects  compiles the changed files first (needs mains power, like all below: summit/toolchain/limit.py watches power, heat and memory)
  all      the whole kernel     stage   a clean module folder with its record in stage/"""
from pathlib import Path
import hashlib,json,os,shutil,subprocess as sp,sys,tempfile,time
HERE=Path(__file__).resolve().parent; SUMMIT=HERE.parents[1]; TOOLS=SUMMIT/'toolchain'
sys.path.insert(0,str(TOOLS))
import env,limit
from env import need,sha
SRC,OUT,STAGE,RUST=HERE/'src',HERE/'out',HERE/'stage',HERE/'rust'
PKG=HERE.parent/'next100/dl/pkg'; STOCK=PKG/'x/usr/lib/modules/7.3.0-1-100-ARCH'
REL='7.3.0-1-100-eye1-ARCH'; BASE='1ce5def3908e'; NEO='32856bdbbd5b1cb5665b1e23e895274b1af93e6a'
TREES={'kernel 100: aurora 1ce5def3908e':'8247eafafe6a15af919cd58372024cbf95694382','aurora release/7.3.0-neo 32856bdbbd5b':'ee09a5f3a615b7aac9294ef375aad7cacd4eb3d9'}   # Aurora's own tree checksums
SELF={'LOCALVERSION'}   # the only setting that may differ from the signed kernel 100
def cfg(p):
    t={}
    for s in p.read_text().splitlines():
        if s.startswith('CONFIG_'): k,v=s.split('=',1); t[k[7:]]=v
        elif s.startswith('# CONFIG_') and s.endswith(' is not set'): t[s.split()[1][7:]]='n'
    return t
def git(*a): return sp.check_output(['git','-C',SRC,*a],text=True).strip()
def source():
    log=dict(reversed(l.split('|',1)) for l in git('log','--format=%T|%s').splitlines())
    for name,tree in TREES.items(): need(log.get(name)==tree,'not Aurora\'s source: '+name)
    need(git('status','--porcelain')=='','the source has changes that are not recorded')
    need((SRC/'localversion.10-pkgrel').read_text()=='-1-100\n','version file')
    return [l for l in git('log','--reverse','--format=%h %s').splitlines()][2:]
def tools():
    e=env.compiler(); P=env.P
    e.update(PATH=f'{RUST}/bin:{P}/bin:/usr/bin',RUST_LIB_SRC=str(RUST/'lib/rustlib/src/rust/library'),RUSTFMT=str(RUST/'bin/rustfmt'),CARGO_NET_OFFLINE='true',KBUILD_BUILD_TIMESTAMP='Sun, 27 Dec 2026 00:00:00 +0000')
    need(sp.check_output(['rustc','--version'],env=e,text=True).startswith('rustc 1.101.0 (4fe83d837'),'rust')
    b=json.loads((TOOLS/'patched/result.json').read_bytes())
    need(b['binary_sha256']==sha(env.PRIVATE) and b['source_manifest_sha256']==sha(SRC/'tools/aurora-bindgen/sources.json') and b['status']=='BUILT_AND_COMPILE_TESTED','bindgen')
    return e
def lost():
    """How often the heat service missed its sensor. Fine only in the first 10 s after its own start (the sensor's driver comes a moment later)."""
    n=json.loads(limit.THERM.read_bytes())['events'].get('sensor-lost',0)
    if not n: return 0
    since=float(sp.check_output(['systemctl','show','ilinux-thermald','-p','ActiveEnterTimestampMonotonic','--value'],text=True))/1e6
    log=[json.loads(l) for l in sp.check_output(['journalctl','-b','-q','-u','ilinux-thermald','-o','json','--output-fields=MESSAGE'],text=True).splitlines()]
    when=[int(l['__MONOTONIC_TIMESTAMP'])/1e6-since for l in log if 'sensor-lost' in str(l.get('MESSAGE'))]
    need(when and all(-10<t<10 for t in when),f'the heat service lost its sensor while running: {when}'); return n
def sample(device=None):
    """In place of limit.sample, whose 75 C is older than our heat service. Heat is that service's job: fans from 86 C, lower clocks from 95 C, as in macOS.
    Stops only when that service is silent, loses its sensor or reports its hard limit, or when the chip is beyond what it should allow."""
    c,w=(device or limit.Controller()).read(); d=json.loads(limit.THERM.read_bytes()); t=max(c,d['die_c']); pack=int(limit.BAT.read_text())*.1
    free=shutil.disk_usage(HERE).free; mem=int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))
    bad=[k for k,ok in dict(charger=int(limit.AC.read_text())==1,service=-.5<time.time()-d['t']<3,heat=0<t<108,battery_heat=0<pack<41,power=0<w<200,memory=mem>14*1024*1024,space=free>64*2**30,
         events=not d['events'].get('hard'),sensor=d['events'].get('sensor-lost',0)==LOST).items() if not ok]
    need(not bad,f'guard: {bad} (chip {t:.1f} C, battery {pack:.1f} C, {w:.0f} W)'); return [round(time.monotonic(),3),round(t,3),round(pack,2),round(w,3),int(mem/1024)]
def args(jobs,*what): return ['/usr/bin/make','-C',str(SRC),'O='+str(OUT),'LLVM=1','ARCH=arm64','LOCALVERSION=','BINDGEN='+str(TOOLS/'pkg58/bindgen-kernel.py'),'-j'+str(jobs),*what]
def heavy(e,label,jobs,*what,deadline=3600): return limit.run('eye1-'+label,args(jobs,*what),HERE,e,deadline)
def settings():
    a,b=cfg(STOCK/'config'),cfg(OUT/'.config'); d={k:[a.get(k),b.get(k)] for k in sorted(set(a)|set(b)) if a.get(k)!=b.get(k)}
    need(set(d)<=SELF and b['LOCALVERSION']=='"-eye1-ARCH"','settings differ from kernel 100: '+json.dumps(d)[:1500]); return d
def config(e):
    text=(STOCK/'config').read_text(); need(text.count('CONFIG_LOCALVERSION="-ARCH"')==1,'base configuration')
    (OUT/'.config').write_text(text.replace('CONFIG_LOCALVERSION="-ARCH"','CONFIG_LOCALVERSION="-eye1-ARCH"'))
    for w in ('rustavailable','olddefconfig'):
        r=sp.run(['/usr/bin/nice','-n','17',*args(4,w)],env=e,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=240); print(w,'rc',r.returncode,*r.stdout.strip().splitlines()[-3:],sep='\n  '); need(r.returncode==0,w)
    print('settings that differ from kernel 100:',settings())
def ready():
    settings(); need((OUT/'include/config/kernel.release').read_text().strip()==REL,'release name')
def stage(e,fixes):
    ready(); need(not STAGE.exists(),'stage/ exists already'); image=OUT/'arch/arm64/boot/Image'; trees=OUT/'arch/arm64/boot/dts/apple'; board='t6050-j716c.dtb'
    with tempfile.TemporaryDirectory(dir=HERE,prefix='stage-') as t:
        usr=Path(t)/'usr'; usr.mkdir(); heavy(e,'modules',18,'INSTALL_MOD_PATH='+str(usr),'INSTALL_MOD_STRIP=1','DEPMOD=/usr/bin/true','modules_install'); m=usr/'lib/modules'/REL
        for x in ('build','source'):
            if (m/x).is_symlink(): (m/x).unlink()
        shutil.copy(image,m/'vmlinuz'); (m/'pkgbase').write_text('linux-aurora\n'); shutil.copy(OUT/'.config',m/'config'); shutil.copy(STOCK/'dtb-abi',m/'dtb-abi'); (m/'dtbs').mkdir()
        for x in trees.glob('*.dtb'): shutil.copy(x,m/'dtbs')
        sp.run(['/usr/bin/depmod','-b',usr,'-a',REL],check=True)
        need(not [p for p in m.rglob('*') if p.is_symlink()],'links in the module folder'); mods=list(m.rglob('*.ko'))
        for k in mods: need(k.read_bytes()[-28:]==b'~Module signature appended~\n','unsigned '+k.name)
        have={str(p.relative_to(m)) for p in mods}; want={str(p.relative_to(STOCK)) for p in (STOCK/'kernel').rglob('*.ko')}
        need(have==want,f'modules differ from kernel 100: missing {sorted(want-have)[:5]}, extra {sorted(have-want)[:5]}')
        same=sha(m/'dtbs'/board)==sha(STOCK/'dtbs'/board); print('modules',len(mods),'· board file identical to kernel 100:',same)
        whole=HERE/'patches/eye1-on-neo.patch'; neo=git('log','--format=%H','--grep=aurora release/7.3.0-neo','-1'); need(sp.check_output(['git','-C',SRC,'diff','--binary',neo,'HEAD'])==whole.read_bytes(),'patches/ is not the source'); patches=[dict(file=whole.name,sha256=sha(whole))]
        meta=dict(kind='local-build',variant='full',signed_by_upstream=False,base_release='7.3.0-1-100-ARCH',base_package_sha256=sha(PKG/'linux-aurora-7.3.0.aurora1-100-aarch64.pkg.tar.xz'),source='https://github.com/aurora-silicon/linux',source_commit=NEO,patches=patches,
                  builder='eyelinux J716c, native arm64, clang 23.1.7, rustc 1.101.0, bindgen 0.73.2 with Aurora fixes',config_sha256=sha(OUT/'.config'),image_sha256=sha(image),modules=len(mods),dtb_sha256=sha(trees/board),dtb_as_kernel_100=same)
        (Path(t)/'local.json').write_text(json.dumps(meta,indent=2)+'\n'); shutil.copy(OUT/'certs/signing_key.x509',Path(t)/'public.x509'); os.chmod(t,0o755); os.rename(t,STAGE); os.mkdir(t)
    print(STAGE/'usr/lib/modules'/REL)
CHANGED=['drivers/soc/apple/','drivers/pci/controller/pcie-apple.o','drivers/media/platform/apple/isp/','drivers/gpu/drm/aurora/','drivers/bluetooth/','drivers/pinctrl/pinctrl-apple-gpio.o']
def main():
    global LOST
    LOST=lost(); limit.sample=sample; w=sys.argv[1] if len(sys.argv)==2 else ''; fixes=source(); e=tools()
    if w=='config': print(*fixes,sep='\n'); config(e)
    elif w=='objects': heavy(e,'prepare',18,'prepare'); ready(); heavy(e,'changed',18,*CHANGED)
    elif w=='all': ready(); heavy(e,'full',18,'Image','modules','dtbs',deadline=5400); ready(); print('built',sha(OUT/'arch/arm64/boot/Image'))
    elif w=='stage': stage(e,fixes)
    else: print(__doc__); sys.exit(2)
main()
