"""Fixed equivalent work in an isolated native or translated process."""
from pathlib import Path
import sys,json,subprocess as sp
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import ports
TAG='portfixed'
POINTS=[8,64,512,4096,32768,131072]
def command(label):
    return ports.sandbox(label,False)+['--fixed','default']
def child(label):
    argv=command(label)
    r=sp.run(argv,input=b'go\ndone\n',stdout=sp.PIPE,timeout=119,check=True)
    print(b.compact(dict(value=r.stdout.decode('utf8'),argv=argv)))
def plan(name):
    cfg=b.read(D/'portfixed.json')[name]
    order=study.design(cfg['labels'],cfg.get('repeat',1),limit=cfg.get('limit'))
    return dict(name=name,base=cfg['labels'][0],order=order,window=cfg['window'],
                inputs=ports.identity(),temperature=55)
def spec(label,p):
    return dict(label=label,command=['/usr/bin/python3','-I','-B',Path(__file__).resolve(),'--child',label])
def evaluate(job,s,p):
    return validate_work(job,command(s['label']))
def validate_work(job,argv):
    x=json.loads(job['value'])
    need(x['argv']==argv,'work process')
    head,start,end,*rows,done=map(json.loads,x['value'].splitlines())
    need(head==dict(event='ready',mode='default',version=1) and start==dict(event='start') and
         end==dict(event='end')and done==dict(event='complete',checksum=17465344)
         and [q['blocks']for q in rows]==POINTS,'fixed work')
    t=cpu=0
    for row in rows:
        need(t<row['elapsed_ns']and cpu<row['thread_ns'],'milestones')
        t=row['elapsed_ns'];cpu=row['thread_ns']
    need(0<cpu<=t*1.015 and 0<t<=(job['end']-job['begin'])*1e9,'CPU timing')
    return dict(check=done['checksum'],rate=POINTS[-1]*1e9/t,cpu_s=cpu/1e9,work_s=t/1e9,
                first_ms=rows[0]['elapsed_ns']/1e6,init_s=job['end']-job['begin']-t/1e9)
if __name__=='__main__':
    if sys.argv[1:2]==['--child']and len(sys.argv)==3:child(sys.argv[2])
    else:study.cli()
