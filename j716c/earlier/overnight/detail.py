"""Additional qualification jobs for the same monitored AC session."""
import json, os, re, signal, statistics as st, sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from experiments import g,need,RAW,LOG,linux,windows,save,panel,digest
from measure import Session,interrupted
from pairs import BACKEND,PREFIX,Clocked

def pauses(s):
    s.cool(threshold=60,minimum=8)
    s.job('quiet',[LOG/'pause',linux.fixture_path()],timeout=170,tail=6)
    head,*pairs,end=windows.read(s.root/'quiet.out')
    need(head['event']=='setup' and head['positions']==64 and head['offloaded']==17 and
         len(head['selected'])==2 and len(pairs)==32 and end==dict(event='complete',pairs=32,ids=128),'pause completion')
    groups={t:[] for t in [0,250,1000,5000]}
    prev=0
    for i,p in enumerate(pairs):
        b=i//4
        j=(3-i%4 if b>=4 else i%4)
        t=(0,250,1000,5000)[((b if b<4 else 7-b)+(0,1,3,2)[j])%4]
        need(p['event']=='pair' and (p['block'],p['gap'])==(b,t),'pause order')
        need(p['prior_end']==prev if i%4 else p['prior_end']>prev+7_000_000_000,'prior endpoint')
        a,c=p['a'],p['b']
        prev=c['end']
        span=(a['start']-p['prior_end'])/1e6
        need(t-.5<=span<=t+500 and 0<=c['start']-a['end']<=20_000_000,'pause gap drift')
        row=dict(gap=span,storage_bytes=0)
        for k,d in [('first',a),('repeat',c)]:
            need(d['start']<=d['eval_return']<=d['sync_return']<=d['first']<d['end']<d['start']+5e9 and d['reads']>=0,'timestamps')
            row[k]=(d['first']-d['start'])/1e6
            row[k+'_eval']=(d['eval_return']-d['start'])/1e6
            row[k+'_sync']=(d['sync_return']-d['eval_return'])/1e6
            row['storage_bytes']+=d['reads']
        row['difference']=row['first']-row['repeat']
        groups[t].append(row)
    medians={k:{key:st.median(v[key] for v in rows) for key in rows[0]} for k,rows in groups.items()}
    data={'medians':medians,'storage_bytes':sum(r['storage_bytes'] for rows in groups.values() for r in rows),
          'ids':128,'rows':groups}
    print(json.dumps(medians))
    return data

def trace(s):
    from prefix.report import read_run,metrics
    lib=LOG/'vk/trace'/BACKEND
    s.expected_lib=lib
    answer={}
    for name in ['reuse','whole']:
        s.cool(threshold=60,minimum=6)
        env={k:v for k,v in os.environ.items() if not k.startswith(('GGML_', 'LLAMA_', 'LD_'))}
        env.update(LD_LIBRARY_PATH=str(lib.parent)+':'+os.environ['LLAMA_LIB'])
        s.job(name,[PREFIX,linux.fixture_path(),name,'4','--gate'],gate=True,tail=6,timeout=60,env=env)
        with (s.root/(name+'.out')).open() as f:ready,jobs=read_run(f)
        need(ready['backend']=='Vulkan' and ready['mode']==name and ready['groups']==4,'wrong job')
        line,=[line for line in (s.root/(name+'.err')).read_text().splitlines() if line.startswith('LAB ')]
        result=json.loads(line[4:])
        need(result['waits']>0 and result['submits']>0 and result['dispatch']>0,'empty counters')
        print(name,result,flush=True)
        answer[name]=dict(timing=metrics(jobs),counts=result)
    return answer

def smoke(s):
    from codecs_test import encoding
    encoding(s,smoke=True)
    checked=[e for e in windows.read(s.root/'events.jsonl') if e['event']=='quality']
    need(len(checked)==2,'did not score both encoders')
    return dict(scores=checked)

def run(case,label):
    dest=RAW/(label+'-'+case)
    before,_=linux.ready(150)
    os.environ.update(MESA_SHADER_CACHE_DISABLE='true',XDG_CACHE_HOME=str(dest/'cache'),TMPDIR=str(dest))
    meter=[sys.executable,'-I','-B',g.MATCH/'linux_meter.py','--count','0','--interval-ms','250']
    with interrupted(),Clocked(dest,meter,deadline=time.time()+1020,interval_ms=250) as s:
        s.mark('env',**before)
        s.mark('plan',name=case)
        s.wait(5)
        data=SCENARIOS[case](s)
        s.wait(4)
        after=linux.qualify()
        need(after==before,'system changed during run')
        s.mark('env',**after)
    jobs=windows.report(dest)
    conditions=panel(dest)
    data.update(conditions=conditions,jobs=jobs)
    print('Checked',len(jobs),'windows',conditions)
    save(dest,data)

SCENARIOS={'pause':pauses,'trace':trace,'encoder-short':smoke}
from development import compare as compile_four
SCENARIOS['development']=compile_four
from media import smoke as nv12
SCENARIOS['encoder-nv12']=nv12
from media import sweep
SCENARIOS['encoder-sweep']=sweep
from batch.client import compare as client_compare
SCENARIOS['client']=client_compare
from batch.short import small as short_prefix
SCENARIOS['short-prefix']=short_prefix
from batch.micro import screen as micro
SCENARIOS.update(micro=micro, micro1024=lambda s:micro(s,1024), micro2048=lambda s:micro(s,2048))
from cadence.study import run as cadence
SCENARIOS.update({'cadence-'+k:(lambda s,k=k:cadence(s,k)) for k in ('idle','loaded','extra')})
from queue_trials import run as queue_check
SCENARIOS.update({'queue-smoke':lambda s:queue_check(s,1,True),
                  'queue-mixed':lambda s:queue_check(s,1),'queue-gpu':lambda s:queue_check(s,0)})
def launch(case,label):
    need(case in SCENARIOS and re.fullmatch('[a-z0-9-]{1,40}',label) and not (RAW/(label+'-'+case)).exists(),'need fresh name')
    with g.lock(),(LOG/f'{label}-{case}.trace').open('x') as trace:
        g.run([sys.executable,'-I','-B',__file__,'_worker',case,label],trace)
if __name__=='__main__':
    os.umask(0o077)
    def stop(*args):raise SystemExit(143)
    for sig in (signal.SIGTERM,signal.SIGHUP):signal.signal(sig,stop)
    if sys.argv[1]=='_worker':
        with linux.exclusive():run(*sys.argv[2:])
    else:launch(*sys.argv[1:])
