"""Compare private CPU modules, leaving the installed llama.cpp and MLX paths intact."""
from pathlib import Path
import sys,os,shutil,tempfile,subprocess as sp,hashlib,tarfile,json,re,statistics as st
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import benchkit as b
from benchkit import need
sys.path.insert(0,str(D.parent.parent))
from gains.kai import feature as f
from gains.build import cache
from gains.apps import decode
from gains.tools import apps
B=b.D/'bin'
KIT=B/'kai'
DIST=B/'sources/kleidiai-v1.24.0-src.tar.gz'
URL='https://github.com/ARM-software/kleidiai/releases/download/v1.24.0/'+DIST.name
SOURCE=KIT/'kleidiai-v1.24.0'
SHA='9348b969e042d8890a54b01a463dbe71f5a4c074b5329e9c26a85ef3b68aa19b'
PROJECT=decode.SRC
COMMIT='61881b1f7f0b13d9e46d561fc25afcd6bbaec479'
PREFIX=decode.ROOT/'cmake/data'
CMAKE=PREFIX/'bin/cmake'
CMAKE_SHA='5e8baa2217724dda50c2af1f159db9530bc3c9276feff8223633f9ce2eceae2f'
TAGS={'clean':(False,True),'neon':(True,False),'sme':(True,True),'team':(False,True)}
def base():
    os.umask(0o077)
    need(os.getuid()==os.geteuid()==1000 and os.uname().machine=='aarch64','host')
    need(b.sha(CMAKE)==CMAKE_SHA and
         b.sha(PROJECT/'ggml/src/ggml-cpu/CMakeLists.txt')=='8f540fdf899f1de3e9b08b2768c8546a9416794a9b290615d50bbec80f5fc84c','source manifest')
    test=b.read(B/'feature.json')
    need(test['compiler']==b.sha('/usr/bin/g++') and test['arch']==f.ARCH and test['flags']==f.FLAGS and
         all(test['tests'][k]['link_register_saved'] and test['tests'][k]['executions']==18 for k in ('frames','release')),'feature checks')
    cache.verify()
def inputs():
    base()
    env=dict(PATH='/usr/bin',HOME='/nonexistent',GIT_CONFIG_NOSYSTEM='1',GIT_OPTIONAL_LOCKS='0',LANG='C')
    def git(*cmd):
        return sp.check_output(['/usr/bin/git','-c','core.fsmonitor=false','-C',PROJECT,*cmd],
                               env=env,timeout=15,text=True).strip()
    need(git('rev-parse','HEAD')==COMMIT and not git('status','--porcelain','--untracked-files=no'),
         'original checkout changed')
    need(DIST.stat().st_size==2466038 and b.sha(DIST)==SHA and
         apps.sha(DIST,'md5')=='2f02ebe29573d45813e671eb304f2a00','archive')
    return dict(tag='v1.24.0',url=URL,archive=SHA,commit=COMMIT,feature=b.sha(B/'feature.json'),
                gcc=b.sha('/usr/bin/gcc'),gpp=b.sha('/usr/bin/g++'),cmake=b.sha(CMAKE),
                loader=b.sha('/usr/bin/bwrap'),cache=b.sha(cache.LOCAL/'manifest.json'))
def prepare():
    base()
    KIT.mkdir(exist_ok=True,mode=0o700)
    apps.fetch(URL,DIST,2466038,True)
    meta=inputs()
    need(not SOURCE.exists(),'source already unpacked')
    with tempfile.TemporaryDirectory(dir=KIT)as d:
        with tarfile.open(DIST)as t:
            members=t.getmembers()
            need(all((x.isreg()or x.isdir())and x.name.split('/')[0]==SOURCE.name and
                     '..'not in Path(x.name).parts for x in members) and sum(x.size for x in members)<120<<20,'archive types')
            t.extractall(path=d,members=members,filter='data')
        p=Path(d)/SOURCE.name
        need((p/'CMakeLists.txt').is_file(),'Arm project')
        p.rename(SOURCE)
    b.write(KIT/'source.json',dict(inputs=meta,tree=files()))
    (KIT/'cache').mkdir(exist_ok=True)
    print('Verified Arm source',len(files()),'files')
