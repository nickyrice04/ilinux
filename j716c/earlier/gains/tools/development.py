"""Unmodified native CMake suite and Ninja. Use only if neither is already on PATH.
Keep the user's compiler and generator choices intact. No hooks, network, service or shell settings.
"""
from pathlib import Path, PurePosixPath
import os,sys,shutil,stat,json,hashlib,tempfile,zipfile,subprocess as sp
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import deliver
from deliver import need,safe,ensure,checked
b=deliver.b
B=b.D/'bin'
H=Path.home()
RECEIPT=B/'receipt-development.json'
VERSION='cmake-4.5.1+ninja-1.13.2'
WHEEL=H/'eyelinux/build/local-llama-v10/cmake-4.5.1-py3-none-manylinux2014_aarch64.manylinux_2_17_aarch64.whl'
DIGEST='6254189b778313382cc47450733602c4d9865e618a643a675277ac94f62fc300'
NINJA='4455a6c92fb38e8d5d0172176bb19d9ee6e9f2c6acae9aced5d65752fdd47290'
TOOLS=('cmake','ctest','cpack','ninja')
def layout(home):
    return home/'.local/bin',home/'.local/share/eyelinux'/VERSION
def sources(out):
    need(WHEEL.is_file()and b.sha(WHEEL)==DIGEST,'CMake wheel identity')
    with zipfile.ZipFile(WHEEL)as archive:
        size=0
        for item in archive.infolist():
            if item.is_dir():continue
            prefix='cmake/data/'
            path=item.filename
            if path.startswith(prefix):path=path[len(prefix):]
            elif path.startswith('cmake-4.5.1.dist-info/licenses/'):path='licenses/'+path.split('/',2)[2]
            else:continue
            pieces=PurePosixPath(path)
            size+=item.file_size
            need(not pieces.is_absolute() and '..' not in pieces.parts and pieces.parts[0]in
                ('licenses','bin','doc','share')and not stat.S_ISLNK(item.external_attr>>16)
                and size<220<<20,'wheel member')
            dest=out/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            with archive.open(item) as src,dest.open('xb')as f:
                shutil.copyfileobj(src,f)
            dest.chmod(0o700 if path.startswith('bin/')else 0o600)
    origin=b.read(deliver.PKG/'ninja/verified.json')
    need(origin['package']==NINJA and origin['key']=='68B3537F39A313B3E574D06777193F152BDBE6A6','Ninja pin')
    deliver.file(out/'bin/ninja',checked('ninja','usr/bin/ninja'),0o700)
    deliver.file(out/'licenses/ninja-Apache-2.0.txt',Path('/usr/share/licenses/spdx/Apache-2.0.txt'))
    for k in origin['files']:
        if k.startswith('usr/share/licenses/ninja/'):
            deliver.file(out/'licenses'/('ninja-'+Path(k).name),checked('ninja',k))
    need(sorted(p.name for p in (out/'bin').iterdir())==sorted(TOOLS)and
         (out/'doc/cmake-4.5/LICENSE.rst').is_file(),'tool inventory')
    b.write(out/'sources.json',{'cmake':{'sha256':DIGEST,'wheel':WHEEL.name,
        'source':'https://pypi.org/project/cmake/4.5.1/'},'ninja':{k:v for k,v in origin.items()if k!='files'}})
def inventory(root):
    need(safe(root),'unowned development kit')
    result={}
    for f in root.rglob('*'):
        s=f.lstat()
        need(not stat.S_ISLNK(s.st_mode)and s.st_uid==1000 and not s.st_mode&0o077,'kit changed')
        if stat.S_ISDIR(s.st_mode):
            result[str(f.relative_to(root))]=None
        else:
            need(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and
                stat.S_IMODE(s.st_mode)==(0o700 if f.parent==root/'bin'else 0o600),'kit file')
            result[str(f.relative_to(root))]=b.sha(f)
    return result
def verify(home,m):
    link,root=layout(home)
    need(m['version']==VERSION and safe(link)and safe(root.parent)and all(
         (link/k).is_symlink() and (link/k).readlink()==root/'bin'/k for k in TOOLS),'links changed')
    need(inventory(root)==m['files'],'private kit changed')
def erase(home,m):
    link,root=layout(home)
    verify(home,m)
    for k in TOOLS:(link/k).unlink()
    for f,h in m['files'].items():
        if h is not None:(root/f).unlink()
    for f,h in sorted(m['files'].items(),reverse=True):
        if h is None:(root/f).rmdir()
    root.rmdir()
    if m['made_parent']and not any(root.parent.iterdir()):root.parent.rmdir()
def publish(home):
    link,root=layout(home)
    need(safe(home) and safe(link)and safe(root.parent.parent)and not os.path.lexists(root) and
         not any(os.path.lexists(link/k)for k in TOOLS),'occupied development path')
    create=not root.parent.exists()
    ensure(root.parent)
    with tempfile.TemporaryDirectory(dir=root.parent)as d:
        work=Path(d)/'kit'
        work.mkdir()
        sources(work)
        meta=dict(version=VERSION,made_parent=create,files=inventory(work))
        work.rename(root)
        done=[]
        try:
            for k in TOOLS:
                (link/k).symlink_to(root/'bin'/k)
                done.append(k)
            verify(home,meta)
        except BaseException:
            for k in done:
                p=link/k
                if p.is_symlink() and p.readlink()==root/'bin'/k:p.unlink()
            if inventory(root)==meta['files']:root.rename(work)
            raise
        return meta
