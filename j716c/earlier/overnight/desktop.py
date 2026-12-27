"""AC check of an exposed assistant window vs an empty desktop on this one Mac.

No screen contents, IDs, titles, inputs, processes or window locations recorded.
No window moves or client settings. Restore the exact desktop on first activity.
"""
import json, os, re, select, signal, subprocess as sp, sys, time
from contextlib import contextmanager
from pathlib import Path
from statistics import median
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from experiments import ORDER, panel, save, g, need, RAW, LOG, windows, linux
from measure import Session, interrupted, clock
CTL='/usr/bin/hyprctl'

def read(item):
    return json.loads(sp.check_output([CTL,'-j',item],stderr=sp.DEVNULL,timeout=1))

def eligible():
    w=read('activeworkspace')
    win=read('activewindow')
    return (w['id']>0 and w['id']<=10 and w['windows']==1 and not w['hasfullscreen'] and
            win.get('workspace',{}).get('id')==w['id'] and
            bool(re.search('chatgpt|codex',win.get('class','').lower())) and
            win.get('mapped') and not any(win.get(k) for k in ('grouped','fullscreen','floating','hidden','pinned')))

def display():
    mon,=read('monitors')
    need(mon['name'].startswith('eDP-') and mon['specialWorkspace']['id']==0 and
         (mon['width'],mon['height'],mon['scale'],mon['refreshRate'],mon['dpmsStatus'])==(3456,2234,2,120,True),'display changed')
    need(g.COHORT=='awake','awake session only')
    idle=json.loads(sp.check_output(['/usr/bin/omarchy-shell','idle','status'],timeout=3)) if Path('/usr/bin/omarchy-shell').exists() else json.loads(sp.check_output(['omarchy-shell','idle','status'],timeout=3))
    need(idle.get('stayAwake') is True,'respect change of idle policy')
    g.check_lock()
    g.context()

def prepared():
    display()
    need(eligible(),'require one normal assistant window on the current workspace')
    need(all(not w.get('onCreatedEmpty') or w['workspaceString'].startswith('special:') for w in read('workspacerules')),
         'automatic actions on regular workspaces')
    old=read('activeworkspace')['id']
    original=read('activewindow')
    used={w['id'] for w in read('workspaces')}
    alt=next((k for k in range(2,10) if k not in used),None)
    need(alt,'no spare numbered desktop')
    return old,alt,original['address'],original['size']

def switch(num):
    # The same focus action as Omarchy's Super+number. Never type keys.
    need(type(num)==int and 1<=num<=10,'unexpected desktop')
    text='hl.dispatch(hl.dsp.focus({ workspace = "'+str(num)+'" }))'
    raw=sp.check_output([CTL,'eval',text],timeout=2,stderr=sp.DEVNULL)
    need(raw.strip()==b'ok','workspace switch declined')

def confirm(data,state):
    old,alt,address,size=data
    w=read('activeworkspace')
    if state=='B':
        return w['id']==alt and w['windows']==0
    if w['id']!=old or w['windows']!=1:return False
    win=read('activewindow')
    return win.get('address')==address and win.get('size')==size

def restore(data):
    # Never pull the user back from another occupied workspace.
    if confirm(data,'B'):
        switch(data[0])
        end=clock()+2
        while clock()<end and not confirm(data,'A'):time.sleep(.05)
    need(confirm(data,'A'),'active desktop changed during the trial')

def check_idle(p,timeout=0):
    need(p.poll() is None and not select.select([p.stdout],[],[],timeout)[0],'activity or inhibitor, stop')

@contextmanager
def inactive():
    exe=HERE/'lab/inactive'
    p=sp.Popen([exe,'--dry-run','--timeout','20'],stdout=sp.PIPE,stderr=sp.DEVNULL,bufsize=0)
    try:
        # This is only the compositor idle event, never keyboard or pointer data.
        end=clock()+35
        while clock()<end:
            if not select.select([p.stdout],[],[],1)[0]:continue
            line=p.stdout.readline()
            need(line and b'Resumed' not in line,'no uninterrupted inactivity')
            if b'Idle, skipped' in line:break
        else:raise RuntimeError('no compositor idle event')
        check_idle(p)
        yield p
    finally:
        if p.poll() is None:p.terminate()
        p.wait(timeout=4)
        p.stdout.close()