def files():
    return {str(p.relative_to(SOURCE)):b.sha(p)for p in sorted(SOURCE.rglob('*'))if p.is_file()}
def describe(tag):
    on,sme=TAGS[tag]
    arch=f.ARCH if sme else f.ARCH.replace('+sme2','')
    flags=' '.join(['-mtune=apple-m5',*f.FLAGS])
    opts=dict(CMAKE_BUILD_TYPE='Release',CMAKE_EXPORT_COMPILE_COMMANDS='ON',BUILD_SHARED_LIBS='ON',
      CMAKE_C_FLAGS=flags,CMAKE_CXX_FLAGS=flags,
      CMAKE_C_COMPILER_LAUNCHER=cache.LOCAL/'ccache',CMAKE_CXX_COMPILER_LAUNCHER=cache.LOCAL/'ccache',
      CMAKE_SKIP_RPATH='ON',FETCHCONTENT_FULLY_DISCONNECTED='ON',
      GGML_NATIVE='OFF',GGML_CPU='ON',GGML_CPU_ARM_ARCH=arch,GGML_OPENMP='OFF' if tag=='team' else 'ON',
      GGML_BLAS='OFF',GGML_VULKAN='OFF',GGML_CCACHE='OFF',GGML_CPU_KLEIDIAI='ON' if on else 'OFF',
      GGML_BUILD_TESTS='OFF',GGML_BUILD_EXAMPLES='OFF',LLAMA_BUILD_COMMON='OFF',LLAMA_OPENSSL='OFF',
      LLAMA_BUILD_TESTS='OFF',LLAMA_BUILD_TOOLS='OFF',LLAMA_BUILD_SERVER='OFF',LLAMA_BUILD_UI='OFF',
      LLAMA_BUILD_APP='OFF',LLAMA_BUILD_EXAMPLES='OFF',LLAMA_BUILD_NUMBER=10280,LLAMA_BUILD_COMMIT=COMMIT[:9])
    if on:opts['FETCHCONTENT_SOURCE_DIR_KLEIDIAI_DOWNLOAD']=SOURCE
    return [f'-D{k}={v}'for k,v in opts.items()]
def isolate(out,cmd):
    args=['/usr/bin/bwrap','--new-session','--die-with-parent','--unshare-all',
          '--ro-bind','/usr','/usr','--symlink','usr/lib','/lib','--symlink','usr/bin','/bin',
          '--proc','/proc','--dev','/dev','--tmpfs','/tmp','--clearenv']
    for p in (PROJECT,SOURCE,PREFIX,cache.LOCAL,Path('/sys/devices/system/cpu')):
        args+=['--ro-bind',p,p]
    for p in (out,KIT/'cache'):args+=['--bind',p,p]
    env=dict(PATH=str(PREFIX/'bin')+':/usr/bin',HOME='/tmp',TMPDIR='/tmp',LANG='C',GIT_CONFIG_NOSYSTEM='1',
             GIT_OPTIONAL_LOCKS='0',GIT_TERMINAL_PROMPT='0',CCACHE_CONFIGPATH='/dev/null',CCACHE_DIR=KIT/'cache',
             CCACHE_NODIRECT='1',CCACHE_COMPILERCHECK='content',CCACHE_MAXSIZE='1G')
    for k,v in env.items():args+=['--setenv',k,v]
    return list(map(str,[*args,'--chdir',out,*cmd]))
def launch(args,log):
    with log.open('xb')as raw:
        r=sp.run(args,stdin=sp.DEVNULL,stdout=raw,stderr=sp.STDOUT,timeout=160)
    if r.returncode:
        text=log.read_text(errors='replace')
        lines=[l for l in text.splitlines()if 'error' in l.lower() or 'fatal' in l.lower()]
        raise SystemExit((' '.join(lines)if lines else text[-250:])[:300])
