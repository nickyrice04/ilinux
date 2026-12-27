"""Run one local compilation at a time between measurements."""
import os, sys, signal, subprocess as sp, time
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import guard as g
import linux

def build(tag,args):
    g.check_lock()
    before,_=linux.ready(150)
    start, peak=time.monotonic(),0
    p=sp.Popen(args,cwd=HERE,start_new_session=True)
    try:
        while p.poll() is None:
            point=g.context()
            peak=max(peak,point['temp'])
            g.need(time.monotonic()-start<960,'build time limit')
            try:p.wait(timeout=.5)
            except sp.TimeoutExpired:pass
        g.need(p.returncode==0,tag+' build failed')
        g.need(linux.qualify()==before,'power policy changed')
        print(tag,'elapsed',round(time.monotonic()-start,2),'s, peak',peak,'°C',flush=True)
    finally:
        if p.poll() is None or p.returncode!=0:
            try:os.killpg(p.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:p.wait(timeout=7)
            except sp.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL)
                p.wait()
if __name__=='__main__':
    os.umask(0o077)
    def stop(*args):raise SystemExit(143)
    for sig in (signal.SIGTERM,signal.SIGHUP):signal.signal(sig,stop)
    commands={'greedy':['bash','greedy/build.sh'],
              'batch':['bash','batch/build.sh'],
              'micro':['bash','batch/micro.sh'],
              'away':['bash','../away/build.sh'],
              'vector':[sys.executable,'-I','-B','vector/build.py'],
              'gap':['bash','pause/build.sh'],
              'q8':['bash','q8/build.sh'],
              'tape':['bash','tape/build.sh'],
              'order':['bash','order/build.sh'],
              'media':['bash','media/build.sh']}
    for vk in ['original','trace','sleep','fence']:
        commands[vk]=[sys.executable,'-I','-B','vk/build.py',vk]
    with g.lock(),linux.exclusive():
        for tag in sys.argv[1:]:build(tag,commands[tag])
