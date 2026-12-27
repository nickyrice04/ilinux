"""Cross-check split per-worker counts against an unmodified short control."""
from pathlib import Path
import sys,statistics as st,json,time,math,collections
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import benchkit as b
from benchkit import need
from cpu import pmubuild as build
BIN=b.D/'bin/counter'
SCALE=dict(freq=32,fma=192,fma_asm=192,intmix=48)
COUNT=dict(freq=35,fma=27,fma_asm=26,intmix=35)
def setup():
    meta=b.read(b.D/'bin/counter.json')
    need(meta['original_binary']==b.sha(build.REFERENCE)==build.ORIG_EXE and
        meta['original_source']==b.sha(build.SOURCE)==build.ORIG_SRC and meta['executable']==b.sha(BIN)
        and meta['builder']==b.sha(D/'pmubuild.py') and meta['header']==b.sha(D/'meter.h'),'input changed')
    need(all(k in meta['identical'] and meta['original'][k]['instructions']==COUNT[k]for k in COUNT),'loop bytes')
    return {k:meta[k]for k in ('executable','original_binary','original_source','builder','header')}
def schedule(kind):
    if kind=='pilot':
        return [('H',op,n,True,.35)for op,n in [('freq',1),('freq',18),('fma',18),('intmix',18),('fma_asm',18)]]
    if kind=='control':
        return [('H',op,n,instrument,.35) for i in range(6) for op,n in
                [('fma',18),('fma',1),('intmix',18)][::1 if i%2==0 else -1]
                for instrument in ([True,False] if i%2==0 else [False,True])]
    if kind=='modes':
        return [(mode,op,n,True,.35)for i,order in enumerate(('SHF','FHS','HFS','SFH','FSH','HSF'))
                for j,(op,n) in enumerate([('freq',18),('fma',18),('fma_asm',18),('intmix',18),
                    ('fma',6),('fma',12)][::1 if i%2==0 else -1]) for mode in order[j%3:]+order[:j%3]]
    if kind=='long':
        return [(mode,op,18,True,2.)for order in ('HF','FH','FH','HF')
                for op in ('freq','fma','intmix')for mode in order]
    raise ValueError(kind)
def command(spec):
    mode,kernel,n,measure,length=spec
    return list(map(str,[BIN if measure else build.REFERENCE,kernel,'-t',n,'-s',length,'-r',1]))
