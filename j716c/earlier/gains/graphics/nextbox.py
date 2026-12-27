"""Build and check a second Box64 revision in isolation. Never install a translator."""
import os,sys,json,subprocess as sp,hashlib,tarfile,tempfile,shutil
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import obtain as source, ports, validate_x86 as validation
from gains.graphics.ports import b,need
PIN='b1a16674c2717e300e09dc3f96ae12d2f954ea54'
CMAKE_BLOB='ddcfebba6503f3120580a9d8378d0fe9c6930097'
URL='https://github.com/ptitSeb/box64.git'
BASE=ports.BIN/'translator'
SRC=BASE/'sources'
VCS=BASE/'upstream'
TOOL=Path.home()/'.local/share/eyelinux/cmake-4.5.1+ninja-1.13.2'
BIN=BASE/'box64'
MANIFEST=BASE/'manifest.json'
STAGES=('configure','compile')
def prepare():
    need(os.getuid()==os.geteuid()==1000,'desktop user')
    os.umask(0o077)
    BASE.mkdir(exist_ok=True)
    need(BASE.resolve()==BASE and not BASE.stat().st_mode&0o077,'private build')
def acquire():
    prepare()
    git=source.git
    if not VCS.exists():
        with tempfile.TemporaryDirectory(dir=BASE)as t:
            root=Path(t)/'bare'
            root.mkdir()
            git(root,['init','--quiet','--bare','--template='])
            git(root,['fetch','--no-recurse-submodules','--no-tags','--depth=1','--quiet',URL,PIN])
            git(root,['update-ref','refs/heads/pin',PIN])
            root.rename(VCS)
    need(VCS.resolve()==VCS and git(VCS,['rev-parse','refs/heads/pin^{commit}']).decode().strip()==PIN,'identity')
    git(VCS,['fsck','--strict','--no-reflogs','--no-progress',PIN])
    need(git(VCS,['rev-parse',PIN+':CMakeLists.txt']).decode().strip()==CMAKE_BLOB,'CMake file')
    if not SRC.exists():
        with tempfile.TemporaryDirectory(dir=BASE)as t, tempfile.TemporaryFile()as data:
            dest=Path(t)/'sources'
            dest.mkdir()
            git(VCS,['archive','--format=tar',PIN],out=data)
            need(data.tell()<200*1024**2,'tree size')
            data.seek(0)
            with tarfile.open(fileobj=data)as archive:archive.extractall(dest,filter='data')
            need(all(p.resolve().is_relative_to(dest)for p in dest.rglob('*')),'link')
            need(git(VCS,['show',PIN+':CMakeLists.txt'])==(dest/'CMakeLists.txt').read_bytes(),'tree')
            b.write(BASE/'source.json',dict(commit=PIN,files=source.files(dest)))
            dest.rename(SRC)
    print('Source',PIN,flush=True)
def inputs():
    index=b.read(BASE/'source.json')
    need(index==dict(commit=PIN,files=source.files(SRC)),'source changed')
    rc=b.read(ports.BIN/'receipt-development.json')['manifest']
    need(rc['version']==TOOL.name and all(b.sha(TOOL/k)==rc['files'][k]for k in ('bin/cmake','bin/ninja')),
         'CMake or Ninja changed')
    return dict(commit=PIN,source=b.sha(BASE/'source.json'),tools={str(p):b.sha(p) for p in
        (TOOL/'bin/cmake',TOOL/'bin/ninja','/usr/bin/cc','/usr/bin/c++','/usr/bin/python3','/usr/bin/bwrap')})
def command(folder,stage):
    need(stage in STAGES,'build step')
    argv=['/usr/bin/bwrap','--new-session','--unshare-all','--die-with-parent','--clearenv',
          '--ro-bind','/usr','/usr','--symlink','usr/lib','/lib','--symlink','usr/bin','/bin',
          '--proc','/proc','--dev','/dev','--tmpfs','/tmp','--ro-bind',TOOL,'/kit',
          '--bind',folder/'src','/src','--bind',folder/'out','/out','--chdir','/out']
    env=dict(PATH='/kit/bin:/usr/bin',LANG='C.UTF-8',HOME='/tmp',TMPDIR='/tmp',
             PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',GIT_CONFIG_NOSYSTEM='1',
             GIT_OPTIONAL_LOCKS='0',GIT_TERMINAL_PROMPT='0')
    for k,v in env.items():argv+=['--setenv',k,v]
    if stage=='configure':
        argv+=['/kit/bin/cmake','-G','Ninja','-S','/src','-B','/out',
               '-DCMAKE_BUILD_TYPE=Release','-DCMAKE_INSTALL_PREFIX=/out/unused',
               '-DARM64=ON','-DARM_DYNAREC=ON','-DNOGIT=ON','-DBOX32=OFF','-DBOX32_BINFMT=OFF',
               '-DUSE_CCACHE=OFF','-DHAVE_TRACE=OFF','-DNO_LIB_INSTALL=ON','-DNO_CONF_INSTALL=ON',
               '-DBUNDLE_X86_LIBS=OFF','-DFETCHCONTENT_FULLY_DISCONNECTED=ON']
    else:argv+=['/kit/bin/ninja','-C','/out','-j','8','box64']
    return list(map(str,argv))
