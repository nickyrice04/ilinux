"""Two short build-and-test cycles per minute with the deployed CPU service."""
import argparse, json, os, statistics as st, sys, time
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import capture, lab, line, need, recover, sha
from light import builds
import decline

ORDER='S1 H1 H4 S4 H1 S4 S1 H4 S4 H4 H1 S1 H4 S1 S4 H1'.split()
KIND={'1':'serial','4':'parallel'}
MAC=builds.MAC/'results/macos-2026-12-13-battery/summary.json'
DIGEST='14e05f2008cc522a078b8f6b32a69601570293de63f91bbf761e6ec80e85fef0'
def reference():
    need(sha(MAC)==DIGEST,'changed battery reference')
    mac=json.loads(MAC.read_bytes())
    need(mac['source']=='battery' and mac['work']['build']['total_s']['n']==20,'Mac setup')
    return dict(mac=mac['work']['build'],linux=builds.verify(),mac_sha256=DIGEST)
def settled(v):
    return v['applied']==v['request']==2100 and v['high']==[1992,1992,1980]
def checked(job,kind,expected):
    x=json.loads(job['value'])
    need(job['argv']==builds.command(kind) and x['workers']==builds.OPTIONS[kind] and
         x['sources']==expected['inputs'] and x['files']==expected['binaries'] and x['checks']==expected['checks']
         and job['begin']<=x['start']/1e9<x['test']/1e9<x['end']/1e9<=job['end']
         and len(x['laps'])==4 and all(0<v<6e9 for v in x['laps']),'changed build')
    return dict(compile_s=(x['test']-x['start'])*1e-9,test_s=(x['end']-x['test'])*1e-9,
                total_s=(x['end']-x['start'])*1e-9,process_s=job['end']-job['begin'])
def measure(tag,jobs,trace,ref):
    need(len(jobs)==2 and tag in ORDER,'different schedule')
    a=jobs[0]['begin']
    need(30<=jobs[1]['begin']-a<=30.3,'launch interval drift')
    trace=[x for x in trace if a-4<=x['t']<=a+60.4]
    minute=lab.window(trace,a,a+60)
    need(minute['updates']>=15 and all(q['mode']==tag[0] for q in trace if a<=q['t']<=a+60),'power or control')
    if tag[0]=='S':
        need(all(settled(q) for q in trace if a<=q['t']<=a+60),'stock ceiling drift')
    pairs=[]
    for j in jobs:
        a0,b=j['begin'],j['end']
        t=checked(j,KIND[tag[1]],ref['linux'])
        rows=[q for q in trace if a0-.4<=q['t']<=b+7.2]
        before=[q for q in rows if q['t']<a0]
        need(before and settled(before[-1]),'initial limits raised')
        w=lab.window(rows,a0,b+7)
        reset=recover(rows,a0,b)
        need(reset['restored_s'] is not None and reset['restored_s']<=7 and w['updates']>=3,'recovery')
        pairs.append(dict(**t,J=w['J'],**reset))
    return dict(cycles=pairs,system_J=minute['J'],base_W=lab.window(trace,a-3,a)['W'],
                peak_C=minute['peak'],idle_W=st.mean(lab.window(trace,a+k-9,a+k)['W'] for k in (30,60)))
def run():
    ref=reference()
    with capture('spaced') as r, decline.Observe(r):
        r.limit=73
        folder=r.folder
        line(r.log,event='plan',order=ORDER,reference=ref)
        for i,tag in enumerate(ORDER):
            r.settle(tag[0],5,57)
            start=max(0,len(r.obs)-50)
            cmd=builds.command(KIND[tag[1]])
            first=r.run(cmd,7)
            checked(first,KIND[tag[1]],ref['linux'])
            a=first['begin']
            r.wait(max(0,a+30-time.monotonic()),settled,35)
            jobs=[first,r.run(cmd,7)]
            r.wait(max(0,a+60.18-time.monotonic()),settled,35)
            m=measure(tag,jobs,r.obs[start:],ref)
            line(r.log,event='spaced',jobs=jobs,i=i,tag=tag,metrics=m)
            print(i+1,tag,[round(x['total_s'],4)for x in m['cycles']],round(m['system_J'],2),'J',flush=True)
    report(folder)
def summarize(items):
    cycles=[q for item in items for q in item['cycles']]
    vals={k:st.median(q[k] for q in cycles)for k in ('total_s','compile_s','test_s','process_s','J','restored_s')}
    vals.update({k:st.median(q[k] for q in items)for k in ('system_J','base_W','idle_W')})
    vals.update(raised=sum(q['raised_s'] is not None for q in cycles),
                jobs=len(cycles),max_restore=max(q['restored_s']for q in cycles))
    return vals
def report(folder):
    first,plan,*items,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    after=json.loads((folder/'complete').read_bytes())
    ref=reference()
    need(first['event']=='begin' and last['event']=='restored' and first['original']==last['mode']=='adaptive'
         and first['wake']=='1' and first['level']==last['level'] and plan['order']==ORDER
         and plan['reference']==ref and all(first['service'][k]==after[k]for k in ('MainPID','NRestarts')),
         'changed conditions')
    need(all(t['ac']==1 and t['panel']==trace[0]['panel']>0 and max(t['C'],t['temp'])<73 and
             not any(t['events'].get(k)for k in ('down','hard','sensor-lost'))for t in trace),'environment')
    by={k:[]for k in sorted(set(ORDER))}
    events=[e for e in items if e['event']=='spaced']
    for i,(e,tag) in enumerate(zip(events,ORDER,strict=True)):
        need(e['i']==i and e['tag']==tag,'order')
        result=measure(tag,e['jobs'],trace,ref)
        need(result==e['metrics'],'power replay')
        by[tag].append(result)
    summary={tag:summarize(g)for tag,g in by.items()}
    out=dict(plan=plan,metrics=summary,cases=by,peak_C=max(t['C']for t in trace),
             level=first['level'],timing=first['timing'],reductions=decline.review(trace,first['level']),
             sources={p:sha(folder/p) for p in ('events.jsonl','complete','data.jsonl')})
    (folder/'report.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    print(json.dumps(summary))
    return out
if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser()
    opts=p.add_mutually_exclusive_group(required=True)
    opts.add_argument('--run',action='store_true')
    opts.add_argument('--report',type=Path)
    a=p.parse_args()
    if a.run:run()
    else:report(a.report)
