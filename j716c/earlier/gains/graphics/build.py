"""Same checked 120 Hz loop compiled from original C for ARM64 and x86-64.
No downloads, package install, binfmt edits or platform-specific source edits.
"""
from pathlib import Path
import os,subprocess as sp,tempfile,sys
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import benchkit as b
from benchkit import need
import mixed
BIN=b.D/'bin'
TOOL=Path((b.AD/'compiler/folder').read_text().strip())/'toolchain'
LLVM=TOOL/'usr/bin/clang'
LLD=BIN/'pkg/lld'
LINK=LLD/'usr/bin/ld.lld'
CROSS=BIN/'cross'
LIB=CROSS/'usr/lib/x86_64-linux-gnu'
VK=mixed.TREE/'build/match/submit/vulkan'
MAIN=mixed.BASE/'pace.c'
ARCHES={'arm':'-mcpu=apple-m5','x64':'-march=x86-64-v2','avx':'-march=x86-64-v3','sse':'-march=x86-64'}
def inputs():
    need(b.sha(LLVM)==b.read(TOOL/'toolchain.json')['binary'],'compiler')
    spec=b.read(LLD/'verified.json')
    for k,v in spec['files'].items():need(b.sha(LLD/k)==v,'linker')
    meta=b.read(CROSS/'verified.json')
    for k,v in meta['objects'].items():need(b.sha(LIB/k)==v,'cross library')
    items=[VK/'fixture.h',VK/'spirv.h',*sorted((VK/'include').glob('**/*.h')),
           *(mixed.BASE/'submit'/f for f in ('harness.h','step.inc','mock.c'))]
    return dict(compiler=b.sha(LLVM),linker=b.sha(LINK),cross=meta,reference=mixed.sources(),
                headers={str(p.relative_to(mixed.TREE)):b.sha(p)for p in items})
def build():
    os.umask(0o077)
    meta=dict(inputs=inputs(),flags=ARCHES,build=b.sha(__file__),outputs={})
    for variant,flags in ARCHES.items():
        for gpu in (False,True):
            name='pace-'+variant+('-vulkan'if gpu else '-cpu')
            with tempfile.TemporaryDirectory(dir=BIN)as tmp:
                env=dict(PATH='/usr/bin',HOME=tmp,TMPDIR=tmp,LANG='C',
                         LD_LIBRARY_PATH=str(LLD/'usr/lib')+':'+str(TOOL/'usr/lib'))
                target=Path(tmp)/'out'
                obj=Path(tmp)/'job.o'
                cmd=[LLVM,'-std=c11','-O3','-Wall','-Wextra','-Werror','-pthread','-fno-omit-frame-pointer',
                     '-I',VK,'-I',VK/'include',flags,MAIN]
                if not gpu:cmd+=['-DPACE_CPU_ONLY']
                if variant=='arm':
                    cmd+=['-o',target]
                    if gpu:cmd+=['-lvulkan']
                    sp.run(cmd,check=True,env=env,timeout=20)
                else:
                    cmd+=['--target=x86_64-linux-gnu','--sysroot='+str(CROSS),'-isystem',
                          CROSS/'usr/include/x86_64-linux-gnu','-fno-pie','-c','-o',obj]
                    sp.run(cmd,check=True,env=env,timeout=20)
                    link=[LINK,'--threads=1','-m','elf_x86_64','-dynamic-linker','/lib64/ld-linux-x86-64.so.2',
                          '-z','max-page-size=16384','-z','relro','-z','now','--hash-style=both',
                          LIB/'crt1.o',LIB/'crti.o',obj,LIB/'libc.so.6',LIB/'libm.so.6']
                    if gpu:link.append(LIB/'libvulkan.so.1')
                    sp.run([*link,LIB/'crtn.o','-o',target],check=True,env=env,timeout=20)
                need(target.is_file() and os.access(target,os.X_OK),'build')
                out=BIN/name
                target.replace(out)
                meta['outputs'][name]=b.sha(out)
                print(name,b.sha(out)[:16],flush=True)
    b.write(BIN/'ports.json',meta)
if __name__=='__main__':build()
