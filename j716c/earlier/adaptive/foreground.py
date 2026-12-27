"""Time four real builds while one full encode proceeds in the background.

The outer lab retains exclusive access, reads telemetry and enforces limits.
One unprivileged child drives the workload with independent subprocesses.
"""
from pathlib import Path
import argparse,collections,json,os,statistics as st,subprocess as sp,sys,time
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import capture,need,sha,line,metrics,encode
import placement
from light import builds

NICE='/usr/bin/nice'
OFFSETS=[1.25,3.75,6.25,8.75]
PY='/usr/bin/python3'
WINDOW=27
# Use the installed 12-CPU option, the usual local build or the system encoder.
# Changing priority only lowers that child. The builds keep their usual priority.
PLAN={'S':('S',0),'H':('H',0),'F':('F',0),'Z':('Z',0),'N':('F',10),'L':('Z',10)}
def setup(order):
    need(order and len(order)<=24 and set(order)<=PLAN.keys(),'unknown conditions')
    v=builds.verify()
    chosen=''.join(PLAN[k][0]for k in order)
    need(sha(NICE)=='60da7350d81d8da541f9993bde0b055b0d70e19732f98795ba49e62e21c87c16',
         'priority tool drift')
    return dict(order=order,offsets=OFFSETS,energy_s=WINDOW,library=placement.validate(chosen),
                builds={k:v[k] for k in ('inputs','binaries','checks')},driver=sha(builds.ENTRY),
                compiler=sha('/usr/bin/cc'),nice=sha(NICE))
def encode_cmd(k):
    tag,priority=PLAN[k]
    cmd=placement.cmd(tag)
    return ([NICE,'-n',str(priority)]+cmd)if priority else cmd
def mode(k):
    return placement.VARIANTS[PLAN[k][0]][0]
def worker_cmd(k):
    return [PY,'-I','-B',str(D/'foreground.py'),'--worker',k]
def assignment(k):
    tag,priority=PLAN[k]
    return dict(nice=priority,cpus=list(range(12 if tag=='Z'else 18)))
def observe(pid):
    return dict(nice=os.getpriority(os.PRIO_PROCESS,pid),cpus=sorted(os.sched_getaffinity(pid)))
def worker(k):
    need(os.geteuid()==os.getuid()==1000 and observe(0)==assignment('H'),'unexpected parent')
    cmd=encode_cmd(k)
    compile_cmd=builds.command('parallel')
    start=time.monotonic()
    encoder=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE)
    try:
        jobs=[]
        for offset in OFFSETS:
            time.sleep(max(0,start+offset-time.monotonic()))
            need(encoder.poll() is None,'no background job')
            e=observe(encoder.pid)
            p=observe(0)
            need(e==assignment(k) and p==assignment('H'),'assignment error')
            a=time.monotonic()
            result=sp.run(compile_cmd,stdin=sp.DEVNULL,capture_output=True,timeout=2.4,check=True)
            b=time.monotonic()
            need(not result.stderr and encoder.poll() is None,'incomplete overlap or build warning')
            jobs.append(dict(begin=a,end=b,argv=compile_cmd,value=result.stdout.decode('ascii').strip(),
                             encoder=e,foreground=p))
        out,err=encoder.communicate(timeout=12)
        stop=time.monotonic()
        need(encoder.returncode==0 and not err and out.decode().strip()==encode.KNOWN,'video failed')
        print(json.dumps(dict(start=start,stop=stop,encoder=cmd,hash=out.decode().strip(),build=jobs),
                         allow_nan=False,separators=(',',':')))
    finally:
        if encoder.poll() is None:
            encoder.kill()
            encoder.wait(timeout=2)
