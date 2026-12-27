"""Hold the final CPU policy constant and vary only the private build of the program."""
import argparse,collections,hashlib,json,math,os,statistics as st,sys,time
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D.parent),str(D)]
from compiler.toolchain import root,digest
from compiler.variants import NAMES,SOURCES
from trial import need,lab,MODEL,c,capture,line,recover,metrics,sha
import match
PASSES=128
def inputs():
    folder=root()
    variants=json.loads((folder/'variants.json').read_bytes())
    for file,want in SOURCES.items():need(sha(file)==want,'source changed')
    need(sha(D/'fixedsort.c')==variants['sources']['fixedsort.c'],'test changed')
    for name,record in variants['outputs'].items():
        need(digest(folder/name)==record['sha256'],'compiler output changed')
    return variants
def args(build,task,n):
    folder=root()
    need(build in NAMES and (task,n) in match.ONE+match.MANY+match.STREAM+[('fixed',1)],'wrong command')
    if task=='fixed':return [str(folder/(build+'-fixedsort')),str(PASSES)]
    cmd=match.work(task,n)
    return [str(folder/(build+'-'+Path(cmd[0]).name)),*cmd[1:]]
def measurements(rows,r):
    task,n,tag=r['task'],r['workers'],r['build']
    job=r['job']
    a,b=job['begin'],job['end']
    d=[x for x in rows if a<=x['t']<=b]
    need(d and all(q['mode']=='H'for q in d) and job['argv']==args(tag,task,n),'mode or arguments changed')
    if task=='fixed':
        j=json.loads(job['value'])
        need(j['passes']==PASSES and j['count']==262144 and
             j['s']<=b-a and math.isclose(j['s']*j['rate'],PASSES*.262144,rel_tol=1e-6),'sort result')
        summary=metrics(rows,job,17)
        summary.update(rate=j['rate'],checksum=j['checksum'],work_s=j['s'])
    else:
        report=match.result(dict(job,argv=match.work(task,n)),task,n)
        summary=dict(s=b-a,C=max(x['C']for x in d),**report,**recover(rows,a,b))
    need(summary['restored_s'] is not None,'recovery')
    return summary

def execute(task,count,order):
    manifest=inputs()
    need(set(order)<=set(NAMES) and 1<=len(order)<=24,'unrecognized series')
    with capture('compilers-'+task+str(count)) as r:
        folder=r.folder
        line(r.log,event='compiler',programs=manifest,order=order,task=task,workers=count)
        r.limit=74
        checksum=None
        for tag in order:
            r.settle('H',5 if task!='stream' else 8,58)
            pos=max(0,len(r.obs)-46)
            job=r.run(args(tag,task,count),15)
            a,b=job['begin'],job['end']
            end=max(a+17,b+7) if task=='fixed' else b+(6 if task=='stream' else 2)
            r.wait(end-time.monotonic()+.2,lambda q:q['request']==q['applied']==2100)
            event=dict(event='result',task=task,workers=count,build=tag,job=job)
            m=measurements(r.obs[pos:],event)
            if task=='fixed':
                if checksum is None:checksum=m['checksum']
                need(checksum==m['checksum'],'sort checksum changed')
            line(r.log,**event,metrics=m)
            print(tag,*[f'{k}={v:.3f}'for k,v in m.items() if v is not None and
                         (k in ('s','J','equal_J','rate','C') or ' 'in k)],flush=True)
    report(folder)
def report(folder):
    first,plan,*other,last=list(map(json.loads,(folder/'events.jsonl').read_bytes().splitlines()))
    rows=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    after=json.loads((folder/'complete').read_bytes())
    need(all(first['service'][k]==after[k] for k in ('MainPID','NRestarts')) and
          last['event']=='restored' and first['original']==last['mode'] and last['level']==first['level'] and
          plan['event']=='compiler' and all(plan['programs']['sources'][f.name]==k for f,k in SOURCES.items()),
          'unverified session')
    need(all(q['panel']==rows[0]['panel'] and q['ac']==1 and q['C']<74 and
             not any(q['events'].get(k)for k in ('sensor-lost','hard','down'))for q in rows),'environment')
    results=[q for q in other if q['event']=='result']
    need(''.join(q['build']for q in results)==plan['order'],'wrong order')
    cases=[]
    groups=collections.defaultdict(list)
    for q in results:
        need(q['task']==plan['task'] and q['workers']==plan['workers'],'case mismatch')
        m=measurements(rows,q)
        need(q['metrics']==m,'measurement changed')
        groups[q['build']].append(m)
        cases.append(dict(code=q['build'],**m))
    if plan['task']=='fixed':need(len({v['checksum']for v in cases})==1,'checksum mismatch')
    summary={k:{p:st.median(s[p]for s in v if s[p] is not None) for p in v[0] if
                any(s[p] is not None for s in v)} for k,v in groups.items()}
    out=dict(order=plan['order'],metrics=summary,cases=cases,peak_C=max(q['C']for q in rows),
             sources={p:sha(folder/p) for p in ('events.jsonl','data.jsonl','complete')})
    (folder/'report.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('task',nargs='?')
    p.add_argument('order',nargs='?',default='GAC CAG ACG GCA'.replace(' ',''))
    p.add_argument('--threads',type=int,default=1)
    p.add_argument('--report',type=Path)
    a=p.parse_args()
    if a.report:report(a.report)
    else:execute(a.task,a.threads,a.order)
