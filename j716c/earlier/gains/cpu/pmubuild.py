"""Emit a private diagnostic build and compare hot-loop bytes with the reference."""
import difflib,hashlib,json,re,subprocess as sp,tempfile,os
from pathlib import Path
D=Path(__file__).resolve().parent
ROOT=D.parent
SOURCE=Path.home()/'eyelinux/benchmarks/src/cpubench.c'
REFERENCE=Path.home()/'eyelinux/build/match/bin/cpubench'
ORIG_SRC='51d499360fa5637becf70b39e41215f24df3b9ffb957e38370788cbf6f7bb86f'
ORIG_EXE='4f91fc3b790eac0c4605a21aed11548989e5fcdcdfc39e9844621e41a2b38f65'
def need(condition, why):
    if not condition:raise RuntimeError(why)
def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def make():
    need(sha(SOURCE)==ORIG_SRC and sha(REFERENCE)==ORIG_EXE,'different original')
    s=SOURCE.read_text()
    for old,new in [
        ('struct targ {','#include "meter.h"\nstruct targ {\n    struct trace detail;'),
        ('    atomic_fetch_add(a->ready, 1);','    measure_setup(&a->detail);\n    atomic_fetch_add(a->ready, 1);'),
        ('    a->cpu_before = cur_cpu();','    measure_start(&a->detail);\n    a->cpu_before = cur_cpu();'),
        ('    a->cpu_after = cur_cpu();','    a->cpu_after = cur_cpu();\n    measure_stop(&a->detail);\n    a->detail.checksum=g_sink;'),
        ('            pthread_join(th[i], NULL);','            pthread_join(th[i], NULL);\n            print_trace(&ta[i].detail,ta[i].t0,ta[i].t1,ta[i].cpu_before,ta[i].cpu_after,iters);')]:
        need(s.count(old)==1,'unknown source')
        s=s.replace(old,new)
    return s
def functions(path):
    assembly=sp.check_output(['/usr/bin/objdump','-d',path],text=True)
    result={}
    for k in ['fma','freq','fma_asm','intmix','sgemm','sort']:
        sec=assembly.split('<k_'+k+'>:\n')[1].split('\n\n')[0]
        # Compare identical instruction encodings in the position-independent inner loop.
        ins=[m.groups() for row in sec.splitlines() if (m:=re.match(r"^\s*([0-9a-f]+):\s+([0-9a-f]{8})\s+(\S+)\s*(.*)$",row))]
        loops=[]
        for i,(addr,opcode,name,operands) in enumerate(ins):
            if not name.startswith(('b.','cbn','cbz')):continue
            jump=re.search(r'([0-9a-f]+) <k_\w+\+',operands)
            if not jump:continue
            start=int(jump[1],16)
            if start>int(addr,16):continue
            body=[(op,n) for ad,op,n,_ in ins[:i+1] if int(ad,16)>=start]
            loops.append(body)
        if not loops:continue
        body=max(loops,key=lambda l:len(l))
        result[k]=dict(opcodes=''.join(x[0]for x in body),instructions=len(body),
                       fmla=sum(x[1]=='fmla' for x in body))
    return result
def build():
    out=ROOT/'bin/counter'
    original=functions(REFERENCE)
    src=make()
    with tempfile.TemporaryDirectory(dir=ROOT/'bin') as where:
        f=Path(where)/'probe.c'
        f.write_text(src)
        dest=f.with_suffix('')
        sp.run(['/usr/bin/cc','-O3','-mcpu=native','-pthread','-I',D,f,'-o',dest],check=True)
        compare=functions(dest)
        matches=[k for k in original if original[k]==compare.get(k)]
        info={k:(v['instructions'],v['fmla']) for k,v in original.items()}
        print(info,matches,flush=True)
        need(set(['fma','freq','fma_asm'])<=set(matches) and original['fma']['fmla']>=24,'loop change')
        receipt=dict(original_source=sha(SOURCE),original_binary=sha(REFERENCE),
                     header=sha(D/'meter.h'),builder=sha(__file__),executable=sha(dest),
                     original=original,diagnostic=compare,identical=matches)
        dest.replace(out)
        (ROOT/'bin/counter.json').write_text(json.dumps(receipt,indent=2)+'\n')
        (D/'probe.diff').write_text(''.join(difflib.unified_diff(SOURCE.read_text().splitlines(True),
              src.splitlines(True),fromfile='cpubench.c',tofile='diagnostic.c')))
if __name__=='__main__':
    os.umask(0o077)
    build()
