"""Local, unprivileged J716c rehearsal on the Linux SSD. Never writes boot files."""
from pathlib import Path
import gzip, hashlib, json, os, re, shutil, stat, subprocess as sp, sys, tarfile, tempfile, types

HERE = Path(__file__).resolve().parent
OLD = '7.3.0-1-58-ARCH'
NEW = '7.3.0-1-71-ARCH'
MODULES = Path('usr/lib/modules')
ACTIVE = Path('/') / MODULES / OLD
KT = Path.home() / 'ilinux'
DIST = HERE / 'downloads'
NAME = 'linux-aurora-7.3.0.aurora1-71-aarch64.pkg.tar.xz'
PKG = DIST / NAME
SIG = DIST / (NAME+'.sig')
KEY = HERE.parent / 'parity/dist/aurora/aurora.key'
PUBLISHER = 'A33623FB30665BEFAA0FFB6DE35EC749219B20F7'
DTB = 'dtbs/t6050-j716c.dtb'
TREE = 't6050-j716c-j716s.dtb'
RECEIPT = Path('/etc/ilinux/update-v10.json')
UPDATER = Path('/usr/local/lib/ilinux/apply-v10')
SLOT = 'aurora/eye71'
OUT = HERE / 'trial-71'
PINS = {
    PKG:'ce23e7f2acf22330a03954ee65a595a7e5cf1fa4800fead7d2303ae496db5d40',
    SIG:'f24174d46056ec14f072a7bc4e0f77d4217432ea493bad2af01115ff73b710e9',
    KEY:'61958de67d68a099bb73075da94b244223d811a80e65edd512403a147734236d',
    RECEIPT:'6aaeb500b6b214c86dfce4b83f3970d2c445976bff5bf4654e3348202b977347',
    UPDATER:'94776c94e6fedf53b226ad6d4c92aab0c7a170e4ef2a5f80cfa2e2161b857616',
    ACTIVE/'vmlinuz':'ef12d993962674faeb48e5d95bd83b84910f728de4b410734450e665d169a11b',
}
def need(test, message):
    if not test:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def read(path, expected):
    need(path.resolve()==path and path.is_file(), f'Expected regular file {path}')
    data = path.read_bytes()
    need(digest(data)==expected, f'Unexpected content in {path}')
    return data

def load(path, pin):
    mod = types.ModuleType(path.stem)
    mod.__file__ = str(path)
    exec(compile(read(path,pin), str(path),'exec'), mod.__dict__)
    return mod

def run(*args, **kw):
    return sp.check_output([str(a) for a in args], env={'PATH':'/usr/bin','LC_ALL':'C'},
                           timeout=90, **kw).decode()

def authenticate():
    for path,pin in PINS.items():
        read(path,pin)
    with tempfile.TemporaryDirectory(dir=HERE) as td:
        ring = Path(td)/'public.gpg'
        run('/usr/bin/gpg','--batch','--no-options','--no-autostart','--homedir',td,
            '--dearmor','--output',ring,KEY)
        result = run('/usr/bin/gpgv','--homedir',td,'--keyring',ring,'--status-fd','1',
                     SIG,PKG,stderr=sp.PIPE)
        valid, = [line.split() for line in result.splitlines() if line.startswith('[GNUPG:] VALIDSIG ')]
        need(PUBLISHER in (valid[2],valid[-1]),'Unexpected signing key')
    print('Verified Aurora package signature and local v10 inputs',flush=True)

def tools():
    updater = load(UPDATER,PINS[UPDATER])
    def tool(name):
        path,pin=updater.TOOLS[name]
        return load(KT/path,pin)
    return tool('make_tree.py'), tool('fdt_read.py'), tool('ilinux-ssd-install')

