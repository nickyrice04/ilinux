"""Install or reset the native reduced-motion preference. No added process or autostart."""
import os,sys,time,json
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import motion as m
from trial import lease,need
from desk_report import compute
from report import compute as replay
SAVE=D/'before/animations.json'
def apply():
    hint=compute(D/'runs/motion-p4mdh2iu')
    a,b=(hint['means'][k] for k in 'AB')
    need(b['W']<.8*a['W'] and b['floor300_pct']>90 and b['pinned_pct']<10,'check idle evidence')
    data=replay(D/'runs/combined-skguod2p')
    orig,active=(data['metrics'][k]for k in 'TH')
    need(all(active[k]<.9*orig[k] for k in ('s','J','equal_J')),'check fixed-work comparison')
    need(m.stored()=='' and m.current()=='true' and m.portal()=='v b true','explicit preference, leaving it alone')
    initial=m.screen()
    saved=dict(schema=m.SCHEMA,key=m.PROPERTY,raw='',effective=True,screen=initial)
    if not SAVE.exists():
        with SAVE.open('x')as f:json.dump(saved,f,indent=2)
    need(json.loads(SAVE.read_text())==saved,'inspect previous desktop settings')
    try:
        m.run('/usr/bin/gsettings','set',m.SCHEMA,m.PROPERTY,'false')
        time.sleep(.9)
        need(m.current()=='false' and m.stored()=='false' and m.portal()=='v b false' and
             initial==m.screen(),'desktop preference failed')
    except BaseException:
        m.reset()
        raise
    print('Reduced motion requested for supporting apps. Display mode unchanged.')
def undo():
    saved=json.loads(SAVE.read_bytes())
    need(saved['raw']=='' and saved['schema']==m.SCHEMA and saved['key']==m.PROPERTY,'unknown original')
    need(m.stored() in ('','false'),'another preference in use')
    m.reset()
    time.sleep(.8)
    need(m.stored()=='' and m.current()=='true' and m.portal()=='v b true','restore failed')
    print('Previous motion setting restored.')
if __name__=='__main__':
    os.umask(0o077)
    need(os.getuid()==os.geteuid()==1000,'normal user only')
    with lease():
        if sys.argv[1:]==['apply']:apply()
        elif sys.argv[1:]==['reset']:undo()
        else:raise SystemExit('choose apply or reset')