@contextmanager
def desktop():
    data=prepared()
    with inactive() as p:
        display()
        need(confirm(data,'A') and eligible(),'desktop in use')
        try:
            yield data,p
        finally:
            restore(data)
            print('Original assistant geometry and focus verified.',flush=True)

def select_desktop(data,p,state):
    check_idle(p)
    if confirm(data,state):return None
    need(confirm(data,'B' if state=='A' else 'A'),'unexpected desktop state')
    if state=='B':
        need(not any(w['id']==data[1] for w in read('workspaces')),'spare desktop in use')
        need(eligible(),'additional window or prompt')
    check_idle(p)
    start=clock()
    switch(data[0 if state=='A' else 1])
    while clock()<start+2:
        if confirm(data,state):return (clock()-start)*1000
        check_idle(p,.05)
    raise RuntimeError('workspace did not settle')

def usage():
    # Short-lived aggregate time on CPU. Keep no process identifiers.
    ticks={'assistant':0,'compositor':0,'shell':0}
    for folder in Path('/proc').iterdir():
        if not folder.name.isdigit():continue
        try:
            name=(folder/'comm').read_text().rstrip().lower()
            group={'chatgpt':'assistant','codex':'assistant','hyprland':'compositor','quickshell':'shell'}.get(name)
            if group:
                fields=(folder/'stat').read_text().rsplit(')',1)[-1].split()
                ticks[group]+=int(fields[11])+int(fields[12])
        except (OSError,UnicodeError):continue
    return ticks

def measure(label):
    dest=RAW/f'{label}-desktop'
    meter=[sys.executable,'-I','-B',g.MATCH/'linux_meter.py','--count','0','--interval-ms','1000']
    cpu={}
    with interrupted(),desktop() as (data,p):
        before,_=linux.ready()
        with Session(dest,meter,deadline=time.time()+370,interval_ms=1000) as s:
            s.mark('env',**before)
            s.mark('plan',name='desktop')
            def wait(duration):
                end=clock()+duration
                while clock()<end:
                    check_idle(p)
                    s.wait(min(.25,max(.001,end-clock())))
            for i,k in enumerate(ORDER,1):
                name=f'{k}-{i}'
                ack=select_desktop(data,p,k)
                wait(8)
                need(confirm(data,k),'desktop no longer selected')
                display()
                prior=usage()
                start=s.mark('launch',name=name,gate=False,tail=0)
                wait(25)
                finish=clock()
                final=usage()
                s.mark('done',name=name,start=start,end=finish,tail=0)
                need(confirm(data,k),'interrupted')
                cpu[name]={f'{group}_percent':100*(v-prior[group])/os.sysconf('SC_CLK_TCK')/(finish-start)
                           for group,v in final.items()}
                cpu[name]['focus_ms']=ack
                need(min(v for k,v in cpu[name].items() if k.endswith('_percent'))>=0,'process exited')
            wait(2)
            after=linux.qualify()
            need(before==after,'environment changed')
            s.mark('env',**after)
    jobs=windows.report(dest)
    rows=[dict(name=n,**cpu[n],**w) for n,w in jobs.items()]
    need(len(rows)==8 and ''.join(r['name'][0] for r in rows)==ORDER,'order mismatch')
    summary={k:{field:median(r[field] for r in rows if r['name'][0]==k)
                for field in ('system_W','PDBR_median','PHPC_median','assistant_percent','compositor_percent','shell_percent')}
             for k in 'AB'}
    save(dest,dict(conditions=panel(dest),rows=rows,medians=summary))
    print(json.dumps(summary,indent=2))

if __name__=='__main__':
    os.umask(0o077)
    def stop(*args):raise SystemExit(143)
    for sig in (signal.SIGTERM,signal.SIGHUP):signal.signal(sig,stop)
    if sys.argv[1]=='--check':
        prepared()
        print('Preflight passed. Workspace unchanged.')
    elif sys.argv[1]=='_worker':
        with linux.exclusive():measure(sys.argv[2])
    else:
        label=sys.argv[1]
        need(re.fullmatch('[a-z0-9-]+',label) and not (RAW/(label+'-desktop')).exists(),'need fresh label')
        with g.lock(),(LOG/f'{label}-desktop.trace').open('x') as trace:
            g.run([sys.executable,'-I','-B',__file__,'_worker',label],trace)