def check_work(job,k,expected):
    need(job['argv']==worker_cmd(k),'wrong driver')
    result=json.loads(job['value'])
    begin,end=result['start'],result['stop']
    need(result['encoder']==encode_cmd(k) and result['hash']==encode.KNOWN and
         job['begin']<=begin<end<=job['end'] and job['end']-job['begin']<WINDOW-7,'different work')
    durations=[]
    builds_only=[]
    lags=[]
    prev=begin
    for lag,build in zip(OFFSETS,result['build'],strict=True):
        a,b=build['begin'],build['end']
        v=json.loads(build['value'])
        need(build['argv']==builds.command('parallel') and build['encoder']==assignment(k) and
             build['foreground']==assignment('H') and prev<a<b<end and
             0<=a-begin-lag<.15 and b-a<2.4,'missed overlap or placement')
        need(v['workers']==4 and v['sources']==expected['inputs'] and v['files']==expected['binaries']
             and v['checks']==expected['checks'] and len(v['laps'])==4 and
             all(0<t<(b-a)*1e9 for t in v['laps']) and 0<v['start']<v['test']<v['end'] and
             v['end']-v['start']<(b-a)*1e9,'build drift')
        durations.append((b-a)*1000)
        builds_only.append((v['test']-v['start'])/1e6)
        lags.append(1000*(a-begin-lag))
        prev=b
    return dict(build_ms=st.median(durations),slowest_ms=max(durations),sum_ms=sum(durations),
                linking_ms=st.median(builds_only),delay_ms=max(lags),video_s=end-begin)
def score(trace,e,expected):
    k=e['tag']
    job=e['job']
    a,b=job['begin'],job['end']
    work=check_work(job,k,expected)
    code=mode(k)
    during=[q for q in trace if a<=q['t']<=b]
    need(during and e['code']==code and all(q['mode']==code for q in during),'wrong policy')
    if code=='S':
        need(all(q['high']==[1992,1992,1980] and q['request']==q['applied']==2100 for q in during),'stock drift')
    extra=metrics(trace,job,WINDOW)
    need(extra['restored_s'] is not None,'no recovery')
    return dict(**work,**extra,fast_group=st.mean(q['groups'][2] for q in during))
def run(order):
    plan=setup(order)
    env=dict(PATH='/usr/bin:/bin',HOME=str(Path.home()),LC_ALL='C')
    need(observe(0)==assignment('H'),'non-standard parent')
    with capture('foreground') as r:
        folder=r.folder
        r.limit=75
        line(r.log,event='plan',**plan)
        for tag in order:
            code=mode(tag)
            r.settle(code,5,59)
            pos=max(0,len(r.obs)-48)
            job=r.run(worker_cmd(tag),WINDOW-7,env=env)
            r.wait(job['begin']+WINDOW+.2-time.monotonic(),lambda q:q['request']==q['applied']==2100)
            e=dict(event='foreground',tag=tag,code=code,job=job)
            m=score(r.obs[pos:],e,plan['builds'])
            line(r.log,**e,metrics=m)
            print(tag,*(f'{k}={m[k]:.2f}' for k in ('build_ms','slowest_ms','video_s','J','equal_J','C')),
                  flush=True)
        need(plan==setup(order),'program changed')
    report(folder)
def report(folder):
    first,p,*items,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    end=json.loads((folder/'complete').read_bytes())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    need(first['event']=='begin' and p==dict(event='plan',**setup(p['order'])) and
         last['event']=='restored' and first['original']==last['mode'] and first['level']==last['level']
         and all(first['service'][k]==end[k]for k in ('MainPID','NRestarts')),'session changed')
    need(all(t['ac'] and t['panel']==trace[0]['panel']>0 and max(t['C'],t['temp'])<75 and
             not any(t['events'].get(k)for k in ('down','hard','sensor-lost'))for t in trace),'environment')
    cases=[]
    groups=collections.defaultdict(list)
    for tag,e in zip(p['order'],(q for q in items if q['event']=='foreground'),strict=True):
        m=score(trace,e,p['builds'])
        need(e['tag']==tag and e['metrics']==m,'replay mismatch')
        groups[tag].append(m)
        cases.append(dict(tag=tag,**m))
    totals={k:{n:st.median(x[n]for x in g if x[n]is not None) for n in g[0] if
               any(x[n]is not None for x in g)}for k,g in groups.items()}
    out=dict(metrics=totals,cases=cases,plan=p,build_invocations=len(cases)*4,linked_binaries=len(cases)*16,
             peak_C=max(t['C']for t in trace),sources={n:sha(folder/n)for n in ('complete','events.jsonl','data.jsonl')})
    (folder/'report.json').write_text(json.dumps(out,allow_nan=False,indent=2)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('order',nargs='?',default='SHFZNLLNZFHS')
    p.add_argument('--worker',choices=PLAN,help=argparse.SUPPRESS)
    p.add_argument('--report',type=Path)
    o=p.parse_args()
    if o.report:report(o.report)
    elif o.worker:worker(o.worker)
    else:run(o.order)