def unpack(root):
    dest = root/MODULES/NEW
    prefix = str(MODULES/NEW)+'/'
    total = 0
    with tarfile.open(PKG, 'r|xz') as archive:
        for m in archive:
            if not m.name.startswith(prefix): continue
            p = root/m.name
            total += m.size
            need('..' not in p.parts and p.is_relative_to(dest) and total < 800*2**20,
                 'Unexpected package path or size')
            if m.isdir(): continue
            need(m.isfile() and m.size < 96*2**20,'Unexpected member type or size')
            p.parent.mkdir(parents=True,exist_ok=True)
            with p.open('xb') as f:
                shutil.copyfileobj(archive.extractfile(m),f)
    need((dest/DTB).is_file() and (dest/'vmlinuz').is_file(), 'Missing kernel or board')
    return dest

SOURCE = 'd76dbb7f5668b32c0a539e3fc82fa39d1fcdb628d8fc43acae04651db5359dfb'
def handles(tree):
    return {int.from_bytes(n.props['phandle'],'big'):k for k,n in tree.nodes.items() if 'phandle' in n.props}

def sd_equivalent(m,reference,tree):
    """Build 71 ships the SD port. Check the same wiring after resolving DT references."""
    port = m.PCIE0+'/pci@1,0'
    nodes = [m.PCIE0,port,port+'/mmc@0,0',m.DART_APCIE1,m.SMC_PCIO,*m.POWER_STATES.values()]
    def normalized(t):
        by_id = handles(t)
        props = {}
        for path in nodes:
            need(t.enabled(path), 'Disabled SD component '+path)
            for key,data in t.nodes[path].props.items():
                refs = {'phandle':[0],'msi-parent':[0],'iommu-map':[1,5],
                        'post-init-providers':[0],'pwren-gpios':[0],'reset-gpios':[0],
                        'interrupt-map':[4,13,22,31]}
                if key=='power-domains' and path!=m.PCIE0:
                    refs[key]=range(len(data)//4)
                if key in refs:
                    data=m.cells(data)
                    for i in refs[key]:
                        data[i]=by_id[data[i]]
                props[path,key]=data
        return props
    need(normalized(tree)==normalized(reference),'SD controller, power, reset or interrupt wiring changed')
    need(m.cells(tree.nodes[m.PINCTRL_AP].props['gpio-reserved-ranges'])==m.AP_RESERVED[1],
         'SD reset pin reserved')
    need([v.name for v in tree.nodes[m.PCIE0].children]==['pci@0,0','pci@1,0'],'Unexpected port count')

def gpu_shape(m,tree):
    # b20 finds the auxiliary tables by reference, independent of the node names.
    by_id=handles(tree)
    gpu,=[k for k in m.LOADER_ENABLED if '/gpu@' in k]
    refs=['operating-points-v2','apple,afr-opp','apple,cs-opp']
    paths=[by_id[int.from_bytes(tree.nodes[gpu].props[prop],'big')] for prop in refs]
    need(len(set(paths))==3,'Overlapping GPU tables')
    for j,path in enumerate(paths):
        table=tree.nodes[path]
        need(len(table.children)==14,'GPU operating point count')
        for opp in table.children:
            need(len(opp.props['opp-hz'])==8 and len(opp.props['opp-microvolt'])==(4 if j else 16)
                 and (j or len(opp.props['opp-microvolt-sram'])==16),'GPU handoff voltage shape')

def cpu_shape(m,t):
    groups={}
    for name in ('mcluster','pcluster'):
        path='/opp-table-'+name
        table=t.nodes[path]
        cpus=sum(1 for k,v in t.nodes.items() if k.startswith('/cpus/cpu@') and
                 v.props.get('operating-points-v2')==table.props['phandle'])
        points=sorted((int.from_bytes(ch.props['opp-hz'],'big'),int.from_bytes(ch.props['opp-level'],'big'))
                      for ch in table.children)
        estimates=sum(int.from_bytes(ch.props.get('opp-microwatt',b''),'big')>0 for ch in table.children)
        groups[name]=(cpus,points,estimates)
    return groups

def board(m,f,source,previous):
    need(digest(source)==SOURCE,'Unknown build 71 board')
    ref=m.Tree(f,previous)
    t=m.Tree(f,source)
    need(t.compatible('/')[:2]==['apple,j716c','apple,t6050'],'Wrong board')
    sd_equivalent(m,ref,t)
    info=m.v8_and_power(t)
    engine,state=m.VARIANTS['j716s']
    m.hdmi(t,engine,state)
    m.usb_c(t,engine)
    m.engines_for_aura(t)
    out=t.encode()
    again=m.Tree(f,out)
    need({k:n.props for k,n in again.nodes.items()}=={k:n.props for k,n in t.nodes.items()},
         'DT round trip failed')
    sd_equivalent(m,ref,again)
    gpu_shape(m,again)
    gpu_shape(m,ref)
    for path in [*m.LOADER_ENABLED,*m.ENGINES.values(),m.ATC3_PHY,m.ATC3_XBAR]:
        need(again.nodes[path].props.get('status')==m.DISABLED,'Unexpected handoff '+path)
    need(again.enabled(m.SSD) and not any('apple,thunderbolt-drom' in n.props for n in again.nodes.values()),
         'SSD or DROM check failed')
    old,new=cpu_shape(m,ref),cpu_shape(m,again)
    summary={}
    for group,(cpus,points,count) in new.items():
        need((cpus,points)==old[group][:2] and count==len(points),'CPU operating points changed')
        summary[group]={'cpus':cpus,'states':len(points),'power_estimates':count}
    need(sum(g['cpus'] for g in summary.values())==18,'CPU count')
    info.update(source_sha256=SOURCE,output_sha256=digest(out),cpu=summary,
                sd='upstream, matched v10',gpu_table_entries=[14,14,14],aura_external_displays=len(m.ENGINES))
    return out,info

def system_checks():
    record=json.loads(read(RECEIPT,PINS[RECEIPT]))
    chosen=Path('/proc/device-tree/chosen')
    need(os.uname().release==OLD and record['kernel']==OLD and record['state']=='committed' and
         not (chosen/'aurora,trial').exists(),'Need the default build 58')
    need(Path('/proc/device-tree/compatible').read_bytes().startswith(b'apple,j716c\0apple,t6050\0'),
         'Wrong machine')
    for j,ver in [(1,b'1.0.0b19'),(2,b'1.0.0b20')]:
        need((chosen/f'asahi,m1n1-stage{j}-version').read_bytes().rstrip(b'\0')==ver,'Unexpected Aura version')
    actual={}
    for row in Path('/sys/firmware/aurora/boot_security/measurements').read_text().splitlines():
        phase,policy,label,signature,value=row.split()
        need(label not in actual,'Duplicate measurement')
        actual[label]=value
    need(actual=={'esp-initramfs':record['files']['initramfs.cpio.gz'],'esp-dtb':record['files'][TREE],
                  'esp-kernel':record['files']['Image.gz'],'next-stage':record['stage2_files'][record['committed']]},
         'Boot measurements differ from the committed v10 record')
    unit=Path('/etc/systemd/system/linux-modules-cleanup.service')
    need(unit.is_symlink() and os.readlink(unit)=='/dev/null' and
         not os.path.lexists(unit.parent/'multi-user.target.wants'/unit.name),'Kernel module cleanup is active')
    guard=load(UPDATER,PINS[UPDATER])
    for path,content in [(guard.GUARD,guard.GUARD_SCRIPT),(guard.GUARD_DROPIN,guard.GUARD_CONF)]:
        need(Path(path).read_text()==content,'Display startup guard changed')
    need(Path(guard.V9_MODULES,'modules.dep').is_file(),'v9 modules missing')
    need(not os.path.lexists(ACTIVE.parent/NEW),'Candidate modules already on host')
    return record

def image(path):
    v=(path/'vmlinuz').read_bytes()
    need(v[56:60]==b'ARMd' and b'Linux version '+path.name.encode()+b' ' in v,'Unexpected ARM64 image')
    raw=gzip.decompress(v.split(b'IKCFG_ST',1)[1].split(b'IKCFG_ED',1)[0])
    need(raw==(path/'config').read_bytes() and (path/'dtb-abi').read_text().strip()=='1','Config or DT ABI')
    cfg=dict(line.split('=',1) for line in raw.decode().splitlines() if line.startswith('CONFIG_'))
    for key in ('ARM64_16K_PAGES','ARM64_CTXR_EXECMEM','BLK_DEV_INITRD','RD_GZIP','DEVTMPFS',
                'ARM_APPLE_CPUIDLE','DRM_ASAHI_M5','PM_SLEEP_DEBUG'):
        need(cfg.get('CONFIG_'+key)=='y','Missing '+key)
    keys='DRM_ASAHI DRM_AURORA DPM_WATCHDOG PSTORE_CONSOLE PSTORE_RAM PM_SLEEP_DEBUG TRANSPARENT_HUGEPAGE_MADVISE'.split()
    return gzip.compress(v,compresslevel=9,mtime=0),{k:cfg.get('CONFIG_'+k,'n') for k in keys}

def build_ramdisk(builder,root,release,record):
    # Use installed host binaries and their libraries. Resolve module dependencies
    # against the private copy only. Never execute a program from the archive.
    with tempfile.TemporaryDirectory(dir=HERE) as td:
        work=Path(td)
        for link,target in builder.TOP_LINKS:
            (work/link).symlink_to(target)
        cache={}
        for prog in builder.INITRAMFS_PROGRAMS:
            ldd=run('/usr/bin/ldd',prog)
            cache[str(work/prog[1:])]=ldd
            for path in [prog,*builder.libraries(prog,lambda _:ldd)]:
                real=builder.real_path('/',path)
                need(real.startswith(('usr/bin/','usr/lib/')),'Unexpected boot program')
                target=work/real
                target.parent.mkdir(parents=True,exist_ok=True)
                if not target.exists():
                    shutil.copyfile('/'+real,target)
                    shutil.copymode('/'+real,target)
                name=work/builder.normal(path)
                if name!=target and not name.is_symlink():
                    name.symlink_to(os.path.relpath(target,name.parent))
        def show(name):
            return run('/usr/bin/modprobe','-C','/dev/null','-d',root,'-S',release,'--show-depends',name)
        order=builder.module_order(root,release,show)
        need([Path(p).name for p,_ in order]==record['initramfs_modules'],'Root module dependencies changed')
        for path,opts in order:
            need(not opts and '..' not in Path(path).parts and path.startswith('/lib/modules/'+release+'/'),
                 'Unexpected initramfs module')
            source=root/path.lstrip('/')
            need(source.resolve().is_relative_to(root/MODULES/release),'Module path escaped')
            target=work/path.lstrip('/')
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source,target)
        def resolve(name):
            return show(name).replace(str(root)+'/',str(work)+'/')
        data,mods=builder.build_initramfs(work,release,ldd=cache.__getitem__,show=resolve)
        need([Path(p).name for p in mods]==record['initramfs_modules'],'Wrong ramdisk modules')
        contents=run('/usr/bin/bsdtar','-tf','-',input=data).splitlines()
        init=run('/usr/bin/bsdtar','-xOf','-','init',input=data)
        need(all(p.lstrip('/') in contents and 'insmod '+p in init for p in mods) and
             'root=PARTUUID=' in init and 'switch_root' in init and 'dev/console' in contents,
             'Incomplete ramdisk')
        return data

