"""One worker, the original pace --fixed gate and checkpoints, with CPU controls.
Affinity changes are limited to explicitly tagged, short-lived worker processes.
"""
import argparse, json, math, os, select, statistics as st, subprocess as sp, sys, time
from pathlib import Path

D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import capture, lab, line, need, recover, sha
import mixed, decline
from mixed import windows

MAC=mixed.MAC.with_name('fixed.json')
PIN='a6b9004633c6c30eeab6858089ef883e153cd979f5f80d9f6b5f20994e361844'
BINARY=mixed.ROOT/'ordered/pace'
PINNER='/usr/bin/taskset'
ASSIGN={'S':None,'H':None,'P':17,'M':11}
LEVELS=(8,64,512,4096,32768,131072)
def schedule():
    # Counterbalance each position and every directed pair within quartets.
    groups=('SHMP','HPSM','PMHS','MSPH')
    return ''.join(groups)
def command(tag):
    cpu=ASSIGN[tag]
    prefix=[] if cpu is None else [PINNER,'--cpu-list',str(cpu)]
    return prefix+[str(BINARY),'--fixed','default']
def source():
    need(sha(BINARY)==mixed.PIN[BINARY] and sha(MAC)==PIN and
         sha(PINNER)=='9f270b650e33fc39d1806efbfa46bec47c0866dbf5c1d2ade0bc43b0fcd4d64c',
         'fixed control changed')
    f=json.loads(MAC.read_bytes())
    need((f['protocol'],f['system'],f['plan'])==(1,'macos','fixed'),'wrong reference')
    m=f['metrics']
    keys=[str(n)+' blocks'for n in LEVELS]+['thread time','system with 6s tail','system over 15s']
    need(all(m['default '+k]['n']==4 for k in keys),'Mac reference counts')
    return dict(reference={k:m['default '+k]['median'] for k in keys},mac=PIN,worker=sha(BINARY),
                source=sha(mixed.BASE/'pace.c'),taskset=sha(PINNER))
def wanted(tag):
    return [ASSIGN[tag]] if ASSIGN[tag] is not None else list(range(18))
def run_worker(r,tag):
    cmd=command(tag)
    with sp.Popen(cmd,bufsize=0,start_new_session=True,stdout=sp.PIPE,stdin=sp.PIPE,stderr=sp.PIPE) as p:
        try:
            def receive(limit,check):
                while True:
                    if select.select([p.stdout],[],[],.08)[0]:
                        row=p.stdout.readline(8192)
                        t=time.monotonic()
                        need(t<=limit and row.endswith(b'\n') and json.loads(row)==check,'gate event')
                        return t,row
                    r.sample()
                    need(time.monotonic()<limit,'gate timeout')
            at,ready=receive(time.monotonic()+3,dict(event='ready',mode='default',version=1))
            mask=sorted(os.sched_getaffinity(p.pid))
            need(mask==wanted(tag) and os.getpriority(os.PRIO_PROCESS,p.pid)==0,'unexpected CPU assignment or priority')
            r.wait(6,lambda q:q['request']==q['applied']==2100 and q['high']==[1992,1992,1980]
                and q['C']<60 and q['busy']<1.75 and (tag=='S' or q['state']=='ready'),45)
            p.stdin.write(b'go\n')
            a,start=receive(time.monotonic()+.3,dict(event='start'))
            b,end=receive(a+12,dict(event='end'))
            need(sorted(os.sched_getaffinity(p.pid))==mask,'worker affinity changed')
            r.wait(max(b+6-time.monotonic(),0))
            later=time.monotonic()
            out,err=p.communicate(b'done\n',timeout=2)
            need(p.returncode==0 and not err,'worker failed')
            return dict(begin=a,end=b,argv=cmd,ready=at,mask=mask,drain=later,
                        value=(ready+start+end+out).decode('ascii').strip())
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=2)
def validate(j,tag):
    a,b=j['begin'],j['end']
    need(j['argv']==command(tag) and j['mask']==wanted(tag) and a-j['ready']>=6 and
         0<b-a<12 and 6<=j['drain']-b<6.45,'wrong gate interval or command')
    head,start,end,*rows,done=map(json.loads,j['value'].splitlines())
    need(head==dict(event='ready',mode='default',version=1) and start==dict(event='start') and
         end==dict(event='end') and done==dict(event='complete',checksum=17465344)
         and tuple(x['blocks'] for x in rows)==LEVELS,'different work or checksum')
    need(all(0<x['elapsed_ns']<y['elapsed_ns'] and 0<=x['thread_ns']<=y['thread_ns']
          for x,y in zip(rows,rows[1:])) and rows[-1]['thread_ns']>0 and
          abs(b-a-rows[-1]['elapsed_ns']/1e9)<.05,'invalid native timing')
    return {str(x['blocks'])+' blocks':x['elapsed_ns']/1e6 for x in rows}|{'thread time':rows[-1]['thread_ns']/1e6}
