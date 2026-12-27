"""Test scheduler hints on the children alone and identify the last worker."""
from pathlib import Path
import collections,json,sys,statistics as st
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import benchkit as b
from benchkit import need
from cpu import probe
RANGES={'fast':list(range(12,18)), 'first':list(range(6)), 'second':list(range(6,12)),
        'wide':list(range(12,18))+list(range(12))}
def argv(lane,spec):
    cmd=probe.command(spec)
    if lane=='auto':return cmd
    if lane in RANGES:
        cpus=RANGES[lane]
        need(len(cpus)>=spec[2],'not enough CPUs')
        return cmd+['-c',','.join(str(x)for x in cpus[:spec[2]])]
    if lane in ('754','755','732','700','640','576','500','450','400','350','832','1024'):
        return ['/usr/bin/uclampset','-M',lane,'--',*cmd]
    if lane in ('prefer','boost'):
        return ['/usr/bin/uclampset','-m','760' if lane=='prefer' else '300','--',*cmd]
    if lane in ('batch','nice'):
        return (['/usr/bin/chrt','-b','0'] if lane=='batch' else ['/usr/bin/nice','-n','10'])+cmd
    raise ValueError(lane)
def design(kind):
    if kind=='pilot':
        yield from ((l,('H','fma',18,True,.63))for l in
               ['auto','755','754','700','576','450','wide','batch','nice','auto'])
        return
    if kind=='clusters':
        for i,order in enumerate([['first','fast','second'],['second','fast','first'],
                                  ['fast','second','first'],['first','second','fast']]):
            for j,(op,n) in enumerate([('freq',1),('fma',1),('fma_asm',1),('intmix',1),('fma',6),('intmix',6)][::1 if i%2==0 else -1]):
                for l in order[j%3:]+order[:j%3]:yield l,('H',op,n,True,.47)
        return
    if kind=='all':
        for i,order in enumerate([['wide','auto','754'],['754','auto','wide'],['auto','754','wide'],
                                  ['wide','754','auto'],['754','wide','auto'],['auto','wide','754']]):
            for j,op in enumerate(['freq','fma','fma_asm','intmix'][::1 if i%2==0 else -1]):
                for l in order[j%3:]+order[:j%3]:yield l,('H',op,18,True,1.5)
        return
    raise ValueError(kind)
def parse(job,lane,spec):
    need(job['argv']==argv(lane,spec),'wrong hint')
    v=probe.evaluate(dict(job,argv=probe.command(spec)),spec)
    if lane in RANGES:
        cpus=RANGES[lane][:spec[2]]
        *detail,_=map(json.loads,job['value'].splitlines())
        need(all(q['first']==q['last']==i and q['migrations']==0 for q,i in zip(detail,cpus,strict=True)),'affinity')
    return v
def report(p):
    plan,cases,trace,receipt=b.load(p)
    need(plan['inputs']==probe.setup(),'different binary')
    table=collections.defaultdict(list)
    for (lane,s),event in zip(design(plan['test']),cases,strict=True):
        need(event['lane']==lane and event['spec']==list(s),'unexpected order')
        job=event['job']
        v=parse(job,lane,s)
        need(event['row']==v,'recorded result')
        live=[q for q in trace if job['begin']<=q['t']<job['end']]
        need(live and all(q['mode']==s[0] for q in live),'CPU settings')
        table[f'{s[1]} {s[2]}T {lane}'].append(v)
    out={}
    for k,g in table.items():
        rr={key:st.median(row[key]for row in g)for key in g[0]if key not in ('groups','slow_group')}
        rr['per_worker_per_s']=st.median(row['migrations']/row['elapsed']/int(k.split(' ')[1][:-1])for row in g)
        rr['n']=len(g)
        groups={}
        for cluster in '012':
            samples=[v['groups'][cluster]for v in g]
            num=sum(x['n'] for x in samples)
            if num:groups[cluster]=dict(n=num,**{key:st.median(v for x in samples for v in x[key])
                                                 for key in ('rate','per_cycle','ghz')})
        out[k]=dict(**rr,clusters=groups)
    return b.result(p,dict(cases=out,receipt=receipt))
def run(kind):
    todo=list(design(kind))
    with b.session('scheduler-'+kind,dict(test=kind,inputs=probe.setup())) as r:
        for i,(lane,spec) in enumerate(todo):
            b.mode_ready(r,'H',1.6,56)
            job=b.run_job(r,argv(lane,spec),timeout=10)
            row=parse(job,lane,spec)
            b.line(r.log,event='hint',lane=lane,spec=spec,job=job,row=row)
            print(i+1,lane,spec[1:3],*(f'{k} {row[k]:.2f}'for k in
                ('speed','mean_GHz','ops_cycle','migrations','headroom')),flush=True)
            b.finish(r,job,tail=2)
    return report(r.folder)
if __name__=='__main__':
    if sys.argv[1:2]==['--run'] and len(sys.argv)==3:run(sys.argv[2])
    elif sys.argv[1:2]==['--report'] and len(sys.argv)==3:print(json.dumps(report(sys.argv[2]),indent=2))
    else:raise SystemExit('Use --run and a test name or --report on a local record.')