def module_check(root):
    dest=root/MODULES/NEW
    loaded=sorted({l.split()[0] for l in Path('/proc/modules').read_text().splitlines()})
    need(set('appledrm aurora apple_ave apple_prores nvme_apple btrfs'.split())<=set(loaded),
         'Expected active hardware modules missing')
    builtin={Path(l).stem.replace('-','_') for l in (dest/'modules.builtin').read_text().splitlines()}
    covered=[]
    files=list(dest.rglob('*.ko'))
    for f in files:
        need(b'\x00vermagic='+NEW.encode()+b' ' in f.read_bytes(), 'Wrong vermagic '+f.name)
    for name in loaded:
        if name in builtin:
            covered.append(name)
            continue
        out=run('/usr/bin/modprobe','-C','/dev/null','-d',root,'-S',NEW,'--show-depends',name)
        need('insmod ' in out,'No module '+name)
        for line in out.splitlines():
            if line.startswith('builtin '): continue
            op,path,*params=line.split()
            f=Path(path)
            need(op=='insmod' and f.is_file() and f.resolve().is_relative_to(dest),'Unresolved '+name)
    return dict(driver_files=len(files),loaded_on_58=loaded,built_in_on_71=covered)

def inventory(path):
    hashes={}
    for f in sorted(path.rglob('*')):
        need(not f.is_symlink() and (f.is_dir() or f.is_file()),'Unexpected link or special file')
        if f.is_file(): hashes[str(f.relative_to(path))]=digest(f.read_bytes())
    return hashes

