"""120 Hz GPU loop plus an independent finite CPU task. New test processes only."""
from pathlib import Path
import sys,os,signal,json,subprocess as sp,time,math,statistics as st
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import ports
import mixed
TAG='share'
# The member runs inside the test scope and reads back its own scheduling state before exec.
MEMBER=r'''
import sys,os,re,json
from pathlib import Path
def value(path):return Path(path).read_text().strip()
sched=value('/proc/self/sched')
def field(name):return int(re.search(r'^'+re.escape(name)+r'\s+:\s+(\d+)',sched,re.M)[1])
path=value('/proc/self/cgroup').split('::',1)[1]
d=Path('/sys/fs/cgroup'+path)
print(json.dumps(dict(weight=int(value(d/'cpu.weight')),peer=path.split('/')[-2],scope=path.endswith('.scope'),
      allowed=sorted(os.sched_getaffinity(0)),priority=os.nice(0),policy=os.sched_getscheduler(0),
      slice=field('se.slice'),cap=field('uclamp.max'),nnp=int(re.search(r'NoNewPrivs:\s+(\d+)',value('/proc/self/status'))[1]),
      group=os.getpgrp()==int(sys.argv[1]))),flush=True)
os.execv(sys.argv[2],sys.argv[2:])
'''
ALLOW={'same','normal','nice','gentle','local','slow','strong','low','priority','early','small','short',
       'fast','localfg','hybrid','smooth','spare','normal-session','early-session','idlejob','batchjob'}
CLASS_MEMBER=MEMBER.replace("cap=field('uclamp.max')","effective=field('effective uclamp.max'),cap=field('uclamp.max')").replace("slice=field('se.slice')","slice=None")
def description(label,fg):
    need(label in ALLOW,'treatment')
    direct=label=='same'
    if fg:
        # session cases take the current property as given and have no impact on other scopes.
        group='session.slice' if label.endswith('-session') else 'app.slice'
        weight=400 if label in ('strong','hybrid','smooth') else 200 if label=='priority' else 100
        ns=100000 if label in ('early','hybrid','early-session') else 300000 if label in ('small','smooth') else 800000 if label=='short' else 0
        fast=label=='fast'
        cap=754 if label=='localfg' else 1024
        nice=0
        cpus='12-17' if fast else ''
    else:
        group='app.slice'
        weight=25 if label in ('low','gentle') else 100
        ns=0
        nice=10 if label in ('nice','gentle','slow') else 0
        cap=754 if label in ('local','slow') else 1024
        cpus='0-11' if label=='spare' else ''
    policy=0 if fg else {'idlejob':os.SCHED_IDLE,'batchjob':os.SCHED_BATCH}.get(label,0)
    return dict(direct=direct,group=group,weight=weight,ns=ns,nice=nice,cap=cap,cpus=cpus,policy=policy)
def member(spec,argv):
    cmd=[]
    if not spec['direct']:
        cmd+=['/usr/bin/systemd-run','--user','--scope','--quiet','--collect','--slice='+spec['group'],
              '-p','CPUWeight='+str(spec['weight']),'--']
    if spec['ns']:cmd+=['/usr/bin/chrt','-o','-T',str(spec['ns']),'0']
    if spec['cpus']:cmd+=['/usr/bin/taskset','-c',spec['cpus']]
    if spec['cap']!=1024:cmd+=['/usr/bin/uclampset','-M',str(spec['cap']),'--']
    if spec['nice']:cmd+=['/usr/bin/nice','-n',str(spec['nice'])]
    if spec['policy']:cmd+=['/usr/bin/chrt','-i'if spec['policy']==os.SCHED_IDLE else '-b','0']
    program=CLASS_MEMBER if spec['policy']else MEMBER
    return cmd+['/usr/bin/python3','-I','-B','-c',program,str(os.getpgrp()),*argv]
def actual(x,s):
    allowed={'':list(range(18)),'0-11':list(range(12)),'12-17':list(range(12,18))}[s['cpus']]
    if s['policy']:need(x['effective']==(754 if s['policy']==os.SCHED_IDLE else 1024),'kernel hint')
    need(x['allowed']==allowed and x['policy']==s['policy'] and x['priority']==s['nice'] and x['cap']==s['cap']
         and x['nnp']==1 and x['group']and (not s['ns'] or x['slice']==s['ns'])and x['scope']
         and x['peer']==s['group'] and x['weight']==s['weight'],'scheduler readback '+str(x))