def child(tag,directory,stage):
    out=Path(directory)
    need(tag in TAGS and out.parent==KIT and out.name.startswith('obj-'+tag+'-')and not out.is_symlink(),'build dir')
    cmd=[CMAKE,'-S',PROJECT,'-B',out,'-G','Unix Makefiles',*describe(tag)] if stage=='configure'else [
        CMAKE,'--build',out,'--parallel','9','--target','ggml-cpu']
    log=out/(stage+'.txt')
    launch(isolate(out,cmd),log)
    print(b.compact(dict(stage=stage,log=b.sha(log))))
def cpu(tag):return KIT/tag/'libggml-cpu.so.0'
def validate(tag):
    r=b.read(KIT/tag/'module.json')
    need(r['input']==b.read(KIT/'source.json')['inputs'] and r['flags']==describe(tag)and
         r['binary']==b.sha(cpu(tag))and r['tag']==tag,'CPU module')
    return r
def install_private(tag,out,folder):
    table=b.read(out/'compile_commands.json')
    cmd=[q['command']for q in table if q['file'].endswith('/ggml-cpu/ggml-cpu.c')]
    need(len(cmd)==1 and '+nosve'in cmd[0]and '-mno-omit-leaf-frame-pointer'in cmd[0] and
         ('+sme2'in cmd[0])==TAGS[tag][1]and ('GGML_USE_CPU_KLEIDIAI'in cmd[0])==TAGS[tag][0],'targets')
    exe=out/'bin/libggml-cpu.so.0'
    need(exe.resolve().is_relative_to(out)and exe.is_file(),'output')
    symbols=sp.check_output(['/usr/bin/nm','-D',exe],text=True)
    need('ggml_backend_cpu' in symbols and ('GOMP_barrier' in symbols)==(tag!='team'),'backend symbols')
    disasm=sp.check_output(['/usr/bin/objdump','-d',exe],text=True,timeout=12)
    mopa=len(re.findall(r'\b(?:smopa|umopa|fmopa|bfmopa)\b',disasm))
    need((mopa>0)==(tag=='sme'),'matrix instruction check '+str(mopa))
    with tempfile.TemporaryDirectory(dir=KIT)as tmp:
        dest=Path(tmp)/'module'
        dest.mkdir()
        shutil.copy2(exe,dest/'libggml-cpu.so.0')
        b.write(dest/'module.json',dict(input=inputs(),tag=tag,flags=describe(tag),binary=b.sha(exe),
                 mopa=mopa,build=out.name,observations=folder.name))
        dest.rename(KIT/tag)
    print(tag,'private library',validate(tag)['binary'],'outer products',mopa,flush=True)
def build(tag):
    meta=inputs()
    need(tag in TAGS and not (KIT/tag).exists(),'tag in use')
    need(b.read(KIT/'source.json')==dict(inputs=meta,tree=files()),'source files changed')
    out=Path(tempfile.mkdtemp(prefix='obj-'+tag+'-',dir=KIT))
    print(out,flush=True)
    plan=dict(input=meta,tag=tag,flags=describe(tag),object_dir=out.name)
    with b.session('make-'+tag,plan)as r:
        folder=r.folder
        for stage in ('configure','compile'):
            b.mode_ready(r,'H',4,53)
            job=b.run_job(r,['/usr/bin/python3','-I','-B',Path(__file__).resolve(),'--child',tag,out,stage],timeout=165)
            need(json.loads(job['value'])==dict(stage=stage,log=b.sha(out/(stage+'.txt'))),'build log')
            b.line(r.log,event='stage',stage=stage,job=job)
            print(stage,round(job['end']-job['begin'],3),'s',flush=True)
            b.finish(r,job,tail=7)
    need(inputs()==meta,'toolchain changed')
    install_private(tag,out,folder)
if __name__=='__main__':
    if sys.argv[1:]==['--prepare']:prepare()
    elif sys.argv[1:2]==['--child']and len(sys.argv)==5:child(*sys.argv[2:])
    elif sys.argv[1:2]==['--build']and len(sys.argv)==3:build(sys.argv[2])
    else:raise SystemExit('Use --prepare once then --build clean, neon, team or sme.')

