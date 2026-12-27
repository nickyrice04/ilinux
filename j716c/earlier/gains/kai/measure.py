"""Only this fixed generated network, never the user's production service."""
from pathlib import Path
import os,sys,subprocess as sp,json,tempfile,math
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.kai import build
from gains.apps import decode
B=build.B
ROOT=build.KIT
EXEC=ROOT/'measure'
RECIPE=ROOT/'measure.json'
TEMPLATE=decode.D/'decode.cpp'
LIB=decode.LIB
def decorate(src):
    for before,after in [
        ('int llama_build_number();','#include "observe.h"\nint llama_build_number();'),
        ('    if(msg && std::strstr(msg,','    lab::note(msg);\n    if(msg && std::strstr(msg,'),
        ('    llama_log_set(capture,','    lab::Oracle oracle;\n    oracle.start();\n    llama_log_set(capture,'),
        ('tokens.add(&next,sizeof(next));','tokens.add(&next,sizeof(next));\n            oracle.check(logits,size,next);'),
        ('    std::printf("{\\"build\\":','    oracle.finish();\n    std::printf("{\\"build\\":')]:
        need(src.count(before)==1,'source anchor')
        src=src.replace(before,after)
    return src
def recipe():
    return dict(template=b.sha(TEMPLATE),header=b.sha(D/'observe.h'),manifest=decode.transfer.MANIFEST_PIN,
                original=b.sha(LIB/'libggml-cpu.so.0'),exe=b.sha(EXEC),compiler=b.sha('/usr/bin/g++'),
                runtime=b.sha('/usr/lib/libgomp.so.1'),ssl=b.sha('/usr/lib/libcrypto.so'))
def make():
    os.umask(0o077)
    decode.transfer.check()
    build.base()
    with tempfile.TemporaryDirectory(dir=ROOT)as temp:
        cpp=Path(temp)/'driver.cpp'
        cpp.write_text(decorate(TEMPLATE.read_text()))
        exe=Path(temp)/'driver'
        cmd=['/usr/bin/g++','-std=c++17','-O3','-mcpu=native','-Wall','-Wextra','-Werror',
                '-I',D,'-I',decode.SRC/'include','-I',decode.SRC/'ggml/include',cpp,
                '-L',LIB,'-Wl,-rpath,'+str(LIB),'-lllama','-lllama-common','-lggml','-lggml-base',
                '-lggml-cpu','-ldl','-lcrypto','-o',exe]
        env=dict(PATH='/usr/bin',LANG='C',HOME=temp,TMPDIR=temp)
        sp.run(cmd,check=True,timeout=40,env=env)
        exe.replace(EXEC)
    data=recipe()
    b.write(RECIPE,data)
    print('Built caller',data['exe'])
def module(tag):
    if tag=='orig':return LIB/'libggml-cpu.so.0'
    return build.cpu('sme' if tag=='off'else tag)
def info(labels):
    decode.transfer.check()
    need(b.read(RECIPE)==recipe(),'driver drift')
    tags=sorted({l.split('-')[0] for l in labels}-{'orig'})
    return dict(caller=recipe(),libraries={s:build.validate('sme'if s=='off'else s)['binary']for s in tags})
def spec(label,p):
    tag,work=label.split('-',1)
    need(tag in ('orig','clean','off','neon','sme','team'),'CPU variant')
    s=decode.spec(work,p)
    env=s['env']
    if tag!='orig':
        lib=module(tag)
        env['LD_LIBRARY_PATH']=str(lib.parent)
        need({x.name for x in lib.parent.iterdir()}=={'libggml-cpu.so.0','module.json'},'library scope')
    if tag=='off':env['GGML_KLEIDIAI_SME']='0'
    env['LAB_MODULE']=str(module(tag))
    if p.get('fixed'):env['LAB_PROOF_MODE']='f'
    s['label']=label
    s['command'][0]=EXEC
    return s
def parts(job,s,p):
    tag=s['label'].split('-')[0]
    witness,result=job['value'].splitlines()
    w=json.loads(witness)
    expected=tag in ('sme','off','clean','team')
    need(w['module'] is True and w['sme2']==int(expected) and w['warn']==0,'module check '+witness[:185])
    if tag in ('sme','off','neon'):
        need(w['packed']==1 and w['d3']==int(tag=='sme') and w['off']==int(tag!='sme')
             and ((w['q4']in (3,4)) if tag=='sme' else (w['q4']in(1,2))),'dispatch '+witness[:185])
    else:need(not any(w[x]for x in ('packed','d3','off','q4')),'control dispatch')
    d=decode.evaluate({**job,'value':result},s,p)
    return d,w
