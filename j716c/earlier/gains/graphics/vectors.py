"""Check a stand-alone version with different compilers' vector-width choices.
No game code, private inputs, performance claims or changes to installed software.
"""
from pathlib import Path
from collections import Counter
import os,sys,subprocess as sp,tempfile,re
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import ports, nextbox, crosslib
from gains.graphics.ports import b,need
PROBE=D/'arithmetic.c'
LENGTH=(1,2,4,7,8,9,15,16,17,31,32,33,48,63,64,65,127,128,256,257,1024,4095,8192)
DEPTH=(0,1,2,5,16,32)
TARGETS=dict(arm=['-mcpu=apple-m5'],sse=['-march=x86-64'],v2=['-march=x86-64-v2'],
             v3=['-march=x86-64-v3'],narrow=['-march=x86-64-v3','-mprefer-vector-width=128'],
             scalar=['-march=x86-64-v3','-fno-vectorize','-fno-slp-vectorize'])
def expected():
    table={}
    mask=0xffffffff
    for k in range(8):
        start=0x7b627939+0x9e3779b9*k
        data=[(start+i*0x7f4a7c15)&mask for i in range(max(LENGTH))]
        for step in range(max(DEPTH)+1):
            if step:
                data=[((x^(x>>16))*0x7feb352d)&mask for x in data]
                data=[((x^(x>>15))*0x846ca68b+step)&mask for x in data]
            if step in DEPTH:
                for n in LENGTH:table[k,n,step]=sum(data[:n])&mask
    return table
def build(folder,name):
    target=folder/('app-'+name)
    env=dict(PATH='/usr/bin',LANG='C',HOME=str(folder),TMPDIR=str(folder),**crosslib.sysenv())
    compiler=[ports.build.LLVM]if name=='arm'else crosslib.compiler()
    flags=[*compiler,'-std=c11','-Werror','-O3','-fPIE',*TARGETS[name],PROBE]
    asm=target.with_suffix('.s')
    sp.run([*flags,'-S','-o',asm],env=env,check=True,timeout=20)
    sp.run([*flags,'-pie','-Wl,-z,max-page-size=16384','-o',target],env=env,check=True,timeout=20)
    return target,dict(sha=b.sha(target),assembly=b.sha(asm),
                       ymm=len(re.findall(r'[%]ymm[0-9]+',asm.read_text())))
def compare(route,exe,truth):
    label={'arm':'arm','qemu':'qemu','old':'box','new':'box'}[route]
    cmd=ports.sandbox(label,False)
    cmd[cmd.index(str(ports.BIN/('pace-'+('arm'if label=='arm'else'x64')+'-cpu')))]=str(exe)
    if route=='new':cmd=nextbox.candidate(cmd)
    proc=sp.run(cmd,stdin=sp.DEVNULL,capture_output=True,text=True,timeout=15)
    need(not proc.stderr and proc.returncode==0,'check '+route+' '+proc.stderr[:80])
    rows=[tuple(map(int,line.split()))for line in proc.stdout.splitlines()]
    lookup={(k,n,d):v for k,n,d,v in rows}
    need(list(lookup)==[(k,n,d)for k in range(8)for n in LENGTH for d in DEPTH] and
         len(lookup)==len(rows)==len(truth),'row set')
    errors=[k for k,v in lookup.items()if truth[k]!=v]
    counts=lambda i:dict(sorted(Counter(str(k[i])for k in errors).items()))
    return dict(cases=len(lookup),errors=len(errors),by_width=counts(1),by_depth=counts(2),
                examples=[dict(input=list(k),expected=truth[k],got=lookup[k])for k in errors[:4]])
def main():
    os.umask(0o077)
    crosslib.proof()
    pack=dict(nextbox=nextbox.check_build(),existing=ports.identity(),program=b.sha(PROBE),
              cases={},builds={})
    truth=expected()
    need([truth[i,8192,32]for i in range(8)]==b.read(b.RUNS/'x86-correctness.json')['python_checks'],
         'reference changed')
    with tempfile.TemporaryDirectory(dir=ports.BIN)as tmp:
        for name in TARGETS:
            exe,inst=build(Path(tmp),name)
            pack['builds'][name]=inst
            for route in (['arm']if name=='arm'else['qemu','old','new']):
                case=compare(route,exe,truth)
                pack['cases'][route+'-'+name]=case
                print(route,name,inst['ymm'],'YMM operands, errors',case['errors'],'of',case['cases'],flush=True)
                if route in ('arm','qemu'):need(case['errors']==0,'native or emulated control')
    need(pack['builds']['v3']['ymm']>0 and pack['builds']['narrow']['ymm']==0,'vector width')
    out=b.RUNS/'vectors.json'
    if out.exists():need(pack==b.read(out),'results changed')
    else:b.write(out,pack)
    if any(x['errors'] for k,x in pack['cases'].items() if k.startswith('new-')):raise SystemExit(2)
if __name__=='__main__':main()
