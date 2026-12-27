"""Compare the sustained Mac worker with actual Linux user-mode cycle counts."""
from pathlib import Path
import sys,os,subprocess as sp,time,math,tempfile,re,json,statistics as st
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import ports
import mixed
TAG='clock'
BIN=b.D/'bin'
SRC=mixed.BASE/'pace.c'
VK=ports.build.VK
EXE=BIN/'clock'
REF=mixed.ROOT/'ordered/pace'
MET=b.D/'cpu/meter.h'
def loops(file):
    text=sp.check_output(['/usr/bin/objdump','-d',file],text=True)
    blocks=re.findall(r'^[a-f0-9]+ <block\.constprop\.[0-9]+>:\n((?:[^\n]+\n)+)',text,flags=re.M)
    need(len(blocks)==2,'inner blocks')
    out=[]
    for x in blocks:
        # Only the innermost vector loop stays in the same relative layout.
        # Literal-pool addresses and alignment padding elsewhere may change.
        rows=re.findall(r'^\s*([0-9a-f]+):\s+([a-f0-9]{8})\s+(\S+)[ \t]*(.*)$',x,re.M)
        bodies=[]
        for i,(address,opcode,mnemonic,operands) in enumerate(rows):
            if mnemonic!='b.ne':continue
            goal=int(operands.split()[0],16)
            body=[(op,ins)for addr,op,ins,_ in rows[:i+1]if goal<=int(addr,16)]
            if sum(ins=='mul'for op,ins in body)==2:bodies.append(body)
        chosen=min(bodies,key=len)
        need(len(chosen)==18,'missing dependency loop '+str(len(chosen)))
        out.append(''.join(op for op,ins in chosen))
    return sorted(out)
def sources():
    return dict(input=mixed.sources(),meter=b.sha(MET),compiler=b.sha('/usr/bin/gcc'))
def build():
    os.umask(0o077)
    data=SRC.read_text()
    edits=[
        ('#define SECOND ','#include <sched.h>\n#include "meter.h"\n#define SECOND '),
        ('    uint32_t result;\n} Worker;', '    uint32_t result;\n    struct trace x;\n    double begin,end;\n    int from,to;\n} Worker;'),
        ('    atomic_fetch_add(&ready_count,1);','    measure_setup(&w->x);\n    atomic_fetch_add(&ready_count,1);'),
        ('    until(atomic_load(&begin_ns));','    until(atomic_load(&begin_ns));\n    w->from=sched_getcpu();\n    measure_start(&w->x);\n    w->begin=monotonic()*1e-9;'),
        ('    w->result=digest;','    w->end=monotonic()*1e-9;\n    measure_stop(&w->x);\n    w->to=sched_getcpu();\n    w->x.checksum=digest;\n    w->result=digest;'),
        ('    if (dev) close_device(dev);','    for(unsigned c=0;c<ncpu;c++){\n        Worker *w=&workers[c];\n        print_trace(&w->x,w->begin,w->end,w->from,w->to,atomic_load(&w->blocks));\n    }\n    if (dev) close_device(dev);')]
    for a,z in edits:
        need(data.count(a)==1,a)
        data=data.replace(a,z)
    with tempfile.TemporaryDirectory(dir=BIN)as temp:
        p=Path(temp)/'clock.c'
        p.write_text(data)
        exe=Path(temp)/'clock'
        sp.run(['/usr/bin/gcc','-std=c11','-O3','-Wall','-Wextra','-Werror','-pthread','-fno-loop-interchange',
                '-I',VK,'-I',VK/'include','-I',mixed.BASE,'-I',MET.parent,p,'-lvulkan','-o',exe],
                check=True,timeout=25)
        old,new=loops(REF),loops(exe)
        need(old==new,'different worker code')
        meta=dict(sources=sources(),loops=old,executable=b.sha(exe))
        exe.replace(EXE)
        b.write(BIN/'clock.json',meta)
        print('Worker matches',b.sha(EXE))
def plan(name):
    r=b.read(D/'clock.json')[name]
    meta=b.read(BIN/'clock.json')
    need(meta['sources']==sources()and meta['executable']==b.sha(EXE),'diagnostic')
    return dict(name=name,base=r['labels'][0],order=study.design(r['labels'],r.get('repeat',1),limit=r.get('limit')),
                window=r['seconds']+15,temperature=55,inputs=meta,chains=r['chains'],workers=1,seconds=r['seconds'])
def spec(label,p):
    need(label in ('reference','observe','prefer','regular','fast','local','short','stock'),'test')
    prefix={'prefer':['/usr/bin/uclampset','-m','760','--'],'regular':['/usr/bin/taskset','-c','0-11'],
            'fast':['/usr/bin/taskset','-c','12-17'],'local':['/usr/bin/uclampset','-M','754','--'],
            'short':['/usr/bin/chrt','-o','-T','200000','0']}.get(label,[])
    return dict(label=label,mode='S'if label=='stock'else'H',prefix=prefix,
                command=[REF if label=='reference'else EXE,p['seconds'],1,'default',p['chains']])
def evaluate(job,s,p):
    data=job['value'].splitlines()
    if s['label']=='reference':return ports.assess(job,p)
    row=json.loads(data.pop(-2))
    info=ports.assess(dict(job,value='\n'.join(data)),p)
    elapsed=row['end']-row['start']
    ghz=row['cycles']/row['ns']
    done=row['iterations']
    need(row['trace']==1 and row['enabled']==row['running']>0 and row['instructions']>row['cycles'] and
         0<=row['migrations'] and row['cs']>=0 and .2<ghz<4.7 and
         row['ns']<=elapsed*1.01e9 and job['begin']<=row['start']<row['end']<=job['end'] and
         abs(p['seconds']-elapsed)<.10 and 0<=done-info['blocks']<=2,'worker')
    return dict(**info,GHz=ghz,on_cpu=row['ns']/(elapsed*1e9),migrations=row['migrations'],
        cycles_block=row['cycles']/done,instructions_block=row['instructions']/done,
        blocks_user_GHz=done*1e9/row['cycles'],switches=row['cs'])
if __name__=='__main__':
    if sys.argv[1:]==['--build']:build()
    else:study.cli()
