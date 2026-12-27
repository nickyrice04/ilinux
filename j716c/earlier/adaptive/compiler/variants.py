"""Build private comparisons without changing the user's CC or original benchmark binaries."""
import json,os,sys,subprocess as sp,tempfile
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from toolchain import digest,env,need,root
ORIGINAL=Path.home()/'eyelinux/benchmarks/src'
SOURCES={ORIGINAL/'cpubench.c':'51d499360fa5637becf70b39e41215f24df3b9ffb957e38370788cbf6f7bb86f',
         ORIGINAL/'membench.c':'fd57bfd5f499683becf9cec1919f47d726c32d65a108b41fecc66b9448f5d34f'}
# On this kernel Clang 23 on "native" emits a generic v8a target without
# the board's DIT feature. The explicit M5 target retains the source intact.
NAMES={'G':('gcc','native'),'A':('clang','apple-m4'),'C':('clang','apple-m5')}
def build():
    os.umask(0o077)
    for p,ref in SOURCES.items():need(digest(p)==ref,'source drift')
    base=root()
    dest=base/'toolchain'
    cli=dest/'usr/bin/clang'
    info=json.loads((dest/'toolchain.json').read_bytes())
    need(info['binary']==digest(cli),'driver changed')
    clean=dict(PATH='/usr/bin:/bin',HOME=str(base),TMPDIR=str(base),LANG='C.UTF-8')
    manifest={'compiler':info,'sources':{p.name:digest(p)for p in [*SOURCES,D/'fixedsort.c']},'outputs':{}}
    for tag,(vendor,target) in NAMES.items():
        compiler='/usr/bin/gcc' if vendor=='gcc' else str(cli)
        environment=clean if vendor=='gcc' else env(dest)
        version=sp.check_output([compiler,'--version'],env=environment,text=True,timeout=5).splitlines()[0]
        print(tag,version,flush=True)
        for path in (*SOURCES,D/'fixedsort.c'):
            final=base/(tag+'-'+path.stem)
            with tempfile.TemporaryDirectory(dir=base)as work:
                out=Path(work)/final.name
                options=['-O3','-mcpu='+target,'-pthread']
                if path.parent==D:options+=['-I',str(ORIGINAL)]
                sp.run([compiler,*options,path,'-o',out],env=environment,cwd=work,check=True,timeout=25)
                if path.parent==D:
                    x=sp.check_output([out,'--check'],env=clean,text=True,timeout=12)
                    need(x.strip()=='six complete arrays matched','output mismatch')
                out.chmod(0o500)
                out.replace(final)
                manifest['outputs'][final.name]=dict(compiler=version,options=options,sha256=digest(final))
                print(final.name,digest(final)[:12],flush=True)
    (base/'variants.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('GCC rebuild matches installed cpubench',digest(base/'G-cpubench')==digest(ORIGINAL.parents[1]/'build/match/bin/cpubench'))
if __name__=='__main__':build()
