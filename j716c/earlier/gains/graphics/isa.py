"""Identify the user-mode translator's advertised target and compare compiler output.
No instruction-set overrides. All guest execution uses the existing CPU-only sandbox.
"""
import sys,os,subprocess as sp,tempfile,json,collections,re
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import benchkit as b
from benchkit import need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import ports, crosslib as g
tool=ports.build
PROBE=r'''#include <stdio.h>
int main(void) {
    __builtin_cpu_init();
    printf("{\"v2\":%d,\"v3\":%d,\"sse41\":%d,\"avx2\":%d}\n",
      !!__builtin_cpu_supports("x86-64-v2"),!!__builtin_cpu_supports("x86-64-v3"),
      !!__builtin_cpu_supports("sse4.1"),!!__builtin_cpu_supports("avx2"));
    return 0;
}
'''
def capabilities(d,env):
    src=d/'capabilities.c'
    src.write_text(PROBE)
    exe=d/'target'
    sp.run([*g.compiler(),'-march=x86-64','-Werror','-O2',src,'-o',exe],check=True,env=env,timeout=20)
    argv=ports.sandbox('box',False)
    i=argv.index(str(tool.BIN/'pace-x64-cpu'))
    argv[i]=str(exe)
    raw=sp.run(argv,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE,text=True,timeout=10)
    need(raw.returncode==0 and not raw.stderr,'guest metadata '+raw.stderr[-180:])
    result=json.loads(raw.stdout)
    need(result['v2']==result['sse41']==1 and result['v3']<=result['avx2'],'base guest target')
    return result
def inspect(d,env,k):
    src=tool.MAIN
    asm=d/'work.s'
    obj=d/'job.o'
    exe=d/'control'
    flags=[tool.LLVM,'-std=c11','-O3','-Wall','-Wextra','-Werror','-pthread','-fno-omit-frame-pointer',
             '-I',tool.VK,'-I',tool.VK/'include',tool.ARCHES[k],src,'-DPACE_CPU_ONLY',
             '--target=x86_64-linux-gnu','--sysroot='+str(tool.CROSS),'-isystem',
             tool.CROSS/'usr/include/x86_64-linux-gnu','-fno-pie']
    sp.run([*flags,'-S','-o',asm],env=env,timeout=19,check=True)
    sp.run([*flags,'-c','-o',obj],env=env,timeout=19,check=True)
    sp.run([tool.LINK,'--threads=1','-m','elf_x86_64','-dynamic-linker','/lib64/ld-linux-x86-64.so.2',
            '-z','max-page-size=16384','-z','relro','-z','now','--hash-style=both',
            *(tool.LIB/n for n in ('crt1.o','crti.o')),obj,
            *(tool.LIB/n for n in ('libc.so.6','libm.so.6','crtn.o')),'-o',exe],env=env,timeout=12,check=True)
    need(b.sha(exe)==b.sha(tool.BIN/('pace-'+k+'-cpu')),'rebuild')
    lines=asm.read_text()
    ops=collections.Counter(re.findall(r'^\s*(v?pmul\w+|v?psrld|v?pshufd|v?punpck\w+)\s',lines,re.M))
    need(ops,'no vector operations')
    return dict(executable=b.sha(exe),assembly=b.sha(asm),target=tool.ARCHES[k],ops=dict(ops))
def main():
    os.umask(0o077)
    inputs=ports.identity()
    g.proof()
    with tempfile.TemporaryDirectory(dir=tool.BIN)as temp:
        d=Path(temp)
        env=dict(PATH='/usr/bin',LANG='C',HOME=temp,TMPDIR=temp,**g.sysenv())
        result=dict(inputs=inputs,source=b.sha(__file__),guest=capabilities(d,env),
                builds={k:inspect(d,env,k)for k in ('sse','x64','avx')})
        print(result['guest'])
        for k,v in result['builds'].items():print(k,v['ops'])
    target=b.RUNS/'instructions.json'
    if target.exists():need(result==b.read(target),'instruction probe change')
    else:b.write(target,result)
if __name__=='__main__':main()
