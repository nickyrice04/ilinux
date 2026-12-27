"""Did waiting for a CPU cost time? Count each worker between prompt and final output."""
from pathlib import Path
import os,sys,json,statistics as st,tempfile,hashlib,subprocess as sp,re
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.apps import decode,binding
B=decode.B
TAG='latency'
EXE=B/'queue-worker'
def code():
    src=(D/'decode.cpp').read_text()
    for before,after in (
            ('int main(int argc,','#include "queues.h"\nint main(int argc,'),
            ('    for(int k=0;k<r;k++) {','    Snapshot a;\n    need(r==1&&nt==ntp,"one team");\n    for(int k=0;k<r;k++) {'),
            ('            uint64_t before=now();','            if(step==1)a=sample_workers();\n            uint64_t before=now();'),
            ('    need(!any_offload,"offload");','    const Snapshot z=sample_workers();\n    need(!any_offload,"offload");'),
            ('    std::puts("]}");','    dump_workers(a,z);\n    std::puts("]}");')):
        need(src.count(before)==1,'diagnostic patch')
        src=src.replace(before,after)
    return src
def metadata():
    return dict(source=hashlib.sha256(code().encode()).hexdigest(),header=b.sha(D/'queues.h'),
        compiler=b.sha('/usr/bin/g++'),helpers=[b.sha('/usr/bin/'+f)for f in ('chrt','uclampset','nice')])
def build():
    os.umask(0o077)
    need(not EXE.exists(),'binary exists')
    with tempfile.TemporaryDirectory(dir=B)as temp:
        env=dict(PATH='/usr/bin',HOME=temp,TMPDIR=temp,LANG='C')
        out=Path(temp)/'worker'
        cpp=Path(temp)/'main.cpp'
        cpp.write_text(code())
        src=decode.SRC
        lib=decode.LIB
        sp.run(['/usr/bin/g++','-std=c++17','-O3','-mcpu=native','-Wall','-Wextra','-Werror',
                '-I',D,'-I',src/'include','-I',src/'ggml/include',cpp,'-L',lib,'-Wl,-rpath,'+str(lib),
                '-lllama','-lllama-common','-lggml','-lggml-base','-lcrypto','-o',out],env=env,timeout=35,check=True)
        out.replace(EXE)
    b.write(B/'queue-worker.json',dict(metadata(),binary=b.sha(EXE)))
    print('Worker built',b.sha(EXE))
def plan(name):
    meta=b.read(B/'queue-worker.json')
    need(meta==dict(metadata(),binary=b.sha(EXE)),'probe identity')
    normal=decode.plan('preflight')['inputs']
    cfg=b.read(D/'queues.json')[name]
    names=cfg['labels']
    return dict(name=name,inputs=normal,metadata=meta,base=names[0],order=study.design(
        names,cfg.get('repeat',1),limit=cfg.get('limit')),window=cfg['window'],temperature=55,args=cfg['args'])
def options(label):
    placement,variant,n=label.split('/')
    hint={'normal':[], 'small':['/usr/bin/chrt','-o','-T','100000','0'],
          'brief':['/usr/bin/chrt','-o','-T','500000','0'],
          'lower':['/usr/bin/nice','-n','5']}
    if re.fullmatch(r'c(700|753|754|755|768|800|896|1023)',variant):
        prefix=['/usr/bin/uclampset','-M',variant[1:],'--']
    else:prefix=hint[variant]
    return placement,variant,n,prefix
def spec(label,p):
    placement,variant,n,prefix=options(label)
    s=binding.spec(placement+'/orig-t'+n+'-default',dict(p,fixed=False))
    s.update(label=label,prefix=prefix)
    s['command'][0]=EXE
    return s
def evaluate(job,s,p):
    x=json.loads(job['value'])
    tasks=x['tasks']
    placement,variant,n,prefix=options(s['label'])
    binding.verify(job['err'],s['command'][2:4],placement)
    rate=decode.evaluate(job,s,p)
    need(len(tasks)in (int(n),int(n)+1) and all(len(q)==9 and all(type(v)==int and v>=0 for v in q)
          for q in tasks),'unexpected worker count '+str(len(tasks))+' for '+n)
    # Verify the team independently from runtime affinity. Allow at most one
    # incidental helper below 0.1% of one CPU. Keep it in all the totals.
    incidental=[q for q in tasks if q[0]<rate['decode_s']*1e6]
    need(len(tasks)-len(incidental)==int(n),'worker accounting '+str(sorted(tasks)[:2]))
    run,wait,segments,migrations,voluntary,forced,clamps,slices,switches=zip(*tasks)
    need(set(clamps)=={int(variant[1:]) if variant[0]=='c'else 1024}and
         (variant not in ('small','brief')or set(slices)=={100000 if variant=='small'else 500000}),
         'hint readback')
    need(max(run)<=rate['decode_s']*1.02e9 and sum(run)>0 and sum(switches)>0
         and abs(sum(voluntary)+sum(forced)-sum(switches))<=len(tasks)*3,'counters')
    times=x['tokens']
    return dict(rate,auxiliary=len(incidental),auxiliary_ns=sum(q[0] for q in incidental),migrations=sum(migrations),involuntary=sum(forced),voluntary=sum(voluntary),
                switches=sum(switches),run_s=sum(run)/1e9,wait_s=sum(wait)/1e9,
                longest_s=max(wait)/1e9,wait_pct=100*sum(wait)/(sum(wait)+sum(run)),
                segments=sum(segments),slots_pct=100*sum(run)/1e9/int(n)/rate['decode_s'],
                over20=sum(t>20000000 for t in times),slow_s=sum(t for t in times if t>20000000)/1e9,
                clamp=clamps[0],slice=slices[0])
def validate(items,p):decode.validate(items,p)
if __name__=='__main__':
    if sys.argv[1:]==['--build']:build()
    else:study.cli()
