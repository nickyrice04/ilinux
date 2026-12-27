"""Fixed sub-two-second tasks at the desktop. A constant 54 s power window includes idle gaps."""
from pathlib import Path
import json, sys, statistics as st, time, math
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from trial import lab,need,sha,recover
from light import builds
from development import checked,settled
import decline
import mixed

ORDER='ABCBCACBACABBACACB'
SIZES={'tiny':60,'medium':170,'longer':330}
TYPES=tuple(SIZES)+('serial','parallel')
GAP=3.13
MAX_LAG=.85
HORIZON=54

def schedule(idx):
    """Each group of three timings has the same task order. Rotate and reverse between groups."""
    pos=idx//3
    start=pos%len(TYPES)
    base=TYPES[start:]+TYPES[:start]
    if pos%2:base=base[::-1]
    return base+base[::-1]+base[2:]+base[:2]
def source():
    data=builds.verify()
    digest=sha(lab.WORK)
    need(digest=='f0798d72139ee0fe2e4538edf6a8be477a4f4348e1e6f78d8fb24954b656b8bf','different CPU control')
    return dict(gap=GAP,max_lag=MAX_LAG,horizon=HORIZON,sizes=SIZES,cpu=digest,build=sha(builds.ENTRY),
                compiler=sha('/usr/bin/cc'),inputs=data['inputs'],binaries=data['binaries'],checks=data['checks'])
def command(kind):
    return lab.work(0,0,1,SIZES[kind]) if kind in SIZES else builds.command(kind)
def validate(job,kind,ref):
    need(job['argv']==command(kind) and 0<job['end']-job['begin']<2.05,'incorrect short work')
    if kind not in SIZES:
        checked(job,kind,ref)
        return None
    res=json.loads(job['value'])
    lab.validate(job['argv'],res)
    return res['checksum']
def run(r,idx,ref):
    jobs=[]
    for i,kind in enumerate(schedule(idx)):
        if i:
            target=jobs[0]['begin']+GAP*i
            r.wait(max(0,target-time.monotonic()),settled,timeout=GAP+MAX_LAG)
            need(time.monotonic()-target<MAX_LAG,'desktop still busy at scheduled start')
        job=r.run(command(kind),4)
        validate(job,kind,ref)
        jobs.append(job)
    return jobs
def score(e,trace,ref):
    tasks=schedule(e['i'])
    jobs=e['jobs']
    first=jobs[0]['begin']
    last=first+HORIZON
    need(len(jobs)==len(tasks)==15 and trace[0]['t']<=first-4.5 and trace[-1]['t']>=last and
         jobs[-1]['end']+7<=last,'unequal coverage')
    drops=decline.review(trace,3696)
    elapsed=[]
    offsets=[]
    resumes=[]
    raised=[]
    requests=[]
    sizes={k:[]for k in TYPES}
    checksums={}
    started=0
    for i,(kind,job) in enumerate(zip(tasks,jobs,strict=True)):
        a,b=job['begin'],job['end']
        offsets.append(a-(first+GAP*i))
        need(0<=offsets[-1]<MAX_LAG,'start time drift')
        digest=validate(job,kind,ref)
        if kind in SIZES:need(checksums.setdefault(kind,digest)==digest,'CPU checksum drift')
        stop=jobs[i+1]['begin'] if i+1<len(jobs) else last
        rows=[t for t in trace if a-.3<=t['t']<stop]
        before=[t for t in rows if t['t']<a]
        need(before and settled(before[-1]),'task started before return to stock')
        reset=recover(rows,a,b)
        need(reset['restored_s'] is not None,'no recovery in gap')
        dt=b-a
        elapsed.append(dt)
        sizes[kind].append(dt)
        if reset['raised_s'] is not None:
            raised.append(reset['raised_s'])
            resumes.append(reset['restored_s'])
        if reset['request_s'] is not None:requests.append(reset['request_s'])
        if any(a<=q['t']<b and q['request']>2964 for q in rows):started+=1
    full=lab.window(trace,first,last)
    joules,changes=mixed.windows.integral(mixed.windows.intervals(trace,first,last),'W')
    need(min(changes,full['updates'])>=15 and math.isclose(joules,full['J'],rel_tol=1.e-10),'energy not confirmed')
    return dict(s=sum(elapsed),speed=len(elapsed)/sum(elapsed),energy=joules,peak=full['peak'],
                hold_s=drops['seconds'],extra=started,raised=len(raised),returned=len(resumes),
                max_lag_s=max(offsets),late=sum(dt>.21 for dt in offsets),
                request_s=st.median(requests)if requests else None,raised_s=st.median(raised)if raised else None,
                return_s=st.median(resumes)if resumes else None,max_return_s=max(resumes,default=0),
                base=lab.window(trace,first-4,first)['W'],tail=lab.window(trace,last-4,last)['W'],
                **{kind+'_s':st.median(d)for kind,d in sizes.items()},
                **{k+'_checksum':v for k,v in checksums.items()})
def confirm(cases):
    for key in SIZES:
        need(len({e[key+'_checksum'] for group in cases.values() for e in group})==1,'checksum across profiles')
    need(all(e['raised']==e['returned'] for group in cases.values() for e in group),'missing return')
    return True
