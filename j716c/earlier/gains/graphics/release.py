"""Verify the candidate launcher with fixed CPU work and paced D3D12.
Only measured binaries, no network or user files. The desktop is never captured.
"""
import os,sys,json,subprocess as sp
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import finite, hybrid, nextbox, ports
TAG='candidate'
WRAPPER=D.parent/'tools/eyelinux-x64'
BINARY='728b11e49b036354fade0d16e24b22bb0dd1796bdfae1cb11702497304ca4196'
VECTORS='43b323415257750244d9a81a7b79130547c5a1620139e6faeffc466bdaa8595e'
UPSTREAM='973be01b65f7147ba46d1530fac7ee43cab3c7ed34cf348023582044958661e4'
def proof():
    v=b.read(b.RUNS/'vectors.json')
    u=b.read(b.RUNS/'upstream-check.json')
    manifest=nextbox.check_build()
    need(b.sha(b.RUNS/'vectors.json')==VECTORS and b.sha(b.RUNS/'upstream-check.json')==UPSTREAM
         and manifest['executable']==BINARY and manifest==v['nextbox']==u['build']and
         ports.identity()==v['existing']==u['inputs'],'binary inputs')
    cases=[c for k,c in v['cases'].items()if k.startswith('new-')]
    need(len(cases)==5 and all(c['cases']==1104 and not c['errors']for c in cases)and
         len(u['cases'])==6 and all(r['correct']for r in u['cases']),'wrong integer result')
    need(os.access(WRAPPER,os.X_OK)and not WRAPPER.is_symlink(),'wrapper')
    return dict(commit=nextbox.PIN,executable=BINARY,wrapper=b.sha(WRAPPER),vectors=VECTORS,upstream=UPSTREAM,
                caller=b.sha(__file__),fixed=b.sha(finite.__file__))
def replace(argv):
    cmd=list(argv)
    i=cmd.index(str(ports.BOX))-1
    need(cmd[i]=='--ro-bind' and cmd[i+2]=='/box64' and '/box64'in cmd[i+3:],'wrong guest command')
    cmd[i:i+3]=['--ro-bind',str(WRAPPER),'/tool/eyelinux-x64','--ro-bind',str(nextbox.BIN),'/tool/bin/box64',
                '--symlink','/tool/eyelinux-x64','/box64']
    return cmd
def cpu(label):
    if label=='arm':return finite.command('arm')
    need(label in ('box','box-avx'),'x86 target')
    return replace(finite.command(label))
def child(label):
    argv=cpu(label)
    r=sp.run(argv,input=b'go\ndone\n',stdout=sp.PIPE,timeout=30,check=True)
    print(b.compact(dict(value=r.stdout.decode('utf8'),argv=argv)))
def plan(name):
    meta=proof()
    if name=='fixed':
        return dict(name=name,inputs=meta,order=study.design(['arm','box','box-avx'],limit=4),
                    base='arm',window=21,temperature=55)
    need(name=='paced','unknown test')
    meta.update(d3d=hybrid.identity())
    return dict(name=name,inputs=meta,order=study.design(['arm-packed','box-packed'],repeat=2),
                base='arm-packed',args=[8192,8,960,120],window=18,temperature=54)
def spec(label,p):
    if p['name']=='fixed':
        return dict(label=label,command=['/usr/bin/python3','-I','-B',Path(__file__).resolve(),'--child',label])
    s=hybrid.spec(label,p)
    if label=='box-packed':s['command']=replace(list(map(str,s['command'])))
    return s
def evaluate(job,s,p):
    if p['name']=='fixed':return finite.validate_work(job,cpu(s['label']))
    return hybrid.evaluate(job,s,p)
def qualified():
    # Re-evaluate both comparisons from the recorded raw logs. Do not treat
    # a successful exit or an old result from the withdrawn package as proof.
    for test,stem in [('fixed','final-x86-cpu'),('paced','final-x86-gpu')]:
        folder=Path((b.RUNS/(stem+'.txt')).read_text().splitlines()[0])
        need(folder.resolve().parent==b.RUNS and folder.name.startswith('candidate-'+test+'-')
             and (folder/'report.json').is_file(),'acceptance reports')
        result=study.report(sys.modules[__name__],folder)
        need(result['name']==test and len(result['order'])==4,'trial')
        if test=='fixed':
            need(all(c['stats']['check']==17465344 for c in result['cases']),'work checksum')
        else:
            need(all(c['stats']['late']==0 for c in result['cases']),'paced check')
if __name__=='__main__':
    if sys.argv[1:2]==['--child']and len(sys.argv)==3:child(sys.argv[2])
    else:study.cli()