def evaluate(job,s,p):
    d,w=parts(job,s,p)
    args=p['args']
    positions=(args[1]+1)*args[2]if p['fixed']else 0
    need(w['positions']==positions and w['proof']==('f'if p['fixed']else '-'),'proof state')
    return {**d,'module':w,'positions':positions}
def validate(items,p):
    # Compare timing on matched inputs even when the score order diverges on some tokens.
    # Record the changed distribution and token checksums separately. Never call them lossless.
    need(len({i['stats']['check'][0]for i in items})==1,'initial prompts')
    if not p['fixed']:
        need(len({i['stats']['check'][1]for i in items})==1,'different generated tokens')
def plan(name):
    record=b.read(D/'measure.json')[name]
    labels=record['labels']
    order=study.design(labels,repeat=record.get('repeat',1),limit=record.get('limit'))
    return dict(name=name,order=order,base=labels[0],inputs=info(labels),temperature=54,
                args=record['args'],fixed=record.get('fixed',True),window=record['window'])
TAG='kleidi'
def oracles(which):
    r=b.read(D/'proof.json')[which]
    labels=r['labels']
    need(labels[0].startswith('orig-'),'primary control')
    p=dict(name=which,labels=labels,args=r['args'],inputs=info(labels))
    with b.session('teacher-'+which,p)as run:
        with tempfile.TemporaryDirectory(dir='/run/user/1000')as temp:
            path=Path(temp)/'compare'
            for i,label in enumerate(labels):
                s=spec(label,p)
                env=dict(s['env'],LAB_PROOF_MODE='r'if i else 'w',LAB_ORACLE=str(path))
                b.mode_ready(run,'H',3.8,54)
                job=b.run_job(run,study.execute(s),timeout=40,env=env)
                d,w=parts(job,s,p)
                need(w['proof']==env['LAB_PROOF_MODE']and 0<=w['same']<=w['positions']==
                    (p['args'][1]+1)*p['args'][2] and path.stat().st_size==w['positions']*128256*4,
                    'reference size')
                digest=b.sha(path)
                if not i:baseline=digest
                need(baseline==digest,'reference changed')
                b.line(run.log,event='proof',label=label,job=job,score=w,reference=digest,stats=d)
                print(label,w['q4'],'same',str(w['same'])+'/'+str(w['positions']),
                     'min cos',round(w['min_cos'],7),'worst L2 ratio',round(w['max_relative_l2'],7),flush=True)
                b.finish(run,job)
        need(info(labels)==p['inputs'],'module changed')
    return proof_report(run.folder)
def proof_report(folder):
    p,items,trace,receipt=b.load(folder)
    need(info(p['labels'])==p['inputs'],'module mismatch')
    base=None
    evidence=[]
    for i,(label,e)in enumerate(zip(p['labels'],items,strict=True)):
        s=spec(label,p)
        need(label==e['label']and e['event']=='proof'and e['job']['argv']==study.execute(s),'replay label')
        d,w=parts(e['job'],s,p)
        need(d==e['stats']and w==e['score']and w['proof']==('r'if i else 'w')and
             0<=w['same']<=w['positions']==(p['args'][1]+1)*p['args'][2] and
             abs(w['min_cos'])<=1.000001 and all(math.isfinite(w[k])and w[k]>=0
             for k in ('max_abs','max_relative_l2')),'proof checks')
        key=(d['check'][0],e['reference'])
        if i==0:
            base=key
            need(w['same']==w['positions'],'reference')
        need(base==key,'reference mismatch')
        evidence.append(dict(label=label,score=w,hashes=d['check'],sampled=d['logits']))
    return b.result(folder,dict(name=p['name'],results=evidence,receipt=receipt,reference=base[1]))
if __name__=='__main__':
    if sys.argv[1:]==['--build']:make()
    elif sys.argv[1:2]==['--prove']and len(sys.argv)==3:oracles(sys.argv[2])
    elif sys.argv[1:2]==['--proof-report']and len(sys.argv)==3:proof_report(sys.argv[2])
    else:study.cli()
