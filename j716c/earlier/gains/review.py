"""Recompute finished measurements and verify safety traces. No workloads or policy changes."""
from pathlib import Path
import argparse,json,sys,subprocess as sp,os,collections,re,math
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import benchkit as b
import scaling
from benchkit import need
SCRIPTS={'pmu':'cpu/probe','scheduler':'cpu/scheduler','engine':'apps/engine','apps':'apps/desk',
         'compute':'cpu/finite','decode':'apps/decode','binding':'apps/binding','workers':'apps/team','latency':'apps/queues','reply':'schedule/reply','desktop':'schedule/desktop',
         'wait':'schedule/wait','share':'schedule/competition','port':'graphics/ports','portfixed':'graphics/finite',
         'pages':'graphics/pages','pipeline':'graphics/pipeline','translated':'graphics/hybrid','candidate':'graphics/release','surface':'graphics/surface','build':'build/compile','project':'build/usable',
         'clock':'graphics/workclock','kleidi':'kai/measure','teacher':'kai/measure'}
BUILD={'make','compile','guestcompile','translator','weight'}
def verify(folder, observations):
    tag=folder.name.split('-')[0]
    code=folder/'report.json'
    plan,items,trace,meta=b.load(folder)
    spec=dict(checked=True,program=tag,raw=meta['files'],peak=max(max(t['C'],t['temp'])for t in trace),
              fan=meta['fan'],max_high=max(max(x['high'])for x in trace),samples=len(trace),
              idle_at_finish=b.settled(trace[-1]),length_s=trace[-1]['t']-trace[0]['t'],jobs=0)
    need(spec['peak']<73 and spec['max_high']<=3696 and spec['idle_at_finish'],'guard')
    with (folder/'events.jsonl').open() as stream:
        settings=json.loads(next(stream))['settings']
    observations['spans'].append(dict(first=trace[0]['t'],last=trace[-1]['t'],
                               panel=trace[0]['panel'],services=settings['services']))
    observations['jobs'].extend(scaling.sample_jobs(items,trace))
    if not code.exists():
        need(tag in BUILD,'completed run lacks verified output '+folder.name)
        if tag in ('make','compile','guestcompile','translator'):
            base=D/'bin'/dict(make='kai',translator='translator').get(tag,'direct')
            if tag=='translator':
                sys.path.insert(0,str(D.parent))
                from gains.graphics import nextbox
                manifest=nextbox.check_build()
                out=base/manifest['build']
                need(manifest['events']==folder.name and plan['inputs']==manifest['inputs']
                     and plan['commands']==[nextbox.command(out,x)for x in nextbox.STAGES],
                     'translator manifest')
            elif tag=='make':
                manifest=b.read(base/plan['tag']/'module.json')
                out=base/manifest['build']
                need(manifest['observations']==folder.name and
                     b.sha(base/plan['tag']/'libggml-cpu.so.0')==manifest['binary'],'CPU library')
            else:
                location=base/('guest'if tag=='guestcompile'else'local')
                manifest=b.read(location/'manifest.json')
                out=base/manifest['build']
                need(manifest['events']==folder.name and
                     all(b.sha(location/k)==s for k,s in manifest['files'].items()),'graphics library')
            for name,e in zip(('configure','compile'),items,strict=True):
                facts=json.loads(e['job']['value'])
                need(e['event']=='stage'and e.get('stage',e.get('name'))==name and
                     facts.get('stage',facts.get('phase'))==name and
                     facts.get('log',facts.get('sha'))==b.sha(out/(name+('.txt'if tag=='make'else'.log'))),
                     'build input')
        return spec
    need(tag in SCRIPTS,'unknown tag '+tag)
    script=D/(SCRIPTS[tag]+'.py')
    args=['/usr/bin/python3','-I','-B',script,'--proof-report'if tag=='teacher'else'--report',folder]
    original=b.sha(code)
    result=sp.run(args,stdout=sp.DEVNULL,stderr=sp.PIPE,stdin=sp.DEVNULL,timeout=40)
    need(result.returncode==0 and b.sha(code)==original,folder.name+' '+result.stderr.decode()[-460:])
    payload=b.read(code)
    cases=payload.get('cases',payload.get('results',[]))
    if isinstance(cases,dict):
        need(tag in ('pmu','scheduler')and all('job'in e for e in items),'grouped diagnostics')
        qty=sum(g['n']for g in cases.values())if tag=='pmu'else len(items)
    else:qty=len(cases)
    need(qty>0 and qty==len(items),'measurement count '+folder.name+' '+str((qty,len(items))))
    spec.update(report=original,jobs=qty,method=str(script.relative_to(D)))
    return spec
def review(complete=False,tag=None):
    good={}
    observations={'spans':[],'jobs':[]}
    excluded=[]
    totals=collections.Counter()
    for p in sorted(b.RUNS.iterdir()):
        if not p.is_dir()or (tag and not p.name.startswith(tag+'-')):continue
        need(p.resolve().parent==b.RUNS and not p.is_symlink(),'path')
        if not (p/'complete').exists():
            excluded.append(p.name)
            continue
        record=verify(p,observations)
        good[p.name]=record
        totals[record['program']]+=record['jobs']
        if complete:print(p.name,record['jobs'],flush=True)
    need(good,'no series')
    summary=dict(verified_folders=len(good),experiments=sum('report'in row for row in good.values()),
                 jobs=sum(totals.values()),by_program=dict(totals),peak=max(r['peak']for r in good.values()),
                 highest_ceiling=max(r['max_high']for r in good.values()),fan_max=max(r['fan']for r in good.values()),
                 observations=sum(r['samples']for r in good.values()),
                 seconds=sum(r['length_s']for r in good.values()),unverified_folders=excluded)
    print(b.compact(summary))
    response=scaling.report(observations['jobs'],observations['spans'])
    print(b.compact(response))
    return dict(summary=summary,scaling=response,runs=good)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--verbose',action='store_true')
    p.add_argument('--tag',choices=sorted(set(SCRIPTS)|BUILD))
    p.add_argument('--save',action='store_true')
    arg=p.parse_args()
    need(not (arg.tag and arg.save),'save requires full review')
    result=review(arg.verbose,arg.tag)
    if arg.save:b.write(b.RUNS/'audit.json',result)
