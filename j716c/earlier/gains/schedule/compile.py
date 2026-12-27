"""Build matching integer work with the system and private LLVM OpenMP runtimes."""
from pathlib import Path
import hashlib,os,subprocess as sp,json,sys,tempfile
D=Path(__file__).resolve().parent
BIN=D.parent/'bin'
TOOL=Path((D.parent.parent/'adaptive/compiler/folder').read_text().strip())/'toolchain'
LLVM=TOOL/'usr/bin/clang'
LIB=BIN/'pkg/openmp/usr/lib'
def sha(f):
    with open(f,'rb')as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def build():
    os.umask(0o077)
    gcc='/usr/bin/gcc'
    files=json.loads((BIN/'pkg/openmp/verified.json').read_bytes())['files']
    if not all(sha(BIN/'pkg/openmp'/f)==v for f,v in files.items()):raise ValueError('openmp payload')
    if sha(LLVM)!=json.loads((TOOL/'toolchain.json').read_bytes())['binary']:raise ValueError('LLVM changed')
    name=D/'phases.c'
    meta={'source':sha(name)}
    for tag,cc,flags in (('gcc',gcc,['-mcpu=native']),
                         ('llvm',LLVM,['-mcpu=apple-m5','-I',LIB/'clang/23/include','-L',LIB,
                                       '-Wl,-rpath,'+str(LIB)])):
        out=BIN/('phases-'+tag)
        with tempfile.TemporaryDirectory(dir=BIN)as tmp:
            env=dict(PATH='/usr/bin',HOME=tmp,LANG='C',TMPDIR=tmp)
            if tag=='llvm':env['LD_LIBRARY_PATH']=str(TOOL/'usr/lib')
            sp.run([cc,'-O3','-Wall','-Wextra','-Werror','-std=c11','-fopenmp',*flags,name,
                    '-o',Path(tmp)/'work'],check=True,timeout=12,env=env)
            (Path(tmp)/'work').replace(out)
        runtime=Path('/usr/lib/libgomp.so.1')if tag=='gcc'else LIB/'libomp.so'
        print(tag,sha(out),runtime.resolve())
        meta[tag]=dict(executable=sha(out),compiler=sha(cc),runtime=sha(runtime),library=str(runtime))
    (BIN/'phases.json').write_text(json.dumps(meta,indent=2)+'\n')
if __name__=='__main__':build()
