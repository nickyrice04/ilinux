"""Read-only local measurement. No window titles, keystrokes or application data."""
import os, json, time, sys, statistics, argparse, math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CPU = Path('/sys/devices/system/cpu')
POL = CPU / 'cpufreq'
HW = next(p for p in Path('/sys/class/hwmon').glob('hwmon*')
          if (p/'name').read_text().strip() == 'macsmc_hwmon')
POWER = Path('/sys/class/power_supply/macsmc-ac/online')
PANEL = Path('/sys/class/backlight/apple-panel-bl/actual_brightness')
STATE = Path('/run/ilinux-cpu')
GPU = Path('/sys/class/drm/card0/device/agx_stats')
C = (0, 6, 12)
assert (HW/'power1_label').read_text().strip() == 'Total System Power'
assert (HW/'temp7_label').read_text().strip() == 'TCMb'
TICKS = os.sysconf('SC_CLK_TCK')

def counters():
    with open('/proc/stat','rb') as f:
        data = []
        for n in range(19):
            a = f.readline().split()
            if a[0] != (b'cpu' if not n else b'cpu%d' % (n-1)):
                raise RuntimeError('unexpected topology')
            data.append(sum(int(a[i]) for i in (1,2,3,6,7)))
    return time.monotonic(), data

def load(prev, cur):
    elapsed = (cur[0]-prev[0])*TICKS
    vals = [(b-a)/elapsed for a,b in zip(prev[1],cur[1])]
    return vals[0], max(vals[1:]), [sum(vals[1+i:7+i]) for i in C]

def freq(name):
    return [int((POL/f'policy{i}/scaling_{name}_freq').read_text())//1000 for i in C]

def read(prev=None, gpu=False):
    c = counters()
    busy, top, groups = load(prev,c) if prev else (0,0,[0]*3)
    d = json.loads((STATE/'thermal.json').read_text())
    row = dict(t=c[0], busy=round(busy,3), top=round(top,3), groups=[round(x,3) for x in groups],
               W=int((HW/'power1_input').read_text())/1e6, C=int((HW/'temp7_input').read_text())/1000,
               ac=int(POWER.read_text()), panel=int(PANEL.read_text()), request=int((STATE/'request').read_text())//1000,
               applied=d['requested_khz']//1000, temp=d['die_c'], age=round(time.time()-d['t'],3),
               events=d['events'], fans=d['fans_rpm'], cur=freq('cur'), low=freq('min'), high=freq('max'))
    if gpu:
        g = dict(line.split()[:2] for line in GPU.read_text().splitlines() if len(line.split())>=2)
        row.update(pstate=int(g['pstate']) if g.get('pstate','').isdigit() else None,
                   gpu_ns=int(g['busy_ns']) if g.get('busy_ns','').isdigit() else None,
                   heat_W=int((HW/'power2_input').read_text())/1e6,
                   input_W=int((HW/'power3_input').read_text())/1e6,
                   charge_A=int(Path('/sys/class/power_supply/macsmc-battery/current_now').read_text())/1e6)
    return row,c

def monitor(seconds, file, hz=5, gpu=False):
    begin = time.monotonic()
    prev = counters()
    with file.open('x',buffering=1) as out:
        for n in range(1, int(seconds*hz)+1):
            time.sleep(max(0,begin+n/hz-time.monotonic()))
            row,prev = read(prev,gpu)
            print(json.dumps(row,separators=(',',':')),file=out)

def summary(file):
    data = [json.loads(x) for x in file.read_text().splitlines()]
    print(file.name, len(data),'samples')
    for b in sorted({(x['ac'],x['panel'],x['low']==x['high']) for x in data}):
        sub = [x for x in data if (x['ac'],x['panel'],x['low']==x['high'])==b]
        print('AC, panel, pinned', b, len(sub), 'samples')
        for k in ['W','busy','top','C','pstate']:
            if k not in sub[0]: continue
            v = sorted(x[k] for x in sub if x[k] is not None)
            if not v: continue
            print(k, 'avg',round(statistics.mean(v),3),'p10/50/90/99/max',*(round(v[round(r*(len(v)-1))],3) for r in (.1,.5,.9,.99,1)))
    # The counter can stay flat across checked GPU dispatches. Its change
    # is a diagnostic of the counter, not a utilization or power estimate.
    if any('gpu_ns' in x for x in data):
        vals=[x['gpu_ns'] for x in data if x.get('gpu_ns') is not None]
        changes=sum(a!=b for a,b in zip(vals,vals[1:]))
        print('AGX counter changes across the full trace',changes,'with',len(vals),
              'readings. Utilization unknown.')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('--run',type=int)
    p.add_argument('--gpu',action='store_true')
    args=p.parse_args()
    if args.run: monitor(args.run,args.path,gpu=args.gpu)
    summary(args.path)
