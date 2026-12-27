"""Live Wayland queue service under load. Does not map a window or listen to input."""
from pathlib import Path
import sys,os,subprocess as sp,json,time,statistics as st,math,tempfile
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.schedule import competition as c
from gains.graphics import ports
import mixed
TAG='reply'
B=b.D/'bin'
BIN=B/'reply'
LIB=Path('/usr/lib/libwayland-client.so.0')
CGROUP=Path('/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service')
def weights():
    return {k:int((CGROUP/(k+'.slice')/'cpu.weight').read_text())for k in ('session','app')}
def build():
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=B)as tmp:
        exe=Path(tmp)/'listen'
        sp.run(['/usr/bin/gcc','-O2','-std=c11','-Wall','-Wextra','-Werror',D/'reply.c','-lwayland-client',
                '-o',exe],timeout=12,check=True)
        exe.replace(BIN)
    b.write(B/'reply.json',dict(program=b.sha(BIN),source=b.sha(D/'reply.c'),lib=b.sha(LIB)))
def child(label,seconds,tiles,hz,gpu):
    need(seconds==8 and 1050<=tiles<=1800 and gpu in (0,1)and hz in (120,240),'bounds')
    fg=c.description(label,True)
    bg=c.description(label,False)
    initial=weights()
    processes=[]
    def start(cmd):
        p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=sp.PIPE,text=True)
        processes.append(p)
        return p
    try:
        if gpu:
            graphics=start(mixed.argv('H0',seconds)[1])
            head=graphics.stdout.readline()
            need(json.loads(head)['workers']==0,'graphics')
        sync=start(c.member(fg,[str(BIN),str(hz),str(seconds)]))
        facts=json.loads(sync.stdout.readline())
        c.actual(facts,fg)
        h=json.loads(sync.stdout.readline())
        need(abs(h['start']/1e9-time.monotonic())<=.12,'initial handshake')
        calc=start(c.member(bg,b.lab.work(0,1,18,tiles)))
        cf=json.loads(calc.stdout.readline())
        c.actual(cf,bg)
        job=json.loads(calc.stdout.read())
        data=json.loads(sync.stdout.read())
        extra=head+graphics.stdout.read() if gpu else None
        need(all(p.wait(timeout=2)==0 for p in processes)and weights()==initial,'children or slices')
        print(b.compact(dict(header=h,replies=data,job=job,graphics=extra,fg=facts,bg=cf,weights=initial)))
    finally:
        for proc in processes:
            if proc.poll()is None:
                proc.kill()
                proc.wait(timeout=3)
def quantile(y,p):return sorted(y)[math.ceil(p*len(y))-1]
def validate_times(h,x,first,last):
    hz,seconds=h['hz'],h['seconds']
    start=h['start']
    need(hz in (120,240) and seconds==8 and len(x['times'])==hz*seconds,'Wayland count')
    skip=miss=inflight=bad=0
    response=[];service=[];delay=[]
    previous=0
    for i,(up,down) in enumerate(x['times']):
        due=(i+1)*10**9//hz
        t=i*10**9//hz
        common=first<=start+t and start+due<=last
        inflight+=int(common)
        if up==down==0:
            skip+=1;bad+=int(common)
            continue
        need(previous<=up and t<=up<due and up<down and down<seconds*10**9+5e8,'Wayland ordering')
        previous=down
        miss+=int(down>due)
        if common:
            response.append((down-t)/1e6)
            service.append((down-up)/1e6)
            delay.append((up-t)/1e6)
            bad+=int(down>due)
    need(miss==x['miss'] and skip==x['skipped'] and len(response)>=hz*2 and
         len(response)<=inflight and bad<=inflight,'missed requests')
    return dict(opportunities=inflight,late=miss,skipped=skip,under_load_missed=bad,miss_pct=100*bad/inflight,
         p50_ms=st.median(response),p95_ms=quantile(response,.95),p99_ms=quantile(response,.99),
         worst_ms=max(response),service50_ms=st.median(service),service99_ms=quantile(service,.99),
         wake99_ms=quantile(delay,.99),over1_pct=100*sum(t>1 for t in response)/inflight)
def evaluate(job,s,p):
    x=json.loads(job['value'])
    label=s['label']
    c.actual(x['fg'],c.description(label,True))
    c.actual(x['bg'],c.description(label,False))
    h=x['header']
    need(x['weights']==p['weights'] and h['seconds']==p['seconds'] and h['hz']==p['hz'] and
         job['begin']<=h['start']/1e9<h['start']/1e9+h['seconds']<=job['end'],'scheduling')
    calc=x['job']
    b.lab.validate(b.lab.work(0,1,18,p['tiles']),calc)
    first,last=calc['t0'],calc['t1']
    need(job['begin']<first<last<job['end'] and last-first>=2.2 and
         abs(first-h['start']/1e9)<.24,'load')
    values=validate_times(h,x['replies'],int(first*1e9),int(last*1e9))
    sha=[calc['checksum']]
    if p['gpu']:
        z=ports.assess(dict(job,value=x['graphics']),dict(chains=4,workers=0,seconds=p['seconds']))
        values.update(gpu_p99=z['p99_ms'],gpu_on_time=z['on_time'])
        sha+=z['check']
    else:need(x['graphics']is None,'unexpected GPU')
    return dict(check=sha,rate=calc['rate'],bg_s=last-first,**values)
def spec(label,p):
    return dict(label=label,command=['/usr/bin/python3','-I','-B',Path(__file__).resolve(),'--member',
                label,p['seconds'],p['tiles'],p['hz'],p['gpu']])
def plan(name):
    cfg=b.read(D/'reply.json')[name]
    meta=b.read(B/'reply.json')
    need(meta==dict(program=b.sha(BIN),source=b.sha(D/'reply.c'),lib=b.sha(LIB)),'Wayland library')
    order=study.design(cfg['labels'],cfg.get('repeat',1),limit=cfg.get('limit'))
    return dict(name=name,order=order,base=cfg['labels'][0],seconds=8,window=cfg['window'],temperature=54,
                hz=cfg['hz'],gpu=cfg['gpu'],tiles=cfg['tiles'],weights=dict(session=cfg.get('weight',100),app=100),
                inputs=dict(sensor=meta,worker=b.sha(b.lab.WORK),sources=mixed.sources(),member=c.MEMBER))
if __name__=='__main__':
    if sys.argv[1:]==['--build']:build()
    elif sys.argv[1:2]==['--member'] and len(sys.argv)==7:child(sys.argv[2],*map(int,sys.argv[3:]))
    else:study.cli()
