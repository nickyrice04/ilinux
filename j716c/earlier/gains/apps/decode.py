"""Controlled inference on the local 1B synthetic GGUF. No user prompts or models."""
from pathlib import Path
import sys,subprocess as sp,json,re,statistics as st,math,tempfile,os
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.schedule.wait import env_for
import transfer
TAG='decode'
B=b.D/'bin'
ROOT=transfer.ROOT
LIB=ROOT/'out/bin'
SRC=ROOT/'llama.cpp'
EXEC=B/'decode'
def build():
    os.umask(0o077)
    transfer.check()
    cpp=D/'decode.cpp'
    with tempfile.TemporaryDirectory(dir=B)as temp:
        env=dict(PATH='/usr/bin',HOME=temp,TMPDIR=temp,LANG='C')
        out=Path(temp)/'decoder'
        sp.run(['/usr/bin/g++','-std=c++17','-O3','-mcpu=native','-Wall','-Wextra','-Werror',
                '-I',SRC/'include','-I',SRC/'ggml/include',cpp,'-L',LIB,'-Wl,-rpath,'+str(LIB),
                '-lllama','-lllama-common','-lggml','-lggml-base','-lcrypto','-o',out],env=env,timeout=35,check=True)
        out.replace(EXEC)
    data=dict(source=b.sha(cpp),executable=b.sha(EXEC),manifest=transfer.MANIFEST_PIN,compiler=b.sha('/usr/bin/g++'),
              runtime=b.sha('/usr/lib/libgomp.so.1'),libraries=b.sha('/usr/lib/libcrypto.so'))
    b.write(B/'decode.json',data)
    print('Build',data['executable'])
def spec(label,p):
    parts=label.split('-')
    tn,*nn=parts[0].split('b')
    nt=int(tn.removeprefix('t'))
    batch=int(nn[0])if nn else nt
    need(nt in range(1,19) and batch in range(1,19) and len(parts)in (2,3),'settings')
    env=dict(HOME=str(B/'ai-home'),MESA_SHADER_CACHE_DISABLE='true',LANG='C',PATH='/usr/bin',**env_for('gcc',parts[1]))
    mask=parts[2]if len(parts)==3 else 'base'
    prefix={'base':[],'local':['/usr/bin/uclampset','-M','754','--'],
            'twelve':['/usr/bin/taskset','-c','0-11'],'fast':['/usr/bin/taskset','-c','12-17'],
            'spread':['/usr/bin/taskset','-c',','.join(map(str,transfer.bandwidth.CORES[:nt]))]}[mask]
    return dict(label=label,command=[EXEC,transfer.FIXTURE,nt,batch,*p['args']],env=env,prefix=prefix)
def evaluate(job,s,p):
    x=json.loads(job['value'])
    need(x['build']==10280 and x['commit']=='61881b1f7'and [x[key]for key in
         ('threads','batch_threads','prompt','steps','reps')]==s['command'][2:] and
         all(re.fullmatch('[a-f0-9]{64}',x[k]) for k in ('input','output','logits')),'decoder result')
    pp,gen,r=p['args']
    first=x['first'];ns=x['tokens']
    need(len(first)==r and len(ns)==gen*r and min(ns)>0 and min(first)>0 and
         max(x['cpu']/18,x['setup']+sum(first)+sum(ns))<=x['elapsed']<=(job['end']-job['begin'])*1e9,
         'decoder timing')
    return dict(check=[x['input'],x['output']],logits=x['logits'],cpu_s=x['cpu']/1e9,
                rate=len(ns)*1e9/sum(ns),first_ms=st.median(first)/1e6,prompt_rate=(pp*r)*1e9/sum(first),
                decode_s=sum(ns)/1e9,setup_s=x['setup']/1e9,p50_ms=st.median(ns)/1e6,
                p99_ms=sorted(ns)[math.ceil(.99*len(ns))-1]/1e6)
def validate(items,p):
    need(len({tuple(i['stats']['check'])for i in items})==1,'different greedy continuation')
    groups={}
    for i in items:
        n=i['job']['argv'][-5:-3]
        key=tuple(n)
        logits=i['stats']['logits']
        need(groups.setdefault(key,logits)==logits,'different logits at same worker count')
def plan(name):
    meta=b.read(B/'decode.json')
    need(meta['source']==b.sha(D/'decode.cpp') and meta['executable']==b.sha(EXEC)
        and meta['manifest']==transfer.MANIFEST_PIN and meta['runtime']==b.sha('/usr/lib/libgomp.so.1')
        and meta['libraries']==b.sha('/usr/lib/libcrypto.so'),'program')
    # This verifies the synthetic weights and the actual shared objects before and after each series.
    transfer.check()
    record=b.read(D/'decode.json')[name]
    order=study.design(record['labels'],repeat=record.get('repeat',1),limit=record.get('limit'))
    return dict(name=name,order=order,base=record['labels'][0],inputs=meta,temperature=55,
                args=record['args'],window=record['window'])
if __name__=='__main__':
    if sys.argv[1:]==['--build']:build()
    else:study.cli()