def worker(folder,stage):
    folder=Path(folder)
    need(folder.parent==BASE and folder.resolve()==folder and folder.name.startswith('build-'),'folder')
    log=folder/(stage+'.log')
    with log.open('xb')as f:r=sp.run(command(folder,stage),stdin=sp.DEVNULL,stdout=f,stderr=sp.STDOUT,timeout=360)
    if r.returncode:
        lines=log.read_text(errors='replace').splitlines()
        details=[l[:170]for l in lines if 'error'in l.lower()]
        raise ValueError(str((details or lines[-4:])[:4])[:451])
    print(b.compact(dict(phase=stage,sha=b.sha(log))))
def check_build():
    manifest=b.read(MANIFEST)
    need(manifest['inputs']==inputs() and b.sha(BIN)==manifest['executable'],'build')
    return manifest
def make():
    acquire()
    if MANIFEST.exists():
        print(check_build()['executable'])
        return
    need(not BIN.exists(),'unrecorded binary')
    folder=Path(tempfile.mkdtemp(dir=BASE,prefix='build-'))
    print(folder,flush=True)
    shutil.copytree(SRC,folder/'src',symlinks=True)
    (folder/'out').mkdir()
    snapshot=inputs()
    plan=dict(inputs=snapshot,commands=[command(folder,x)for x in STAGES])
    with b.session('translator-box',plan)as r:
        for stage in STAGES:
            b.mode_ready(r,'H',4,53)
            job=b.run_job(r,['/usr/bin/python3','-I','-B',__file__,'--worker',folder,stage],timeout=370)
            facts=json.loads(job['value'])
            need(facts==dict(phase=stage,sha=b.sha(folder/(stage+'.log'))),'stage')
            b.line(r.log,event='stage',stage=stage,job=job)
            b.finish(r,job)
        exe=folder/'out/box64'
        need(exe.is_file() and exe.resolve()==exe and exe.stat().st_size>100000,'output')
        header=sp.check_output(['/usr/bin/readelf','-h',exe],text=True)
        need('AArch64'in header and (folder/'out/CMakeCache.txt').read_text().count('ARM_DYNAREC:BOOL=ON')==1,
             'wrong executable')
        need(snapshot==inputs(),'source drift')
    with BIN.open('xb')as f,exe.open('rb')as src:shutil.copyfileobj(src,f)
    BIN.chmod(0o700)
    b.write(MANIFEST,dict(inputs=snapshot,build=folder.name,events=r.folder.name,executable=b.sha(BIN)))
    print(check_build()['executable'],flush=True)
def candidate(argv):
    cmd=list(argv)
    need(cmd.count(str(ports.BOX))==1,'translation command')
    cmd[cmd.index(str(ports.BOX))]=str(BIN)
    return cmd
def verify():
    manifest=check_build()
    d=b.read(b.RUNS/'x86-correctness.json')
    expected=[validation.word(k)for k in range(8)]
    need(d['inputs']==ports.identity()and d['python_checks']==expected,'fixture')
    rows=[]
    for label in ('box','box-sse','box-avx','box-avx','box','box-sse'):
        cmd=candidate(validation.command(label,{}))
        r=sp.run(cmd,stdin=sp.DEVNULL,capture_output=True,timeout=20,text=True)
        data=[json.loads(s)for s in r.stdout.splitlines()if s.startswith('{')]
        got=data[0].get('cpu_checks',[])if data else []
        ok=bool(r.returncode==0 and not r.stderr and len(data)==3 and got==expected)
        if ok:ports.mixed.pace_report.validate(data)
        print(label,r.returncode,'correct',ok,got[:1],r.stderr[:114],flush=True)
        rows.append(dict(label=label,result=r.returncode,checks=got,correct=ok,diagnostic=r.stderr[:240]))
    result=dict(build=manifest,inputs=d['inputs'],expected=expected,cases=rows)
    out=b.RUNS/'upstream-check.json'
    if out.exists():need(result==b.read(out),'verification changed')
    else:b.write(out,result)
    if not all(q['correct'] for q in rows):raise SystemExit(2)
if __name__=='__main__':
    if sys.argv[1:]==['--fetch']:acquire()
    elif sys.argv[1:]==['--build']:make()
    elif sys.argv[1:]==['--verify']:verify()
    elif len(sys.argv)==4 and sys.argv[1]=='--worker':worker(*sys.argv[2:])
    else:raise SystemExit('Use --build for a private build then --verify to compare.')

