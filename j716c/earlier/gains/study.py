"""Interleaved trials. Each case is one new process starting from the normal idle ceilings."""
from pathlib import Path
import collections,json,os,sys,time,math,statistics as st
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import benchkit as b
from benchkit import need

def square(n):
    """Williams design with the reverse rows added for an odd number of treatments."""
    need(2<=n<=10,'comparison size')
    seq=[(k+1)//2 if k%2 else -(k//2) for k in range(n)]
    order=[[(i+j)%n for j in seq] for i in range(n)]
    if n%2:order.extend(row[::-1] for row in order[:])
    return order

def design(names,repeat=1,*,limit=None):
    need(1<=repeat<=6 and len(names)==len(set(names)),'duplicate options')
    indices=square(len(names))*repeat
    return [[names[i]for i in row] for row in indices[:limit]]

def summary(items):
    groups=collections.defaultdict(list)
    for e in items:
        groups[e['label']].append(e['stats'])
    return {k:{key:st.median(vals)for key in v[0] if all(type(q[key]) in (float,int) and
                    math.isfinite(q[key]) for q in v) and (vals:=[q[key] for q in v])}
            for k,v in groups.items()}

def comparisons(items,base):
    by=collections.defaultdict(dict)
    for e in items:
        need(e['label']not in by[e['i']],'duplicate within block')
        by[e['i']][e['label']]=e['stats']
    names=list(by[0])
    need(all(set(row)==set(names)for row in by.values()),'incomplete block')
    return {name:{m:[100*(row[name][m]/row[base][m]-1)for row in by.values()]for m in ('s','J','equal_J')}
        for name in names if name!=base}

def execute(spec,*,quiet=True):
    label=spec['label']
    pre=spec.get('prefix',[])
    cmd=spec['command']
    if not quiet:print('Preparing',label,flush=True)
    return [str(v)for v in [*pre,*cmd]]

def facts(q,job,trace,spec,plan):
    need(job['argv']==execute(spec),'command differs')
    info=q.evaluate(job,spec,plan)
    need(isinstance(info,dict) and 'check'in info,'output check missing')
    start=job['begin'];stop=job['end']
    head=[v for v in trace if start-.5<=v['t']<=start]
    core=[v for v in trace if start<=v['t']<=stop]
    mode=spec.get('mode','H')
    need(head and b.settled(head[-1]) and head[-1]['mode']==mode and head[-1]['C']<plan['temperature']
         and start-head[-1]['t']<.25 and core and all(c['mode']==mode for c in core),'wrong baseline')
    if mode=='S':need(all(b.settled(v)for v in core),'stock release')
    stats=b.energy(trace,job,plan['window'])
    need(not set(stats)&set(info) and stats['charge_A']<.15,'battery or duplicate metric')
    span=[v for v in trace if start-3<=v['t']<start]
    need(len(span)>=25,'short baseline')
    return {**stats,'before_C':head[-1]['C'],'idle_busy':st.mean(v['busy']for v in span),
            'busy':st.mean(v['busy']for v in core),'fast':st.mean(v['groups'][2]for v in core),
            'raised_pct':100*st.mean(v['high'][0]>1992 for v in core),
            'above_2652_pct':100*st.mean(v['high'][0]>2652 for v in core),**info}

def launch(q,which):
    plan=q.plan(which)
    need(plan['name']==which and 7<=plan['window']<=165 and 42<=plan['temperature']<=61,
        'invalid measurement')
    switch=any(q.spec(tag,plan).get('mode','H')!='H' for order in plan['order']for tag in order)
    with b.session(q.TAG+'-'+which,plan,switch=switch)as r:
        for i,order in enumerate(plan['order']):
            for j,label in enumerate(order):
                spec=q.spec(label,plan)
                mode=spec.get('mode','H')
                b.mode_ready(r,mode,plan.get('baseline',4.2),plan['temperature'])
                offset=max(0,len(r.obs)-60)
                cmd=execute(spec)
                job=b.run_job(r,cmd,timeout=plan['window']-1,env=spec.get('env'),
                              cwd=spec.get('cwd'),allow_err=spec.get('allow_err',False))
                b.finish(r,job,plan['window'])
                info=facts(q,job,r.obs[offset:],spec,plan)
                b.line(r.log,event='job',i=i,j=j,label=label,job=job,stats=info)
                print(i,j,label,*(f"{k}={info[k]:.3f}"for k in
                        ('s','J','equal_J','peak_C','rate','cpu_s','p99_ms')if k in info),flush=True)
        need(plan==q.plan(which),'inputs changed')
    return report(q,r.folder)

def report(q,folder):
    plan,items,trace,receipt=b.load(folder)
    need(plan==q.plan(plan['name']),'experiment changed')
    expected=[(i,j,label)for i,row in enumerate(plan['order'])for j,label in enumerate(row)]
    for (i,j,label),e in zip(expected,items,strict=True):
        need(e['event']=='job' and (e['i'],e['j'],e['label'])==(i,j,label),'job order')
        spec=q.spec(label,plan)
        info=facts(q,e['job'],trace,spec,plan)
        need(info==e['stats'],'job replay')
    if hasattr(q,'validate'):q.validate(items,plan)
    else:need(len({b.compact(e['stats']['check'])for e in items})==1,'jobs disagree')
    final=dict(name=plan['name'],order=plan['order'],window=plan['window'],base=plan['base'],
               medians=summary(items),paired_pct=comparisons(items,plan['base']),
               cases=[dict(label=e['label'],i=e['i'],stats=e['stats'])for e in items],receipt=receipt)
    return b.result(folder,final)
def cli():
    q=sys.modules['__main__']
    if len(sys.argv)!=3:raise SystemExit('Use --run NAME or --report DIRECTORY')
    op,key=sys.argv[1:]
    if op=='--run':res=launch(q,key)
    elif op=='--report':res=report(q,key)
    else:raise SystemExit('Unknown command')
    for name,row in res['medians'].items():
        print(name,'median',*(f'{k} {row[k]:.3f}' for k in ('s','J','equal_J','peak_C','rate','cpu_s','p99_ms')if k in row))
