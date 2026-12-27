"""Short, reversible measurements of a native reduce-motion hint at constant refresh rate."""
import contextlib, json, os, select, signal, statistics as st, subprocess as sp, sys, tempfile, time
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import control as c, meter as m
from trial import lease, need
SCHEMA='org.gnome.desktop.interface'
PROPERTY='enable-animations'
KEY='/org/gnome/desktop/interface/enable-animations'
def run(*cmd):
    return sp.check_output(cmd,timeout=4,text=True).strip()
def stored():
    return run('/usr/bin/dconf','read',KEY)
def current():
    return run('/usr/bin/gsettings','get',SCHEMA,PROPERTY)
def portal():
    return run('/usr/bin/busctl','--user','call','org.freedesktop.portal.Desktop',
        '/org/freedesktop/portal/desktop','org.freedesktop.portal.Settings','ReadOne','ss',SCHEMA,PROPERTY)
def reset():
    if stored()=='false':
        run('/usr/bin/gsettings','reset',SCHEMA,PROPERTY)
def guard():
    # Only ever undo this test's change from an unset key to false.
    # Exit on success marker. Undo on lost parent, interrupt or timeout.
    need(stored()=='' and current()=='true','unexpected initial state')
    print('ready',flush=True)
    if select.select([sys.stdin],[],[],42)[0] and sys.stdin.read(1)=='Y':return
    reset()
@contextlib.contextmanager
def quiet():
    need(stored()=='' and current()=='true','explicit user preference or other change')
    p=sp.Popen([sys.executable,'-I','-B','-u',__file__,'--guard'],stdin=sp.PIPE,stdout=sp.PIPE,
               start_new_session=True)
    try:
        need(select.select([p.stdout],[],[],5)[0] and p.stdout.readline()==b'ready\n','guard failed')
        run('/usr/bin/gsettings','set',SCHEMA,PROPERTY,'false')
        need(current()=='false' and stored()=='false','setting not applied')
        yield
        need(p.poll() is None and stored()=='false','guard expired or override')
    finally:
        try:
            reset()
            need(stored()=='' and current()=='true','motion preference did not reset')
            if p.poll() is None:p.stdin.write(b'Y')
        finally:
            p.stdin.close()
            p.stdout.close()
            need(p.wait(timeout=6)==0,'restore guard')
def activity():
    amounts={'chat':0,'display':0}
    for x in Path('/proc').glob('[0-9]*/stat'):
        try:
            data=x.read_bytes()
            a=data.index(b'(')
            b=data.rindex(b')')
            name=data[a+1:b]
            if name not in (b'ChatGPT',b'Hyprland'):continue
            fields=data[b+1:].split()
            amounts['display' if name==b'Hyprland' else 'chat']+=sum(map(int,fields[11:13]))
        except (FileNotFoundError,ProcessLookupError,PermissionError,ValueError):pass
    return amounts
def screen():
    q,=json.loads(run('/usr/bin/hyprctl','-j','monitors'))
    return [q[k] for k in ('name','width','height','refreshRate','scale','vrr','dpmsStatus')]
def main(sequence):
    os.umask(0o077)
    need(os.getuid()==os.geteuid()==1000 and sequence and set(sequence)<=set('AB') and
         len(sequence)<=10,'use an A/B sequence as the local user')
    def stop(*a):raise KeyboardInterrupt
    for sig in (signal.SIGTERM,signal.SIGHUP):signal.signal(sig,stop)
    need(stored()=='' and current()=='true' and portal()=='v b true','respect explicit setting')
    panel=int(m.PANEL.read_bytes())
    initial=screen()
    need(panel and int(m.POWER.read_bytes())==1 and initial[-1] and initial[0]=='eDP-1','unexpected screen or AC')
    out=Path(tempfile.mkdtemp(prefix='motion-',dir=D/'runs'))
    print(out,flush=True)
    prior=c.selection()
    data=[]
    with lease(), (out/'data.jsonl').open('x',buffering=1) as raw:
        for idx,code in enumerate(sequence):
            with (quiet() if code=='B' else contextlib.nullcontext()):
                before=m.counters()
                start=time.monotonic()
                obs=[]
                for i in range(1,109):
                    time.sleep(max(0,start+i*.25-time.monotonic()))
                    q,before=m.read(before,True)
                    need(q['ac'] and q['panel']==panel and 0<q['C']<74 and q['age']<3 and
                         c.selection()==prior,'measurement conditions changed')
                    if i==28:
                        base=activity()
                        expected='v b '+('true' if code=='A' else 'false')
                        need(portal()==expected and screen()==initial,'portal or display changed')
                    q.update(case=idx,code=code,sample=i)
                    print(json.dumps(q,separators=(',',':')),file=raw)
                    if i>28:obs.append(q)
                after=activity()
            deltas={k:(after[k]-v)/m.TICKS/20 for k,v in base.items()}
            need(min(deltas.values())>=0 and stored()=='' and current()=='true','activity or restore')
            sample=dict(case=idx,code=code,**deltas,
                        **{k:st.mean(x[k]for x in obs)for k in ('W','busy','C','heat_W','charge_A')},
                        pinned=st.mean(x['low']==x['high']for x in obs),
                        elevated=st.mean(x['high'][0]>1992 for x in obs))
            data.append(sample)
            print(code,*(f'{k}={v:.3f}'for k,v in sample.items() if k not in ('case','code')),flush=True)
    need(screen()==initial and stored()=='' and current()=='true' and portal()=='v b true','restore check')
    summary={code:{k:st.mean(x[k] for x in data if x['code']==code) for k in data[0] if k not in ('case','code')}
             for code in sorted(set(sequence))}
    report=dict(screen=initial,panel=panel,profile=prior,sequence=sequence,samples_per_case=80,
            seconds_per_case=20,settle_s=7,original='unset',restored=True,means=summary,rows=data)
    (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(summary)
if __name__=='__main__':
    if sys.argv[1:]==['--guard']:guard()
    elif len(sys.argv)==3 and sys.argv[1]=='--run':main(sys.argv[2])
    else:raise SystemExit('Expected --run ABBA')
