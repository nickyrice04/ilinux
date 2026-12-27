"""Two native ARM64 apps. Generated inputs only, unopened desktop and no user settings."""
from pathlib import Path
import statistics as st,hashlib,json,os,sys,re,math
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
TAG='engine'
BIN=b.D/'bin'
BLENDER=BIN/'debian/usr/bin/blender'
BLENDER_SHA='4b8538be4e595b6150bf4a205c5b74b77e174c3a26d6f96cac7f326ca28899d7'
GODOT=BIN/'godot'
LIBS='/usr/lib/aarch64-linux-gnu/blas:/usr/lib/aarch64-linux-gnu/lapack'
def sandbox(app,env):
    args=['/usr/bin/bwrap','--unshare-all','--new-session','--die-with-parent']
    if app=='blender':
        args+=['--ro-bind',BIN/'debian','/','--tmpfs','/etc','--symlink','/proc/mounts','/etc/mtab']
        env=dict(env,LD_LIBRARY_PATH=LIBS)
    else:
        need(app=='godot','expected engine')
        args+=['--ro-bind','/usr','/usr','--symlink','usr/bin','/bin','--symlink','usr/lib','/lib',
               '--ro-bind',GODOT,'/godot']
    args+=['--ro-bind','/etc/fonts','/etc/fonts','--ro-bind',D,'/probe',
           '--tmpfs','/tmp','--proc','/proc','--dev','/dev','--chdir','/tmp','--clearenv']
    for key,value in dict(HOME='/tmp',PATH='/usr/bin:/bin',LANG='C.UTF-8',**env).items():
        args+=['--setenv',key,str(value)]
    return list(map(str,args))
def identities(engine):
    if engine=='blender':
        files=[BLENDER,D/'render.py',BIN/'sources/deb-list.json']
        need(b.sha(BLENDER)==BLENDER_SHA,'Blender executable')
    else:
        files=[GODOT,D/'field.gd',BIN/'engine.json']
        need(b.sha(GODOT)==b.read(BIN/'engine.json')['executable'],'Godot executable')
    return {str(x.name):b.sha(x) for x in [Path('/usr/bin/bwrap'),*files]}
def parameters(label):
    mode='F' if label=='work' else 'J' if label=='low' else 'S' if label=='stock' else 'H'
    hints={'local':754,'local-low':576,'local-middle':640,'control':755}
    n=int(label[1:])if re.fullmatch('t(0|1|4|6|9|12|15|16|17|18)',label) else None
    prefix=(['/usr/bin/uclampset','-M',str(hints[label]),'--'] if label in hints else
            ['/usr/bin/taskset','-c','0-11'] if label=='twelve' else
            ['/usr/bin/nice','-n','10'] if label=='background' else [])
    env={'OMP_WAIT_POLICY':'PASSIVE'} if label=='passive' else {}
    need(prefix or n is not None or mode!='H' or label in ('base','passive'),'unknown treatment')
    return mode,n,prefix,env
def spec(label,p):
    mode,n,pre,env=parameters(label)
    name=p['engine']
    cmd=sandbox(name,env)
    if name=='blender':
        cmd+=['/usr/bin/blender','-b','--factory-startup','--disable-autoexec','-noaudio',
              '--python-exit-code','8','--python','/probe/render.py','--',
              str(p['samples']),str(p['size']),str(n or 0)]
    else:
        cmd+=['/godot','--headless','--script','/probe/field.gd','--',str(p['rounds']),str(n if n is not None else -1)]
    return dict(label=label,mode=mode,command=cmd,prefix=pre,allow_err=True)
def evaluate(job,s,p):
    findings=[line[7:]for line in job['value'].splitlines()if line.startswith('RESULT ')]
    need(len(findings)==1 and all(z not in job['value']+job['err']for z in ('Traceback','ERROR:','FAILED:')),
         'engine output '+(job['value'][-360:]+' '+job['err'][:220]))
    x=json.loads(findings[0])
    n=parameters(s['label'])[1]
    if p['engine']=='blender':
        need(x['samples']==p['samples'] and x['width']==p['size'] and x['backend']=='CPU' and x['engine']=='CYCLES'
             and x['threads']==(n or 0) and x['seconds']>0 and 0<x['mean']<1 and
             re.fullmatch('[a-f0-9]{64}',x['digest']),'render validation')
        return dict(check=x['digest'],render_s=x['seconds'],prep_s=x['build_s'],cpu_s=x['cpu_s'],
                    rate=x['samples']*x['width']**2*.625/x['seconds'],threads=x['render_threads'])
    need(x['threads']==(n if n is not None else -1) and x['rounds']==len(x['times'])==p['rounds']
         and (x['batches'],x['width'])==(144,2048) and min(x['times'])>0 and
         sum(x['times'])<=x['us'] and x['checksum']>0,'query validation')
    return dict(check=x['checksum'],sim_s=x['us']/1e6,cores=x['cores'],
                rate=x['rounds']*x['batches']*x['width']/x['us'],
                p50_ms=st.median(x['times'])/1e3,p99_ms=sorted(x['times'])[math.ceil(.99*x['rounds'])-1]/1e3)
def calibration():
    with b.session('engine-preflight',dict(blender=identities('blender'),godot=identities('godot')))as r:
        for app,label in [('godot','base'),('godot','t0'),('blender','base'),('blender','t12')]:
            cfg=dict(engine=app,samples=3,size=256,rounds=9)
            s=spec(label,cfg)
            b.mode_ready(r,'H',2.15,54)
            job=b.run_job(r,study.execute(s),timeout=23,allow_err=True)
            info=evaluate(job,s,cfg)
            print(app,label,round(job['end']-job['begin'],3),info,flush=True)
            b.line(r.log,event='setup',cfg=cfg,label=label,job=job,stats=info)
            b.finish(r,job,tail=4)
    return calibration_report(r.folder)
def calibration_report(folder):
    plan,items,trace,receipt=b.load(folder)
    checks={}
    out=[]
    for e in items:
        cfg=e['cfg']
        name=cfg['engine']
        s=spec(e['label'],cfg)
        need(e['job']['argv']==study.execute(s) and identities(name)==plan[name],'program')
        actual=evaluate(e['job'],s,cfg)
        need(actual==e['stats'],'changed record')
        need(actual['check']==checks.setdefault(name,actual['check']),'serial or parallel output differs')
        out.append(actual)
    need(len(checks)==2 and len(out)==4,'engine sequence')
    return b.result(folder,dict(checks=checks,cases=out,receipt=receipt))
def plan(name):
    a,what=name.split('-')
    engine={'render':'blender','game':'godot'}[a]
    record=b.read(D/'config.json')[name]
    base=record['choices'][0]
    ncase=record.get('limit')
    order=study.design(record['choices'],repeat=record.get('repeat',1),limit=ncase)
    return dict(name=name,engine=engine,base=base,order=order,inputs=identities(engine),
                window=record['window'],temperature=56,**record['params'])
if __name__=='__main__':
    if sys.argv[1:]==['--run','preflight']:calibration()
    elif len(sys.argv)==3 and sys.argv[1]=='--report' and Path(sys.argv[2]).name.startswith('engine-preflight-'):
        calibration_report(Path(sys.argv[2]))
    else:study.cli()
