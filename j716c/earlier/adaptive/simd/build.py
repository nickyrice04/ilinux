"""Isolated AArch64 array experiment. Never replace the cross-OS control."""
from pathlib import Path
import os,sys,json,tempfile,subprocess as sp

DIR=Path(__file__).resolve().parent
sys.path.insert(0,str(DIR.parent))
from trial import need,lease,preflight,m,sha
import match

BIN=DIR/'bin'
SRC=Path.home()/'eyelinux/benchmarks/src/membench.c'
SOURCE='fd57bfd5f499683becf9cec1919f47d726c32d65a108b41fecc66b9448f5d34f'
GCC='/usr/bin/gcc'
GCC_PIN='741ced8152a820a28ab88603dd1ceb2343245728ac784839e4b5390f2411890e'
OPTIONS=dict(pair=(0,0),nt_load=(1,0),nt_store=(0,1),nt_both=(1,1))
def rewritten():
    need(sha(SRC)==SOURCE,'unexpected STREAM input')
    text=SRC.read_text()
    before='static void *stream_worker'
    need(text.count(before)==1 and text.count('switch (k) {')==1,'check source structure')
    text=text.replace(before,'#include "stream.h"\n'+before)
    a=text.index('switch (k) {')
    b=text.index('            BARRIER();',a)
    need(text[a:b].count('for (size_t i = lo; i < hi; i++)')==4,'check operations')
    return text[:a]+'''switch (k) {
            case K_COPY:  stream_segment(K_COPY,  C,A,NULL,lo,hi,s); break;
            case K_SCALE: stream_segment(K_SCALE, B,C,NULL,lo,hi,s); break;
            case K_ADD:   stream_segment(K_ADD,   C,A,B,lo,hi,s); break;
            case K_TRIAD: stream_segment(K_TRIAD, A,B,C,lo,hi,s); break;
            }
'''+text[b:]

def monitor():
    s=m.read()[0]
    need(0<max(s['C'],s['temp'])<67 and s['panel']>0 and s['ac'] and -.5<s['age']<2.8
        and not any(s['events'].get(k)for k in ('down','hard','sensor-lost')),'build environment')
    return s['C']

def build():
    os.umask(0o077)
    need(not BIN.exists() and not BIN.is_symlink() and sha(GCC)==GCC_PIN,'check existing build or compiler')
    source=rewritten()
    flags=[GCC,'-O3','-mcpu=native','-pthread']
    common=['-Wall','-Werror','-Wextra']
    proof=dict(original=SOURCE,gcc=GCC_PIN,flags=flags+common,files={},options=OPTIONS,images={},checks={})
    with lease(),tempfile.TemporaryDirectory(dir=DIR)as tmp:
        preflight()
        work=Path(tmp)
        out=work/'bin'
        out.mkdir()
        env=dict(PATH='/usr/bin:/bin',TMPDIR=tmp,HOME=tmp,LC_ALL='C')
        temps=[]
        def execute(args):
            temps.append(monitor())
            r=sp.check_output(args,cwd=work,env=env,stdin=sp.DEVNULL,text=True,timeout=12)
            temps.append(monitor())
            return r
        execute(flags+[str(SRC),'-o','control'])
        need(sha(work/'control')==match.MEM_PIN,'rebuild did not match')
        proof['control']=match.MEM_PIN
        for name in ['stream.h','check.c','build.py']:
            proof['files'][name]=sha(DIR/name)
        (out/'membench.c').write_text(source)
        proof['test_source']=sha(out/'membench.c')
        for code,(load,store) in OPTIONS.items():
            options=[*flags,*common,f'-DLOAD_HINT={load}',f'-DSTORE_HINT={store}','-I',str(DIR)]
            execute(options+[str(DIR/'check.c'),'-o','check'])
            check=execute(['./check']).strip()
            need(check=='10688 checks passed','test count')
            print(code,check,flush=True)
            execute(options+[str(out/'membench.c'),'-o',str(out/code)])
            listing=execute(['/usr/bin/objdump','--disassemble=stream_worker',str(out/code)])
            need(('\tldnp\t' in listing)==bool(load) and ('\tstnp\t' in listing)==bool(store),'missing instruction')
            proof['images'][code]=sha(out/code)
            proof['checks'][code]=check
        proof['boundary_peak_C']=max(temps)
        (out/'receipt.json').write_text(json.dumps(proof,indent=2)+'\n')
        out.rename(BIN)
    print(proof['images'])
if __name__=='__main__':
    if sys.argv[1:]:raise SystemExit('No arguments expected')
    build()