def measure(j,tag,trace):
    values=validate(j,tag)
    a,b=j['begin'],j['end']
    t=[q for q in trace if a-5.5<=q['t']<=a+max(15,b-a+6)+.35]
    before=[q for q in t if q['t']<a]
    need(before and before[-1]['request']==before[-1]['applied']==2100 and
         before[-1]['high']==[1992,1992,1980] and before[-1]['C']<60,'not cool and settled')
    window_rows=[q for q in t if q["t"]<=max(a+15,b+6)]
    need(all(q["mode"]==("S" if tag=="S" else "H") for q in window_rows),'profile changed')
    if tag=='S':
        need(all(q['request']==q['applied']==2100 and q['high']==[1992,1992,1980]for q in window_rows),"stock drift")
    for key,stop in [('system with 6s tail',b+6),('system over 15s',a+15)]:
        w=lab.window(t,a,stop)
        joules,changes=windows.integral(windows.intervals(t,a,stop),'W')
        need(min(changes,w['updates'])>=6 and math.isclose(joules,w['J'],rel_tol=1.e-10),'meter integral')
        values[key]=joules
    back=recover(t,a,b)
    need(back['restored_s'] is not None and back['restored_s']<6,'no stock recovery')
    return dict(values,base_W=lab.window(t,a-5,a)['W'],peak_C=max(q['C']for q in t if q['t']<=b+6),**back)
def run():
    origin=source()
    with capture('gated') as r, decline.Observe(r):
        r.limit=73
        folder=r.folder
        line(r.log,event='plan',order=schedule(),source=origin)
        for i,tag in enumerate(schedule()):
            r.settle('S' if tag=='S'else 'H',6,57)
            n=len(r.obs)
            job=run_worker(r,tag)
            r.wait(max(0,job['begin']+15.2-time.monotonic()),lambda q:q['request']==q['applied']==2100,12)
            result=measure(job,tag,r.obs[n:])
            line(r.log,event='gated',tag=tag,i=i,job=job,metrics=result)
            print(i+1,tag,*(round(result[k],3)for k in ('131072 blocks','system with 6s tail','system over 15s',
                      'peak_C')),flush=True)
    report(folder)
def report(folder):
    first,plan,*items,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    after=json.loads((folder/'complete').read_bytes())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    need(first['event']=='begin' and plan['event']=='plan' and last['event']=='restored' and first['wake']=='1'
         and first['original']==last['mode']=='adaptive' and first['level']==last['level'] and
         plan['order']==schedule() and plan['source']==source() and
         all(after[k]==first['service'][k] for k in ('MainPID','NRestarts')),'control changed')
    need(all(t['ac']==1 and t['panel']==trace[0]['panel']>0 and max(t['C'],t['temp'])<73 and
             not any(t['events'].get(k)for k in ('down','hard','sensor-lost'))for t in trace),'environment')
    by={key:[]for key in ASSIGN}
    events=[item for item in items if item['event']=='gated']
    for i,(e,tag) in enumerate(zip(events,schedule(),strict=True)):
        need(e['i']==i and e['tag']==tag,'order changed')
        if i:need(e['job']['ready']-events[i-1]['job']['begin']>15,'overlapping windows')
        facts=measure(e['job'],tag,trace)
        need(facts==e['metrics'],'replay mismatch')
        by[tag].append(facts)
    medians={tag:{k:st.median(q[k]for q in cases if q[k] is not None) for k in cases[0]
                  if any(q[k] is not None for q in cases)}for tag,cases in by.items()}
    data=dict(plan=plan,metrics=medians,cases=by,peak_C=max(q['C'] for q in trace),
              level=first['level'],timing=first['timing'],reductions=decline.review(trace,first['level']),
              sources={p:sha(folder/p) for p in ('events.jsonl','complete','data.jsonl')})
    (folder/'report.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    print(json.dumps(medians))
    return data
if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser()
    opt=p.add_mutually_exclusive_group(required=True)
    opt.add_argument('--run',action='store_true')
    opt.add_argument('--report',type=Path)
    a=p.parse_args()
    if a.run:run()
    else:report(a.report)
