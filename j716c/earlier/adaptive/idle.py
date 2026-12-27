"""Interleaved visible desktop controls. Uses the fixed, installed profiles only."""
import json, os, sys, statistics as st, tempfile, time, signal, argparse
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import control as c, meter as m, residency

# CPU counters for known parts of the visible desktop. Do not save process
# identifiers, window titles, arguments or the names of other applications.
APPS={b'ChatGPT':'client',b'Hyprland':'compositor',b'quickshell':'shell',
      b'pipewire':'audio',b'pipewire-pulse':'audio',b'wireplumber':'audio',
      b'codex':'assistant',b'codex-code-mode':'assistant'}
def counters():
    out={}
    for p in Path('/proc').iterdir():
        if not p.name.isdecimal():continue
        try:
            data=(p/'stat').read_bytes()
            name=data.split(b'(',1)[1].rsplit(b')',1)[0]
            if name not in APPS:continue
            fields=data.rsplit(b')',1)[1].split()
            out[(p.name,fields[19],APPS[name])]=int(fields[11])+int(fields[12])
        except (OSError,IndexError,ValueError):continue
    return time.monotonic(),out
def activity(start,end):
    t0,a=start
    t1,b=end
    totals={k:0 for k in sorted(set(APPS.values()))}
    for key in a.keys() & b.keys():
        totals[key[-1]]+=max(0,b[key]-a[key])
    return dict(elapsed=t1-t0,ticks_per_s=os.sysconf('SC_CLK_TCK'),cpu_ticks=totals)

def cpu_time():
    import subprocess as sp
    data={}
    for unit in ('eyelinux-cpu','ilinux-thermald'):
        raw=sp.check_output(['/usr/bin/systemctl','show',unit,'-p','MainPID,CPUUsageNSec,NRestarts'],
                            text=True,timeout=4)
        d={k:int(v)for k,v in (line.split('=',1)for line in raw.splitlines())}
        check(d['MainPID']>1,'inactive service')
        data[unit]=d
    return dict(t=time.monotonic(),services=data)

def check(test,reason):
    if not test:raise RuntimeError(reason)
def summarize(data):
    for name in sorted(set(x['mode'] for x in data)):
        rows = [x for x in data if x['mode']==name and x['dt']>=8]
        if len(rows)<2:continue
        print(name, len(rows), 'mean', *(f'{k}={st.mean(r[k] for r in rows):.3f}'
               for k in ('W','heat_W','input_W','charge_A','busy','top','C')),
              'lower %',round(100*st.mean(r['high'][0]<1900 for r in rows),2),
              'at max %',round(100*st.mean(r['low']==r['high'] for r in rows),2))

def choices():
    paths=[p for p in (c.WAKE,c.SINGLE,c.TIMING) if p.exists()]
    return dict(timing=c.timing(),single_mhz=c.single() if c.SINGLE.exists() else 0,
                wake=c.WAKE.exists() and c.WAKE.read_bytes()==b'1',
                controls={str(p):[p.read_text(),p.stat().st_mtime_ns,p.stat().st_ctime_ns]for p in paths})

def live(sequence, secs):
    os.umask(0o077)
    def stop(*_):raise KeyboardInterrupt
    signal.signal(signal.SIGHUP,stop)
    signal.signal(signal.SIGTERM,stop)
    start = c.selection()
    initial = choices()
    stamp = None
    panel = int(m.PANEL.read_text())
    check(panel and int(m.POWER.read_text()),'AC and panel required')
    out = Path(tempfile.mkdtemp(dir=D/'runs',prefix='idle-'))
    print(out,flush=True)
    old = m.counters()
    accounting=[]
    try:
        with (out/'data.jsonl').open('x',buffering=1) as f:
            for index,key in enumerate(sequence):
                check(choices()==initial,'CPU option changed')
                name = c.NAMES[key]
                if stamp is not None:check(c.MODE.stat().st_mtime_ns==stamp,'manual change')
                stamp = c.select(name)
                cpu=cpu_time()
                t = time.monotonic()
                rows=[]
                for i in range(1,secs*4+1):
                    if i==33:
                        apps=counters()
                        first=residency.read()
                    time.sleep(max(0,t+.25*i-time.monotonic()))
                    row,old=m.read(old,True)
                    check(row['ac'] and row['panel']==panel and row['age']<3 and row['C']<75,'desktop changed')
                    info=c.status()
                    check(c.MODE.stat().st_mtime_ns==stamp and info['profile']==key and
                          not any(row['events'].get(k,0) for k in ('hard','down','sensor-lost')),
                          'controller or thermal state changed')
                    row.update(mode=name,dt=row['t']-t,case=index,state=info['state'])
                    rows.append(row)
                    print(json.dumps(row,separators=(',',':')),file=f)
                last=residency.read()
                accounting.append(dict(code=key,before=cpu,after=cpu_time(),activity=activity(apps,counters()),
                                       residency=[first,last]))
                summarize(rows)
                sys.stdout.flush()
    finally:
        if stamp and c.MODE.stat().st_mtime_ns==stamp:c.select(start)
    check(c.selection()==start and choices()==initial,'missing restore or changed CPU option')
    (out/'accounting.json').write_text(json.dumps(dict(start=start,restored=c.selection(),cases=accounting,setup=initial,final=choices()),
                                                  indent=2)+'\n')
    (out/'complete').write_text(f'{sequence} {secs}\n')
    summarize([json.loads(r) for r in (out/'data.jsonl').read_text().splitlines()])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--run')
    p.add_argument('--seconds',type=int,default=26)
    p.add_argument('--report',type=Path)
    a=p.parse_args()
    if a.report:summarize([json.loads(line) for line in (a.report/'data.jsonl').read_text().splitlines()])
    if a.run:
        from trial import lease,preflight
        check(0<len(a.run)<=24 and set(a.run)<=set(c.NAMES) and 15<=a.seconds<=120,
              'use 15 to 120 seconds for each known profile')
        with lease():
            preflight()
            live(a.run,a.seconds)
