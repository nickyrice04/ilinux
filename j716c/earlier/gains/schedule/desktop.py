"""Short, voluntary CPU weighting comparisons in this user's delegated session.
The helper applies at most a 4:1 relative weight on the already active desktop slice.
Every job has its own watchdog. No configuration file, scheduler policy or quota is written.
"""
from pathlib import Path
import os,sys,signal,stat,time,json,subprocess as sp,select
from contextlib import contextmanager
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.schedule import reply
TAG='desktop'
PATH=Path(__file__).resolve()
GROUP=reply.CGROUP/'session.slice'
CPU=GROUP/'cpu.weight'
INITIAL=dict(session=100,app=100)
ALLOWED=(100,200,400)
def details():
    cmd=['/usr/bin/systemctl','--user','show','session.slice','--property=CPUWeight,DropInPaths,NeedDaemonReload,ActiveState,ControlGroup']
    data=dict(x.split('=',1) for x in sp.check_output(cmd,timeout=3,text=True).splitlines())
    return data
def check():
    need(os.geteuid()==os.getuid()==1000 and GROUP.resolve()==GROUP and CPU.resolve()==CPU and
         CPU.stat().st_uid==1000 and stat.S_ISREG(CPU.stat().st_mode)and os.access(CPU,os.W_OK)and
         (GROUP/'cgroup.type').read_text().strip()=='domain' and
         (GROUP/'wayland-wm@hyprland.desktop.service/cgroup.procs').read_text().strip()and
         reply.weights()==INITIAL and
         details()==dict(CPUWeight='100',DropInPaths='',NeedDaemonReload='no',ActiveState='active',
              ControlGroup=str(GROUP).removeprefix('/sys/fs/cgroup')),'active desktop changed')
def apply(old,new):
    need(old in ALLOWED and new in ALLOWED,'unexpected weight')
    if old==new:
        need(int(CPU.read_text())==old,'control')
        return
    data=(str(new)+'\n').encode()
    fd=os.open(CPU,os.O_WRONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
    try:
        ident=os.fstat(fd)
        need(ident.st_uid==1000 and os.path.samestat(ident,CPU.stat()) and int(CPU.read_text())==old,'external change')
        need(os.write(fd,data)==len(data),'short write')
    finally:
        os.close(fd)
def watchdog(target):
    def stop(*_):raise InterruptedError
    for s in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):
        signal.signal(s,stop)
    check()
    before=CPU.stat()
    try:
        apply(100,target)
        need(reply.weights()==dict(session=target,app=100),'not applied')
        print('armed',target,flush=True)
        end=time.monotonic()+15
        while time.monotonic()<end:
            if select.select([0],[],[],.125)[0]:
                need(os.read(0,1)==b'','protocol')
                break
            if int(CPU.read_text())!=target:
                raise RuntimeError('active cgroup returned to '+CPU.read_text().strip())
    finally:
        # Recover on EOF (including SIGKILL of parent), timeout or catchable termination.
        for s in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):
            signal.signal(s,signal.SIG_IGN)
        if target!=100 and os.path.samestat(before,CPU.stat())and int(CPU.read_text())==target:
            apply(target,100)
        need(reply.weights()==INITIAL,'restore')
    print('restored',flush=True)
@contextmanager
def trial(target):
    need(target in ALLOWED,'target')
    helper=sp.Popen(['/usr/bin/python3','-I','-B',PATH,'--watch',str(target)],stdin=sp.PIPE,
                  stdout=sp.PIPE,text=True,start_new_session=True)
    try:
        need(select.select([helper.stdout],[],[],3)[0]and helper.stdout.readline().strip()=='armed '+str(target)
             and reply.weights()==dict(session=target,app=100),'guard startup')
        yield
        need(helper.poll()is None and reply.weights()==dict(session=target,app=100),'control interrupted')
    finally:
        helper.stdin.close()
        need(helper.wait(18)==0 and helper.stdout.read().strip()=='restored' and
             reply.weights()==INITIAL,'guard exit')
        helper.stdout.close()
def parse(label):
    req,client=label.split('-',1)
    need(client=='normal' and int(req)in ALLOWED,'use an application client without changing the session membership')
    return int(req),client
def spec(label,p):
    parse(label)
    return dict(label=label,command=['/usr/bin/python3','-I','-B',PATH,'--member',
                label,p['seconds'],p['tiles'],p['hz'],p['gpu']])
def child(label,*args):
    target,client=parse(label)
    with trial(target):
        reply.child(client,*args)
    check()
def plan(name):
    cfg=b.read(D/'desktop.json')[name]
    src=reply.plan(cfg['test'])
    labels=cfg['labels']
    result={**src,'name':name,'base':labels[0],'order':study.design(labels,repeat=cfg.get('repeat',1),limit=cfg.get('limit')),
            'guard':b.sha(PATH),'reply':b.sha(reply.__file__)}
    return result
def evaluate(job,s,p):
    target,client=parse(s['label'])
    return reply.evaluate(job,dict(label=client),dict(p,weights=dict(session=target,app=100)))
def test():
    check()
    for value in ALLOWED:
        with trial(value):
            need(reply.weights()==dict(session=value,app=100),'weight')
        check()
    try:
        with trial(400):
            raise ValueError('interruption test')
    except ValueError:pass
    check()
    print('Confirmed guarded relative weights, baseline and recovery after interruption.')
if __name__=='__main__':
    if sys.argv[1:2]==['--watch']and len(sys.argv)==3:watchdog(int(sys.argv[2]))
    elif sys.argv[1:2]==['--member']and len(sys.argv)==7:child(sys.argv[2],*map(int,sys.argv[3:]))
    elif sys.argv[1:]==['--test']:
        with b.session('weight-check',dict(checks=list(ALLOWED)))as run:
            test()
            run.sample()
    else:
        if sys.argv[1:2]==['--run']:check()
        study.cli()
