"""Controlled Clang build of the same x264 revision in a private directory."""
import json,os,subprocess as sp,sys,tempfile
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D.parent),str(D)]
from compiler.toolchain import root,env,need,digest
from trial import capture,line,sha
from codec import ffmpeg

HERE=D.parent.parent/'cpu/codec'
SOURCE=Path((HERE/'folder').read_text().strip())/'upstream'
# The first LTO trial failed while opening the encoder. Never reselect it.
TARGETS=('plain',)
REV='b35605ace3ddf7c1a5d67a2eb553f034aef41d55'
CONFIG='b78e5df2d38623df922ba7425d93451902d4dfa084712b669cd95b48cebe5cb3'
FLAGS='-O3 -mcpu=apple-m5 -fno-semantic-interposition -fno-plt -fstack-protector-strong -fstack-clash-protection -D_FORTIFY_SOURCE=3 -Wformat -Werror=format-security -mbranch-protection=standard'
LD_FLAGS='-Wl,-z,relro,-z,now,-z,noexecstack -Wl,--as-needed'
def check():
    p=root()
    tools=p/'toolchain'
    cc=tools/'usr/bin/clang'
    need(digest(cc)==json.loads((tools/'toolchain.json').read_bytes())['binary'],'different compiler')
    need(SOURCE.parent.parent==p.parent and SOURCE.parent.name.startswith('cpu-encoder.') and
         sp.check_output(['git','rev-parse','HEAD'],cwd=SOURCE,text=True).strip()==REV and
         not sp.check_output(['git','status','--porcelain'],cwd=SOURCE),'upstream changed')
    need(digest(SOURCE/'x264.h')==digest(Path('/usr/include/x264.h')) and
         digest(Path('/usr/include/x264_config.h'))==CONFIG and
         digest(SOURCE/'configure')=='3120354a746e3b5924ff43a39ff772f0a23a93c1daa366d9d7f5ce60b23fe8d7' and
         digest(SOURCE/'Makefile')=='e870c51c06a19b49a72d2dda03ac1732811dec7fd2dcb643ca70a597ba0b7559',
         'unexpected headers or build scripts')
    ffmpeg.verified_argv()
    return tools,cc
def module(name):
    need(name in TARGETS,'wrong variant')
    return root()/('codec-'+name)
def details(path):
    return [line for line in path.read_text().splitlines() if line.startswith(
        ('#define X264_GPL ','#define X264_INTERLACED ','#define X264_BIT_DEPTH ','#define X264_CHROMA_FORMAT '))]
def verify(name):
    path=module(name)
    lib=path/'run'/ffmpeg.SONAME
    receipt=json.loads((path/'receipt.json').read_bytes())
    need(receipt['revision']==REV and receipt['target']==name and receipt['library']==digest(lib) and
         not lib.is_symlink() and lib.stat().st_uid==os.getuid() and
         list(lib.parent.iterdir())==[lib],'changed codec')
    cmd=[ffmpeg.LOADER,'--library-path',str(lib.parent)]
    resolved=sp.check_output(cmd+['--list',str(ffmpeg.FFMPEG)],timeout=5)
    need(f'{ffmpeg.SONAME} => {lib} '.encode() in resolved,'codec not linked')
    return cmd+[str(ffmpeg.FFMPEG)]
def worker(name):
    os.umask(0o077)
    tools,cc=check()
    final=module(name)
    need(not final.exists(),'prior build exists')
    with tempfile.TemporaryDirectory(dir=root()) as tmp:
        dst=Path(tmp)/'release'
        dst.mkdir()
        log=root()/('codec-'+name+'.log')
        options=['--disable-cli','--enable-shared','--enable-pic','--prefix='+str(dst/'private')]
        environment=dict(env(tools),CC=str(cc),CFLAGS=FLAGS,LDFLAGS=LD_FLAGS)
        with log.open('w') as f:
            sp.run([SOURCE/'configure',*options],check=True,cwd=dst,env=environment,stdout=f,
                   stderr=sp.STDOUT,timeout=50)
            hdr=dst/'x264_config.h'
            ref=Path('/usr/include/x264_config.h')
            need(len(details(hdr))==4 and details(hdr)==details(ref),'public settings differ')
            hdr.write_bytes(ref.read_bytes())
            config=dst/'config.mak'
            info=config.read_text()
            need(str(cc) in info and '-mcpu=apple-m5' in info and
                 '-flto' not in info,'compiler or LTO mismatch')
            with config.open('a') as fp:fp.write('\nCFLAGS+=-fvectorize -fslp-vectorize\n')
            sp.run(['/usr/bin/make','-j5',ffmpeg.SONAME],check=True,cwd=dst,env=environment,
                   stdout=f,stderr=sp.STDOUT,timeout=110)
        lib=dst/ffmpeg.SONAME
        listing=sp.check_output(['readelf','-lWd',lib],text=True,timeout=8)
        need(any('GNU_STACK' in s and ' RW ' in s for s in listing.splitlines()) and
             'GNU_RELRO' in listing and ('BIND_NOW' in listing or ' NOW' in listing) and
             'RPATH' not in listing and 'RUNPATH' not in listing,'unexpected linking')
        (dst/'run').mkdir()
        lib.rename(dst/'run'/ffmpeg.SONAME)
        build=dict(target=name,flags=FLAGS,ldflags=LD_FLAGS,revision=REV,
                   config=digest(config),header=digest(hdr),compiler=digest(cc),
                   library=digest(dst/'run'/ffmpeg.SONAME),source_header=digest(SOURCE/'x264.h'))
        (dst/'receipt.json').write_text(json.dumps(build,indent=2)+'\n')
        dst.rename(final)
    verify(name)
    print(json.dumps(build),flush=True)
def make(name):
    check()
    need(name in TARGETS,'not a supported comparison')
    with capture('codec-build') as r:
        r.limit=76
        r.settle('H',4,58)
        j=r.run(['/usr/bin/python3','-I','-B',str(Path(__file__).resolve()),'--worker',name],175)
        need(json.loads(j['value'])['target']==name,'wrong build')
        verify(name)
        line(r.log,event='built',job=j)
        r.wait(4,lambda q:q['C']<61 and q['applied']==q['request']==2100)
        print(name,'built in',round(j['end']-j['begin'],2),'s, peak',max(q['C']for q in r.obs),'C')
if __name__=='__main__':
    if len(sys.argv)!=3 or sys.argv[1] not in ('--worker','--build') or sys.argv[2] not in TARGETS:
        raise SystemExit('Use --build plain.')
    (worker if sys.argv[1]=='--worker' else make)(sys.argv[2])
