"""Read the real counters and guard state. Only simulate requests in process memory."""
import resource, sys, time, json, collections
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import governor as g

def replay(f):
    rows = [json.loads(l) for l in f.read_text().splitlines()]
    out = {}
    for code in g.MODES:
        state = g.Demand()
        values = [state.choose(code,r['busy'],r['top'],r['low']==r['high'],r['C']) for r in rows]
        out[code.decode()] = dict(collections.Counter(values))
    print(f.name,out)
    return out

def shadow(duration):
    if not g.os.getuid(): raise SystemExit('ordinary users only')
    g.platform()
    assert g.balanced()
    assert 0<int(g.sensors().read_bytes())<70000
    p = g.Demand()
    now, end = g.CLOCK(),g.CLOCK()+duration
    old = g.counters()
    result = collections.Counter()
    while g.CLOCK()<end:
        time.sleep(max(0,old[0]+.2-g.CLOCK()))
        cur = g.counters()
        busy,top = g.utilization(old,cur)
        old = cur
        sample = json.loads(g.STATE.read_bytes())
        t = g.health(sample,time.time())
        target = p.choose(b'A',busy,top,g.pinned(),t)
        result[target]+=1
    cost = resource.getrusage(resource.RUSAGE_SELF)
    print('Duration, CPU seconds, simulated targets:',round(g.CLOCK()-now,2),
          round(cost.ru_utime+cost.ru_stime,4),result)
if __name__=='__main__':
    root = Path(__file__).resolve().parent
    for f in sorted((root/'runs').glob('desktop-*.jsonl')):
        replay(f)
    if len(sys.argv)==2: shadow(int(sys.argv[1]))
