"""Read-only, short trace around the installed services' decisions during a monitored job."""
import sys,os,json,subprocess as sp,time,tempfile
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import meter as m
import control as c
def run():
    os.umask(0o077)
    folder=Path(tempfile.mkdtemp(prefix='transitions-',dir=D/'runs'))
    print(folder,flush=True)
    start=time.monotonic()
    thermal=m.STATE/'thermal.json'
    receipt=c.SUMMARY.with_name('light-ok')
    with (folder/'states.jsonl').open('x',buffering=1) as out:
        p=sp.Popen([sys.executable,'-I','-B','-u',str(D/'mixed.py'),'H1'],stdin=sp.DEVNULL)
        try:
            while p.poll() is None and time.monotonic()<start+83:
                t=time.clock_gettime(time.CLOCK_BOOTTIME)
                s=json.loads(c.SUMMARY.read_bytes())
                x=json.loads(thermal.read_bytes())
                now=time.time()
                try:proof=json.loads(receipt.read_bytes())
                except FileNotFoundError:proof=[0,-1,-1]
                sample=dict(t=t,ts=now,mode=s['profile'],state=s['state'],wanted=s['request_khz']//1000,
                    age=round(now-x['t'],3),actual=x['requested_khz']//1000,cap=x['cap_khz']//1000,
                    C=x['die_c'],assist=x['fan_assist']['status'],events=x['events'],low=m.freq('min'),high=m.freq('max'),
                    light=proof,ac=int(m.POWER.read_bytes()),panel=int(m.PANEL.read_bytes()))
                print(json.dumps(sample,separators=(',',':')),file=out)
                time.sleep(.005)
            status=p.wait(timeout=20)
        finally:
            if p.poll() is None:
                p.terminate()
                p.wait(timeout=10)
    print('worker status',status)
    return status
if __name__=='__main__':raise SystemExit(run())