def smoke(home,p):
    link,root=layout(home)
    env=dict(PATH='/usr/bin:'+str(link),LANG='C',HOME=str(p),TMPDIR=str(p),
             XDG_CONFIG_HOME=str(home/'.config'),XDG_CACHE_HOME=str(p/'cache'))
    def call(*args):
        job=sp.run(args,cwd=p,env=env,timeout=20,stdin=sp.DEVNULL,text=True,
            stdout=sp.PIPE,stderr=sp.STDOUT)
        need(job.returncode==0,'tool '+str(args[0])+' '+job.stdout[-560:])
        return job.stdout
    for k in (*TOOLS,'ccache'):
        need(shutil.which(k,path=env['PATH'])==str(link/k),'other '+k)
    versions={k:call(k,'--version').splitlines()[0]for k in TOOLS}
    need(all(versions[k]==k+' version 4.5.1' for k in TOOLS[:-1])and
         versions['ninja']=='1.13.2','versions '+str(versions))
    need(not call('ccache','--get-config','remote_storage').strip()and
         call('ccache','--get-config','direct_mode').strip()=='false','cache configuration')
    (p/'CMakeLists.txt').write_text("""cmake_minimum_required(VERSION 3.21)
project(example LANGUAGES C CXX)
find_program(CACHE ccache REQUIRED)
set(CMAKE_C_COMPILER_LAUNCHER "${CACHE}")
set(CMAKE_CXX_COMPILER_LAUNCHER "${CACHE}")
add_executable(example check.cpp value.c)
enable_testing()
add_test(NAME example COMMAND example)
""")
    (p/'check.cpp').write_text('extern "C" int answer(void);\nint main(){return answer()==42 ? 0 : 1;}\n')
    (p/'value.c').write_text('#include "setting.h"\nint answer(void){return FACTOR*6;}\n')
    (p/'setting.h').write_text('#define FACTOR 7\n')
    out=p/'out'
    call('cmake','-S','.', '-B','out','-G','Ninja','-DCMAKE_BUILD_TYPE=Release')
    def run(*flags):
        call('cmake','--build','out','--parallel','2',*flags)
        return b.sha(out/'example')
    hashes=[]
    for _ in range(2):
        hashes.append(run('--clean-first'))
        need('100% tests passed'in call('ctest','--test-dir','out'),'test suite')
    no_work='no work to do'in call('ninja','-C','out')
    (p/'setting.h').write_text('#define FACTOR 3\n')
    hashes.append(run())
    bad=sp.run([out/'example'],env=env,cwd=p,timeout=5)
    (p/'setting.h').write_text('#define FACTOR 7\n')
    hashes.append(run())
    need(bad.returncode==1 and no_work and hashes[0]==hashes[1]==hashes[3]!=hashes[2] and
         '100% tests passed'in call('ctest','--test-dir','out'),'incremental rebuild')
    stats=dict(x.split()for x in call('ccache','--print-stats').splitlines()if x)
    hits=int(stats['preprocessed_cache_hit'])
    misses=int(stats['cache_miss'])
    need(hits==misses==3,'cache accounting '+str((hits,misses)))
    return dict(versions=versions,hits=hits,misses=misses,outputs=hashes,incremental=no_work)
def deploy(mode):
    os.umask(0o077)
    need(os.geteuid()==os.getuid()==1000 and mode in ('test','install','verify','remove'),'arguments')
    if mode in ('remove','verify'):
        receipt=b.read(RECEIPT)
        m=receipt['manifest']
        if mode=='remove':
            erase(H,m)
            RECEIPT.unlink()
        else:verify(H,m)
        print('Development kit',mode,'passed.')
        return
    def attempt(home):
        m=publish(home)
        try:
            with tempfile.TemporaryDirectory(dir=B)as d:
                result=smoke(home,Path(d))
            verify(home,m)
            if mode=='install':
                with RECEIPT.open('x')as f:json.dump(dict(manifest=m,proof=result),f)
        except BaseException:
            erase(home,m)
            raise
        if mode=='test':erase(home,m)
        print(mode,'passed',result['versions'],result['hits'],'hits',result['misses'],'misses')
    if mode=='test':
        with tempfile.TemporaryDirectory(dir=B)as d:
            p=Path(d)
            for f in ('.config','.local/bin','.local/share'):(p/f).mkdir(parents=True)
            c=deliver.publish(p,'cache')
            try:attempt(p)
            finally:deliver.erase(p,'cache',c)
        return
    need(not any(shutil.which(k) for k in TOOLS)and not os.path.lexists(RECEIPT),'already installed')
    deliver.verify(H,'cache',b.read(B/'receipt-cache.json')['manifest'])
    attempt(H)
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Use test, install, verify or remove.')
    deploy(sys.argv[1])
