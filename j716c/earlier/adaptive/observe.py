"""Short local trace of controller requests, authorization age and cluster ceilings.
This read-only probe has higher sampling overhead. Exclude it from power comparisons.
"""
import argparse,json,time,os,tempfile,sys
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import meter as m,control as c
CLOCK=lambda:time.clock_gettime(time.CLOCK_BOOTTIME)
def freq(name):
    return [int((m.POL/f'policy{i}'/('scaling_'+name+'_freq')).read_bytes())//1000 for i in m.C]
def trace(seconds):
    os.umask(0o077)
    if not 2<=seconds<=100:raise RuntimeError('limited to 100 seconds')
    g=Path('/run/eyelinux-cpu')
    path=Path(tempfile.mkdtemp(dir=D/'runs',prefix='observe-'))/'trace.jsonl'
    print(path.parent,flush=True)
    start=CLOCK()
    with path.open('x')as f:
        while (t:=CLOCK())<start+seconds:
            s=json.loads((m.STATE/'thermal.json').read_bytes())
            if not int(m.POWER.read_bytes()) or s['die_c']>76:break
            light=json.loads((g/'light-ok').read_bytes())
            entry=[round(t,4),int((m.STATE/'request').read_bytes())//1000,s['requested_khz']//1000,
                   c.status()['state'],freq('min'),freq('max'),round(t-light[1],4),round(t-light[2],4),
                   s['die_c'],s['events'].get('up',0),round(time.time()-s['t'],4)]
            f.write(json.dumps(entry,separators=(',',':'))+'\n')
            time.sleep(max(0,t+.012-CLOCK()))
def report(path):
    rows=[json.loads(s)for s in (path/'trace.jsonl').read_bytes().splitlines()]
    head=0
    elevated=pinned=rejected=0
    for i,r in enumerate(rows):
        if r[1]<=2964:continue
        elevated+=1
        pinned+=int(max(r[4])>300)
        if r[2]<=2964:
            rejected+=1
            if i>head and r[7]>.2:
                print(r[:4],r[6:9],'neighbouring minima',
                      max(max(x[4])for x in rows[max(0,i-12):i+3]))
                head=i+12
    print(len(rows),'observations,',elevated,'extra requests,',pinned,'raised minima,',rejected,'lower responses')
    print(sorted(set(r[3]for r in rows)))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--seconds',type=int,default=38)
    p.add_argument('--report',type=Path)
    a=p.parse_args()
    if a.report:report(a.report)
    else:trace(a.seconds)
