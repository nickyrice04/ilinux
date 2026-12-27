"""Test waiting behavior only in the deterministic children. No desktop changes."""
from pathlib import Path
import statistics as st,sys,json,math,re
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
TAG='wait'
BIN=b.D/'bin'
KEYS=('count','frames','cadence','serial','loops')
SETTINGS={'default':{},'passive':{'OMP_WAIT_POLICY':'PASSIVE'},
          'none':{'KMP_BLOCKTIME':'0'},'one':{'KMP_BLOCKTIME':'1'},
          'two':{'KMP_BLOCKTIME':'2'},'ten':{'KMP_BLOCKTIME':'10'}}
def env_for(runtime,variant):
    need(runtime in ('gcc','llvm'),'runtime')
    ext=variant.split('+')
    env={}
    for item in ext:
        if item in SETTINGS:
            need(runtime=='llvm' or item in ('default','passive'),'KMP only for LLVM')
            env.update(SETTINGS[item])
        elif re.fullmatch(r'g(?:0|100|500|1000|2000|3000|5000|10000|20000|50000|100000)',item):
            need(runtime=='gcc','GOMP only for GCC')
            env['GOMP_SPINCOUNT']=item[1:]
        elif re.fullmatch(r'u(?:20|50|100|200|300|500)',item):
            need(runtime=='llvm','KMP only for LLVM')
            env['KMP_BLOCKTIME']=item[1:]+'us'
        elif item=='bind':
            env.update(OMP_PLACES='cores',OMP_PROC_BIND='close')
        elif re.fullmatch(r't(?:1|2|4|6|9|12|15|16|17|18)',item):
            env['OMP_NUM_THREADS']=item[1:]
        else:raise ValueError(item)
    return env
def spec(label,p):
    runtime,variant=label.split('-')
    prefix=[]
    if variant.endswith('+local'):
        prefix=['/usr/bin/uclampset','-M','754','--']
        variant=variant.removesuffix('+local')
    env=env_for(runtime,variant)
    return dict(label=label,command=[BIN/('phases-'+runtime),*p['args']],
                env=dict(HOME='/nonexistent',LANG='C',PATH='/usr/bin',**env),prefix=prefix)
def percentile(xs,p):
    return sorted(xs)[math.ceil(p*len(xs))-1]
def evaluate(job,s,p):
    data=json.loads(job['value'])
    need([data[k] for k in KEYS]==p['args'] and re.fullmatch('[0-9a-f]{16}',data['digest'])
         and int(data['digest'],16)!=0 and data['threads']==int(s['env'].get('OMP_NUM_THREADS','18')),
         'step result')
    n=data['frames']
    hz=data['cadence']
    times=data['times']
    need(len(times)==n and data['total_ns']==data['setup_ns']+data['work_ns']
         and times[-1][1]<=data['work_ns']<data['total_ns']<=(job['end']-job['begin'])*1e9
         and 0<data['cpu_ns']<=data['total_ns']*18.1,'timeline')
    prev=0
    response=[]
    kernels=[]
    jitter=[]
    late=0
    for i,(start,end) in enumerate(times):
        target=i*10**9//hz if hz else start
        need(max(target,prev)<=start<end,'step order')
        if hz and end>(i+1)*10**9//hz:late+=1
        response.append((end-target)/1e6)
        kernels.append((end-start)/1e6)
        jitter.append((start-target)/1e6)
        prev=end
    return dict(check=data['digest'],rate=n*1e9/data['work_ns'],cpu_s=data['cpu_ns']/1e9,
                threads=data['threads'],work_s=data['work_ns']/1e9,setup_ms=data['setup_ns']/1e6,
                p50_ms=st.median(response),p95_ms=percentile(response,.95),p99_ms=percentile(response,.99),
                worst_ms=max(response),wait99_ms=percentile(jitter,.99),mean_ms=st.mean(kernels),
                kernel99_ms=percentile(kernels,.99),late=late)
def plan(name):
    meta=b.read(BIN/'phases.json')
    need(meta['source']==b.sha(D/'phases.c') and all(
        meta[tag]['executable']==b.sha(BIN/('phases-'+tag)) and
        meta[tag]['runtime']==b.sha(meta[tag]['library'])for tag in ('gcc','llvm')),
        'program changed')
    r=b.read(D/'cases.json')[name]
    args=r['args']
    need(len(args)==len(KEYS) and all(isinstance(x,int) for x in args),'params')
    return dict(name=name,order=study.design(r['labels'],r.get('repeat',1),limit=r.get('limit')),
                window=r['window'],temperature=r.get('temperature',55),args=args,base=r['labels'][0],
                inputs=meta)
if __name__=='__main__':study.cli()
