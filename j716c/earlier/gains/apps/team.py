"""Compare the original OpenMP and persistent ggml worker teams. No live model edits."""
from pathlib import Path
import sys,os,tempfile,subprocess as sp,hashlib
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.kai import measure as m
from gains.apps import decode
SRC=decode.SRC
LIB=decode.LIB
B=m.ROOT
EXE=B/'workers'
TAG='workers'
ATTACH='''
    const int threads=std::max(nt,ntp);
    auto params=ggml_threadpool_params_default(threads);
    const char* polls=std::getenv("LAB_POLL");
    need(polls && params.poll==50 && !params.strict_cpu,"options");
    if(!std::strcmp(polls,"0"))params.poll=0;
    else if(!std::strcmp(polls,"1"))params.poll=1;
    else need(!std::strcmp(polls,"50"),"waiting policy");
    auto tp=ggml_threadpool_new(&params);
    need(tp && params.n_threads==threads,"worker parameters");
    llama_attach_threadpool(ctx,tp,nullptr);
'''
DETACH='''
    llama_detach_threadpool(ctx);
    ggml_threadpool_free(tp);
'''
def code():
    before=m.decorate(m.TEMPLATE.read_text())
    init='    auto mem=llama_get_memory(ctx);'
    end='    llama_free(ctx);llama_model_free(model);llama_backend_free();'
    need(before.count(init)==1 and before.count(end)==1,'template')
    return before.replace(init,ATTACH+init).replace(end,DETACH+end)
def recipe():
    return dict(exe=b.sha(EXE),src=hashlib.sha256(code().encode()).hexdigest(),base=m.recipe())
def build():
    os.umask(0o077)
    decode.transfer.check()
    with tempfile.TemporaryDirectory(dir=B)as temp:
        cpp=Path(temp)/'run.cpp';cpp.write_text(code())
        out=Path(temp)/'run'
        args=['/usr/bin/g++','-std=c++17','-O3','-mcpu=native','-Wall','-Wextra','-Werror',
              '-I',m.D,'-I',SRC/'include','-I',SRC/'ggml/include',cpp,
              '-L',LIB,'-Wl,-rpath,'+str(LIB),'-lllama','-lllama-common','-lggml','-lggml-base',
              '-lggml-cpu','-ldl','-lcrypto','-o',out]
        sp.run(args,env=dict(PATH='/usr/bin',LANG='C',TMPDIR=temp,HOME=temp),check=True,timeout=25)
        out.replace(EXE)
    b.write(B/'workers.json',recipe())
    print('Persistent pool caller',b.sha(EXE))
def plan(name):
    cfg=b.read(D/'team.json')[name]
    names=cfg['labels']
    meta=recipe()
    need(meta==b.read(B/'workers.json'),'driver')
    modules=m.info([k.split('/',1)[1]for k in names])
    return dict(name=name,order=study.design(names,cfg.get('repeat',1),limit=cfg.get('limit')),
          base=names[0],args=cfg['args'],temperature=54,window=cfg['window'],fixed=False,modules=modules,caller=meta)
def spec(label,p):
    mode,name=label.split('/')
    need(mode in ('0','1','50','no')and name.split('-')[0]in ('clean','orig','team'),'choices')
    s=m.spec(name,p)
    if mode!='no':
        s['command'][0]=EXE
        s['env']['LAB_POLL']=mode
    s['label']=label
    return s
def evaluate(job,s,p):
    return m.evaluate(job,dict(s,label=s['label'].split('/',1)[1]),p)
def validate(items,p):decode.validate(items,p)
if __name__=='__main__':
    if sys.argv[1:]==['--build']:build()
    else:study.cli()
