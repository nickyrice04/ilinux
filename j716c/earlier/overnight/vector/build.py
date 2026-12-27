"""Compare fixed-work register tiles using ARM ACLE while leaving the reference untouched."""
from pathlib import Path
import os,sys,subprocess as sp,hashlib
ROOT=Path.home()/'eyelinux'
HERE=Path(__file__).resolve().parent
OUT=ROOT/'build/night/pace'
LAB=ROOT/'build/match'
SRC=ROOT/'benchmarks/match/pace.c'
D=LAB/'submit/vulkan'
FLAGS=['-std=c11','-O3','-Wall','-Wextra','-Werror','-pthread','-I'+str(SRC.parent),'-I'+str(D),'-I'+str(D/'include'),'-I'+str(LAB/'submit/include')]
def impl(kind,accs):
    assert kind in ('sme','neon')
    assert accs in (2,4,6,8,12,16)
    sme=kind=='sme'
    if sme:
        src='''#include <arm_sve.h>
#include <arm_sme.h>
uint32_t tile_stream(uint32_t seed, unsigned n) __arm_streaming {
    const svbool_t all=svptrue_b32();
    const unsigned vl=svcntw();
    const svuint32_t c=svdup_n_u32(0x7feb352du), d=svdup_n_u32(0x846ca68bu);
    svuint32_t sum=svdup_n_u32(0);
'''
        init='svindex_u32(seed+0x7f4a7c15u*(i+%d*vl),0x7f4a7c15u)'
        vx='svuint32_t'
        step=['svmul_u32_x(all,sveor_u32_x(all,X,svlsr_n_u32_x(all,X,16)),c)',
              'svadd_n_u32_x(all,svmul_u32_x(all,sveor_u32_x(all,X,svlsr_n_u32_x(all,X,15)),d),round)']
        add='svadd_u32_x(all,sum,X)';reduce='(uint32_t)svaddv_u32(all,sum)'
    else:
        src='''#include <arm_neon.h>
uint32_t tile(uint32_t seed, unsigned n) {
    const unsigned vl=4;
    const uint32x4_t idx={0,0x7f4a7c15u,2*0x7f4a7c15u,3*0x7f4a7c15u};
    const uint32x4_t c=vdupq_n_u32(0x7feb352du), d=vdupq_n_u32(0x846ca68bu);
    uint32x4_t sum=vdupq_n_u32(0);
'''
        init='vaddq_u32(idx,vdupq_n_u32(seed+0x7f4a7c15u*(i+%d*vl)))'
        vx='uint32x4_t'
        step=['vmulq_u32(veorq_u32(X,vshrq_n_u32(X,16)),c)',
              'vaddq_u32(vmulq_u32(veorq_u32(X,vshrq_n_u32(X,15)),d),vdupq_n_u32(round))']
        add='vaddq_u32(sum,X)';reduce='vaddvq_u32(sum)'
    src+='    unsigned i=0;\n'
    src+=f'    for (;n-i>={accs}*vl;i+={accs}*vl) {{\n'
    src+=''.join(f'        {vx} a{j}={init%j};\n' for j in range(accs))
    src+='        for (unsigned round=1;round<=32;round++) {\n'
    for s in step:
        src+=''.join('            a%d='%j+s.replace('X','a%d'%j)+';\n' for j in range(accs))
    src+='        }\n'
    src+=''.join('        sum='+add.replace('X','a%d'%j)+';\n' for j in range(accs))
    src+='    }\n    uint32_t result='+reduce+';\n'
    src+='''    for (;i<n;i++) {
        uint32_t v=seed+i*0x7f4a7c15u;
        for (unsigned j=1;j<=32;j++) {
            v=(v^(v>>16))*0x7feb352du;
            v=(v^(v>>15))*0x846ca68bu;
            v+=j;
        }
        result+=v;
    }
    return result;
}
'''
    return '#include <stdint.h>\n'+src
def launch(cmd):
    sp.run(cmd,check=True,cwd=ROOT,timeout=35)
def build(k,m):
    directory=OUT/(k+str(m))
    directory.mkdir(mode=0o700,exist_ok=True)
    candidate=directory/'tile.c'
    candidate.write_text(impl(k,m))
    obj=directory/'tile.o'
    launch(['cc',*FLAGS,*(['-march=armv9.2-a+sme2+nosve'] if k=='sme' else []),'-c',candidate,'-o',obj])
    (directory/'tile.s').write_bytes(sp.check_output(['objdump','-d',obj]))
    if k=='sme':
        code=(directory/'tile.s').read_text()
        assert 'smstop' not in code and 'smstart' not in code and 'get_current_vg' not in code
        assert 'tile_stream' in code
        launch(['cc','-c',HERE/'wrap.S','-o',directory/'entry.o'])
        launch(['ld','-r',directory/'entry.o',obj,'-o',directory/'wrapped.o'])
        obj=directory/'wrapped.o'
    base=SRC.read_text()
    assert 'ROW=8192, ROUNDS=32' in base and 'x=(x^(x>>16))*0x7feb352du;' in base
    a=base.index('__attribute__((noinline))\nstatic uint32_t block(')
    b=base.index('static void *cpu_work(',a)
    source=directory/'pace.c'
    gate=''
    if k=='sme':
        gate='''#include <sys/auxv.h>
#include <asm/hwcap.h>
__attribute__((constructor)) static void check_sme(void) {
    if (!(getauxval(AT_HWCAP2)&HWCAP2_SME2)) fail("SME2 unavailable");
}
'''
    source.write_text(base[:a]+gate+'extern uint32_t tile(uint32_t, unsigned);\n#define block tile\n'+base[b:])
    launch(['cc',*FLAGS,source,obj,'-lvulkan','-o',directory/'pace'])
    launch(['cc',*FLAGS,HERE/'verify.c',obj,'-o',directory/'verify'])
    proc=sp.run([directory/'verify'],check=True,capture_output=True,text=True,timeout=15)
    print(k,m,proc.stdout.strip(),flush=True)
if __name__=='__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    for kid in ('neon','sme'):
        for width in (4,8,16):build(kid,width)
