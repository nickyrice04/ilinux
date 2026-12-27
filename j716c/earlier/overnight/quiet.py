"""Temporary empty-workspace control for unattended AC comparisons in this visit only."""
from pathlib import Path
import os,select,signal,sys,time,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
import desktop as d
from guard import LOG,LIMIT,need
def hold(tag):
    need(re.fullmatch('[a-z0-9]{1,16}',tag),'bad label')
    ready=LOG/(tag+'.quiet')
    done=LOG/(tag+'.return')
    need(not ready.exists() and not done.exists(),'fresh name needed')
    with d.desktop() as (data,p):
        d.select_desktop(data,p,'B')
        try:
            # Confirm one unused assistant desktop and stop at any input.
            d.check_idle(p,.5)
            need(d.confirm(data,'B'),'unexpected desktop')
            d.display()
            with ready.open('x') as f:f.write(str(os.getpid()))
            print('Temporary workspace ready. Restore on input or end of trial.',flush=True)
            t=time.monotonic()
            while time.time()<LIMIT-20 and not done.exists():
                if p.poll() is not None or select.select([p.stdout],[],[],.5)[0]:
                    print('Idle ended.',flush=True)
                    break
                if time.monotonic()-t>=12:
                    need(d.confirm(data,'B'),'workspace changed')
                    d.display()
                    t=time.monotonic()
        finally:
            ready.unlink(missing_ok=True)
if __name__=='__main__':
    os.umask(0o077)
    def stop(*a):raise SystemExit(143)
    for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):signal.signal(sig,stop)
    hold(sys.argv[1])