def child(label,seconds,workers,tiles,variant,policy):
    c=mixed.argv('H'+str(workers),seconds)[1]
    job=b.lab.work(variant,policy,18,tiles)
    f=description(label,True)
    g=description(label,False)
    args=dict(stdin=sp.DEVNULL,stdout=sp.PIPE,text=True)
    z=[]
    try:
        first=sp.Popen(member(f,c),**args)
        z.append(first)
        fm=json.loads(first.stdout.readline())
        actual(fm,f)
        header=first.stdout.readline()
        t=json.loads(header)['begin_ns']/1e9
        need(abs(time.monotonic()-t)<.20,'pace startup')
        second=sp.Popen(member(g,job),**args)
        z.append(second)
        sm=json.loads(second.stdout.readline())
        actual(sm,g)
        finite=second.stdout.read()
        gpu=first.stdout.read()
        need(first.wait(3)==second.wait(3)==0,'child ended early')
        print(b.compact(dict(foreground=fm,background=sm,finite=json.loads(finite),pace=header+gpu)))
    finally:
        for proc in z:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=3)
def spec(label,p):
    return dict(label=label,command=['/usr/bin/python3','-I','-B',Path(__file__).resolve(),'--member',label,
                p['seconds'],p['workers'],p['tiles'],p['variant'],p['policy']])
def evaluate(job,s,p):
    x=json.loads(job['value'])
    label=s['label']
    actual(x['foreground'],description(label,True))
    actual(x['background'],description(label,False))
    info=ports.assess(dict(job,value=x['pace']),p)
    out=x['finite']
    b.lab.validate(b.lab.work(p['variant'],p['policy'],18,p['tiles']),out)
    h,*rows,z=map(json.loads,x['pace'].splitlines())
    a=h['begin_ns']/1e9
    end=a+z['elapsed_ns']/1e9
    t0,t1=out['t0'],out['t1']
    need(-.2<=t0-a<=.35 and t0<t1<=job['end'] and job['begin']<=t0 and t1-a>=p['min_overlap'],
         'insufficient overlap')
    scopes=[v for v in rows if t0<=((v['t_ns']-v['dt_ns'])/1e9) and v['t_ns']/1e9<=t1]
    need(len(scopes)>=p['min_overlap']-2,'overlap')
    info['check'].append(out['checksum'])
    return dict(**info,bg_s=t1-t0,bg_rate=out['rate'],overlap=min(end,t1)-max(a,t0),
                busy_loss=sum(v['miss']+v['skipped'] for v in scopes),
                busy_ticks=len(scopes)*120,busy_worker=st.mean(v['blocks'] for v in scopes))
def plan(name):
    spec=b.read(D/'share.json')[name]
    order=study.design(spec['labels'],spec.get('repeat',1),limit=spec.get('limit'))
    need(not any(k in os.environ for k in ('VK_DRIVER_FILES','VK_ICD_FILENAMES','LD_LIBRARY_PATH','LD_PRELOAD')),
         'graphics settings')
    need(b.sha(b.lab.WORK)=='f0798d72139ee0fe2e4538edf6a8be477a4f4348e1e6f78d8fb24954b656b8bf','work changed')
    return dict(name=name,order=order,base=spec['labels'][0],seconds=spec['seconds'],workers=spec['workers'],
                tiles=spec['tiles'],variant=spec.get('variant',0),policy=spec.get('policy',1),
                min_overlap=spec['min_overlap'],chains=4,window=spec['window'],temperature=55,
                inputs=dict(original=mixed.sources(),background=b.sha(b.lab.WORK),member=CLASS_MEMBER if
                            set(spec['labels']) & {'idlejob','batchjob'} else MEMBER,
                            helpers={k:b.sha('/usr/bin/'+k)for k in ('systemd-run','chrt','taskset','uclampset','nice')}))
if __name__=='__main__':
    if sys.argv[1:2]==['--member'] and len(sys.argv)==8:child(sys.argv[2],*map(int,sys.argv[3:]))
    else:study.cli()