def evaluate(job,spec):
    mode,key,n,measure,length=spec
    need(job['argv']==command(spec) and job['end']>job['begin'],'command')
    *trace,rate=map(json.loads,job['value'].splitlines())
    need(rate['kernel']==key and rate['threads']==n and rate['qos']=='none' and rate['reps']==1
         and rate['aggregate_median']>0 and len(trace)==(n if measure else 0),'benchmark')
    v=dict(speed=rate['aggregate_median'],sum_speed=n*rate['per_thread_median'])
    if not measure:return v
    it=trace[0]['iterations']
    need(it>0 and len(set(q['checksum']for q in trace))==1,'checksums')
    start=min(x['start']for x in trace)
    end=max(x['end']for x in trace)
    slow=max(trace,key=lambda x:x['end'])
    unit=it*SCALE[key]
    for q in trace:
        need(job['begin']<q['start']<q['end']<job['end'] and q['iterations']==it and
             q['enabled']==q['running']>0 and q['cycles']>0 and q['ns']>0 and q['cs']>=0 and
             q['migrations']>=0 and 0<=q['first']<18 and 0<=q['last']<18,'worker coverage')
        need(.998<q['instructions']/(COUNT[key]*it)<1.002,'instruction calibration')
        need(.25<q['cycles']/q['ns']<4.8,'cycle range')
        if key=='freq':need(.93<unit/q['cycles']<1.01,'add chain mismatch')
    need(abs(n*unit*1e-9/(end-start)-v['speed'])<.001,'rate arithmetic')
    cycles=sum(x['cycles']for x in trace)
    ns=sum(x['ns']for x in trace)
    ss=sum(unit*1e-9/(x['end']-x['start'])for x in trace)
    need(abs(ss-v['sum_speed'])<.001*n,'individual speed')
    slowrate=unit/slow['cycles']
    observed=slow['cycles']/slow['ns']
    useful=slow['ns']*1e-9/(end-start)
    need(abs(n*slowrate*observed*useful-v['speed'])<.001,'last worker factorization')
    groups={}
    for cluster in range(3):
        clean=[q for q in trace if q['first']//6==q['last']//6==cluster and q['migrations']==0]
        groups[str(cluster)]=dict(n=len(clean),per_cycle=[unit/x['cycles']for x in clean],
            ghz=[x['cycles']/x['ns']for x in clean],rate=[unit*1e-9/(x['end']-x['start'])for x in clean])
    return dict(**v,groups=groups,elapsed=end-start,calibration=start-job['begin'],
                mean_GHz=cycles/ns,ops_cycle=unit*n/cycles,active_share=ns*1e-9/(n*(end-start)),
                headroom=ss/v['speed']-1,start_gap_ms=1000*(max(x['start']for x in trace)-start),
                migrations=sum(q['migrations']for q in trace),slow_group=slow['last']//6,
                slow_GHz=observed,slow_ops_cycle=slowrate,slow_running_share=useful,
                count_ratio=st.mean(q['instructions']/(COUNT[key]*it) for q in trace))
def report(p):
    plan,items,trace,receipt=b.load(p)
    need(plan['inputs']==setup(),'source')
    table=collections.defaultdict(list)
    for spec,event in zip(schedule(plan['kind']),items,strict=True):
        mode,k,n,m,length=spec
        job=event['job']
        need(list(spec)==event['spec'] and event['event']=='sample','case')
        row=evaluate(job,spec)
        need(row==event['row'],'changed measurement')
        raw=[q for q in trace if job['begin']<=q['t']<=job['end']]
        need(raw and all(q['mode']==mode and (mode!='S' or b.settled(q)) for q in raw),'wrong selection')
        table[f'{mode} {k} {n}T'+('' if m else ' reference')].append(row)
    out={}
    for k,g in table.items():
        med={a:st.median(x[a]for x in g)for a in g[0]if a not in ('groups','slow_group')}
        if 'groups' in g[0]:
            clean={}
            for cluster in '012':
                cells=[x['groups'][cluster] for x in g]
                count=sum(y['n']for y in cells)
                if not count:continue
                clean[cluster]=dict(n=count,**{key:st.median(w for y in cells for w in y[key])for key in ('ghz','per_cycle','rate')})
            med['clusters']=clean
            med['last_cluster']=[sum(x['slow_group']==i for x in g)for i in range(3)]
        out[k]=dict(n=len(g),**med)
    return b.result(p,dict(cases=out,receipt=receipt))
def run(kind):
    tests=schedule(kind)
    with b.session('pmu-'+kind,dict(kind=kind,inputs=setup()),switch=any(x[0]!='H'for x in tests)) as r:
        folder=r.folder
        for i,s in enumerate(tests):
            b.mode_ready(r,s[0],1.85,56)
            j=b.run_job(r,command(s),timeout=10)
            row=evaluate(j,s)
            b.line(r.log,event='sample',spec=s,job=j,row=row)
            print(i+1,s[:4],*(f"{k}={row[k]:.4f}" for k in ('speed','mean_GHz','ops_cycle','headroom')if k in row),flush=True)
            b.finish(r,j,tail=1.95)
    return report(folder)
if __name__=='__main__':
    if sys.argv[1:2]==['--run'] and len(sys.argv)==3:run(sys.argv[2])
    elif sys.argv[1:2]==['--report'] and len(sys.argv)==3:print(json.dumps(report(sys.argv[2]),indent=2))
    else:raise SystemExit('Use --run with a measurement name or --report with an existing folder.')