def save(folder,data):
    folder.mkdir(parents=True)
    for name,blob in data.items():
        (folder/name).write_bytes(blob)
    return inventory(folder)

def assemble(dest):
    record=system_checks()
    authenticate()
    m,f,builder=tools()
    root=dest/'root'
    n=unpack(root)
    (root/'lib').symlink_to('usr/lib')
    oldroot=dest/'fallback/root'
    old=oldroot/MODULES/OLD
    shutil.copytree(ACTIVE,old,symlinks=True)
    (oldroot/'lib').symlink_to('usr/lib')
    need(inventory(old)==inventory(ACTIVE),'Fallback module copy')
    oldtree=m.made(f,(old/DTB).read_bytes(),'j716s')[0]
    dt,dt_report=board(m,f,(n/DTB).read_bytes(),oldtree)
    need(dt_report['output_sha256']=='632d6cdd20d38a027c0b69a3de68bdedcae1d03dc9917f32a23b9b3df9aa8084',
         'Unexpected generated board file')
    drivers=module_check(root)
    print('Checked board wiring and',len(drivers['loaded_on_58']),'active drivers',flush=True)
    report=dict(old=OLD,new=NEW,publisher=PUBLISHER,package=PINS[PKG],board=dt_report,modules=drivers,
                observed_stage2=record['stage2_files'][record['committed']],payload={},config={})
    for fs,version,where,tree in [(oldroot,OLD,'fallback/aurora/v10',oldtree),(root,NEW,SLOT,dt)]:
        compressed,config=image(fs/MODULES/version)
        disk=build_ramdisk(builder,fs,version,record)
        files=save(dest/where,{'Image.gz':compressed,TREE:tree,'initramfs.cpio.gz':disk})
        if version==OLD: need(files==record['files'],'Fallback differs from the measured boot')
        report['payload'][version]=files
        report['config'][version]=config
        print(version,'image, device tree and initramfs verified',flush=True)
    for fs in (root,oldroot):
        (fs/'lib').unlink() # Temporary merged-usr link in the new private build directory only.
    (dest/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    (dest/'manifest.json').write_text(json.dumps(inventory(dest),indent=2)+'\n')
    return report

def verify(dest):
    record=system_checks()
    need(dest.resolve()==dest and (dest/'manifest.json').is_file(),'Expected private build')
    files=inventory(dest)
    files.pop('manifest.json')
    need(files==json.loads((dest/'manifest.json').read_bytes()),'Staged files changed')
    data=json.loads((dest/'report.json').read_bytes())
    need(data['new']==NEW and data['old']==OLD and data['package']==PINS[PKG] and
         data['observed_stage2']==record['stage2_files'][record['committed']] and
         inventory(dest/'fallback/aurora/v10')==record['files'] and
         inventory(dest/'fallback/root'/MODULES/OLD)==inventory(ACTIVE) and
         inventory(dest/SLOT)==data['payload'][NEW],'Fallback or candidate readback')
    print(f'Checked {len(files)} private files and the running build 58. EFI was not accessed.')
    return data

def main():
    os.umask(0o077)
    need(os.getuid()==os.geteuid()!=0,'Run as the normal desktop user')
    if sys.argv[1:]==['build']:
        need(not os.path.lexists(OUT),'Build exists. Use verify.')
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            stage=Path(tmp)/'payload'
            assemble(stage)
            verify(stage)
            need(not os.path.lexists(OUT),'Build already exists')
            stage.rename(OUT)
    elif sys.argv[1:]==['verify']:
        authenticate()
        verify(OUT)
    else:
        raise SystemExit('Usage: python3 -IB kernel/prepare.py build|verify')

if __name__=='__main__':
    main()
