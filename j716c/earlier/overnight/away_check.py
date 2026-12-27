"""Exercise an opt-in one-minute quiet session and check the return to the same window."""
import os,sys,subprocess as sp,time,signal
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import desktop as d
import guard as g
from guard import need

def run(app):
    need(not os.getenv('LAB_QUIET'),'end the lab workspace before this check')
    need(app.read_bytes()==(HERE.parent/'away/eyelinux-away').read_bytes(),'unexpected CLI')
    with g.lock():
        data=d.prepared()
        g.context()
        p=sp.Popen([app,'--minutes','1','--after','15'],stdout=sp.PIPE,stderr=sp.STDOUT)
        first=last=None
        start=time.monotonic()
        try:
            while p.poll() is None:
                t=time.monotonic()
                need(t-start<115,'idle session timeout')
                g.context()
                if d.confirm(data,'B'):
                    if first is None:first=t
                    last=t
                try:p.wait(timeout=1)
                except sp.TimeoutExpired:pass
            status=p.stdout.read()
            need(p.returncode==0 and b'Returned to the original workspace.' in status,'idle helper return')
            need(first is not None and 54<(last-first)<66,'incomplete hold')
            need(d.confirm(data,'A') and d.eligible(),'window verification')
            d.display()
            print('The same window, focus and geometry returned. Empty workspace seen for',
                  round(last-first,1),'seconds.',flush=True)
        finally:
            if p.poll() is None:
                p.terminate()
                p.wait(timeout=7)
            p.stdout.close()
            if d.confirm(data,'B') and any(x['id']==data[0] and x['windows']==1
                    and x['lastwindow']==data[2] for x in d.read('workspaces')):
                d.restore(data)
if __name__=='__main__':
    def stop(*a):raise SystemExit(143)
    for sig in (signal.SIGHUP,signal.SIGTERM):signal.signal(sig,stop)
    run((HERE.parent/'away/eyelinux-away') if sys.argv[1:]==['--staged'] else Path.home()/'.local/bin/eyelinux-away')
