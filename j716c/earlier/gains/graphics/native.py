"""Isolated, native ARM64 development build of the verified VKD3D-Proton tree."""
from pathlib import Path
import os,sys,subprocess as sp,tempfile,json,re,hashlib,shutil
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import benchkit as b
from benchkit import need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import obtain as g
from gains.build import cache
ROOT=g.BASE
SRC=g.SOURCE
T=g.TOOLS
TOOLS=T/'usr/bin'
LIB=ROOT/'local'
DLL=('d3d12','d3d12core')
def proof():
    return {str(k):b.sha(k)for k in (ROOT/'source.json',ROOT/'packages.json',cache.LOCAL/'manifest.json',
                '/usr/bin/gcc','/usr/bin/g++','/usr/bin/python3','/usr/bin/glslang','/usr/bin/bwrap')}
def verify():
    need(b.read(ROOT/'source.json')['chosen']['commit']==g.COMMIT and
         b.read(ROOT/'source.json')['files']==g.files(SRC),'source')
    need(b.read(ROOT/'packages.json')['files']==g.files(T),'tools')
    cache.verify()
    return proof()
def command(out,stage):
    args=['/usr/bin/bwrap','--new-session','--unshare-all','--die-with-parent','--clearenv',
          '--ro-bind','/usr','/usr','--symlink','usr/lib','/lib','--symlink','usr/bin','/bin',
          '--proc','/proc','--dev','/dev','--tmpfs','/tmp']
    for p in (SRC,T,cache.LOCAL):args+=['--ro-bind',p,p]
    for p in (out,ROOT/'cache'):args+=['--bind',p,p]
    env=dict(PATH=str(TOOLS)+':'+str(cache.LOCAL)+':/usr/bin',LANG='C.UTF-8',HOME='/tmp',TMPDIR='/tmp',
             PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=T/'usr/lib/python3/dist-packages',
             GIT_CONFIG_NOSYSTEM='1',GIT_OPTIONAL_LOCKS='0',GIT_TERMINAL_PROMPT='0',
             CCACHE_DIR=ROOT/'cache',CCACHE_CONFIGPATH='/dev/null',CCACHE_COMPILERCHECK='content',
             CCACHE_NODIRECT='1',CCACHE_MAXSIZE='1G')
    for key,val in env.items():args+=['--setenv',key,val]
    if stage=='configure':
        argv=[TOOLS/'meson','setup','--buildtype=release','--prefix=/test','--wrap-mode=nodownload',
              '--native-file',SRC/'build-widl.txt','-Denable_tests=false','-Denable_extras=false',out,SRC]
    elif stage=='compile':argv=[TOOLS/'ninja','-j','9','-C',out]
    else:raise ValueError('phase')
    return list(map(str,[*args,'--chdir',out,*argv]))
def worker(folder,stage):
    out=Path(folder)
    need(out.parent==ROOT and out.name.startswith('native-')and out.resolve()==out,'work folder')
    cmd=command(out,stage)
    log=out/(stage+'.log')
    with log.open('xb')as f:
        r=sp.run(cmd,stdout=f,stderr=sp.STDOUT,stdin=sp.DEVNULL,timeout=400)
    if r.returncode:
        lines=log.read_text(errors='replace').splitlines()
        err=[s for s in lines if 'error'in s.lower() or 'FAILED'in s]
        raise SystemExit((' '.join([s[:154]for s in err[:3]])if err else '\n'.join(lines[-4:]))[:316])
    print(b.compact(dict(phase=stage,sha=b.sha(log))))
def library(name):return 'libvkd3d-proton-'+name+'.so'
def validate():
    manifest=b.read(LIB/'manifest.json')
    need(manifest['inputs']==proof()and all(b.sha(LIB/n)==v for n,v in manifest['files'].items())and
         {library(k)for k in DLL}.issubset(manifest['files']),'native library changed')
    return manifest
def make():
    g.setup()
    meta=verify()
    need(not LIB.exists(),'private library exists')
    (ROOT/'cache').mkdir(exist_ok=True)
    out=Path(tempfile.mkdtemp(prefix='native-',dir=ROOT))
    print(out,flush=True)
    terms=('configure','compile')
    task=dict(inputs=meta,commit=g.COMMIT,commands=[command(out,x)for x in terms])
    with b.session('compile-vkd',task)as r:
        for name in terms:
            b.mode_ready(r,'H',4,53)
            job=b.run_job(r,['/usr/bin/python3','-I','-B',__file__,'--child',out,name],timeout=412)
            need(json.loads(job['value'])==dict(phase=name,sha=b.sha(out/(name+'.log'))),'log')
            print(name,round(job['end']-job['begin'],3),flush=True)
            b.line(r.log,event='stage',name=name,job=job)
            b.finish(r,job)
        log=r.folder.name
    need(verify()==meta,'drift')
    with tempfile.TemporaryDirectory(dir=ROOT)as tmp:
        stage=Path(tmp)/'local'
        stage.mkdir()
        for name in DLL:
            src=out/'libs'/name/library(name)
            need(src.resolve().is_relative_to(out)and src.is_file()and src.stat().st_size>10000,'binary '+str(src))
            header=sp.check_output(['/usr/bin/readelf','-h',src],text=True)
            need('AArch64'in header and 'DYN'in header,'target architecture')
            shutil.copy2(src,stage/src.name)
        for src in (out/'include').glob('vkd3d_*.h'):shutil.copy2(src,stage/src.name)
        need((stage/'vkd3d_d3d12.h').is_file(),'generated headers')
        b.write(stage/'manifest.json',dict(inputs=meta,files=g.files(stage),commit=g.COMMIT,
                    build=out.name,events=log))
        stage.rename(LIB)
    print('Native ARM64',validate()['commit'],len(validate()['files']),'artifacts')
if __name__=='__main__':
    if sys.argv[1:]==['--build']:make()
    elif sys.argv[1:2]==['--child']and len(sys.argv)==4:worker(*sys.argv[2:])
    else:raise SystemExit('Use --build')

