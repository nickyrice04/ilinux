"""Only run an SME feature check after checking its generated return sequence."""
from pathlib import Path
import sys,subprocess as sp,re,os,tempfile
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import benchkit as b
from benchkit import need
B=b.D/'bin'
ARCH='armv8.4-a+dotprod+fp16+bf16+i8mm+sme2+nosve'
FLAGS=['-fno-omit-frame-pointer','-mno-omit-leaf-frame-pointer']
PROBE='#include <arm_sme.h>\n__arm_locally_streaming int main(){__asm__ volatile("smstart; smstop;"); return 0;}\n'
def check():
    os.umask(0o077)
    data={}
    with tempfile.TemporaryDirectory(dir=B)as tmp:
        p=Path(tmp)
        src=p/'feature.cpp';src.write_text(PROBE)
        env=dict(PATH='/usr/bin',LANG='C',TMPDIR=tmp,HOME=tmp)
        cmd=['/usr/bin/g++','-std=gnu++17','-march='+ARCH]
        macros=sp.check_output([*cmd,'-dM','-E',src],text=True,env=env)
        need('#define __ARM_FEATURE_SME2 1'in macros and '#define __ARM_FEATURE_SVE 1'not in macros,
             'ISA selection')
        for name,opts in [('original',['-O0']),('frames',['-O0',*FLAGS]),('release',['-O3',*FLAGS])]:
            assembly=sp.check_output([*cmd,*opts,'-S','-o','-',src],text=True,env=env)
            main=assembly.split('\nmain:\n')[1].split('\n.LFE')[0]
            steps={k:main.find(q)for k,q in {'call':'bl\t__arm_get_current_vg','save':'stp\tx29, x30',
                                           'restore':'ldp\tx29, x30','return':'\tret'}.items()}
            ok=0<=steps['save']<steps['call']<steps['restore']<steps['return']
            data[name]=dict(link_register_saved=ok,steps=steps,executions=0,main=main)
            if name=='original':continue
            need(ok,'different return sequence')
            exe=p/name
            sp.run([*cmd,*opts,src,'-o',exe],check=True,timeout=6,env=env)
            for cpu in range(18):
                sp.run(['/usr/bin/taskset','-c',str(cpu),exe],env=env,check=True,timeout=3)
                data[name]['executions']+=1
    report=dict(compiler=b.sha('/usr/bin/g++'),source=PROBE,arch=ARCH,flags=FLAGS,tests=data)
    b.write(B/'feature.json',report)
    print('Guarded SME checks',sum(x['executions']for x in data.values()),'passed')
if __name__=='__main__':check()
