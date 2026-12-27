"""Whole-laptop power of sending video in a call, in software. One call; sending is paused, on, on, paused. Reads sensors only.
usage: power.py OUT.json CASE SECONDS   (inside box.sh)"""
import json, statistics as st, sys, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import call
rd = lambda p: Path(p).read_text().strip()
# The same sensor as battery/meters.py, which found it within 2% of the battery's own current.
HW = next(p for p in Path('/sys/class/hwmon').glob('hwmon*') if (p/'name').read_text().strip() == 'macsmc_hwmon')
SYS = next(p for p in HW.glob('power*_label') if rd(p) == 'Total System Power'); SYS = SYS.with_name(SYS.name.replace('_label', '_input'))
PS = Path('/sys/class/power_supply'); BL = Path('/sys/class/backlight/apple-panel-bl')
def busy(): f = [int(x) for x in Path('/proc/stat').read_text().split('\n', 1)[0].split()[1:9]]; return (sum(f)-f[3]-f[4])/call.TICK
def state(): return dict(plugged=rd(PS/'macsmc-ac/online') if (PS/'macsmc-ac/online').exists() else None, battery=rd(PS/'macsmc-battery/status'), screen='/'.join(rd(BL/n) for n in ('brightness', 'max_brightness')))
out, spec, secs = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3]); rows, edges, stop = [], {}, threading.Event()
def log():
    while not stop.is_set(): rows.append((time.monotonic(), int(rd(SYS))/1e6)); stop.wait(.2)
def tick(name, edge):
    edges[name, edge] = (time.monotonic(), busy())
    print(f"  {'sending' if name.startswith('send') else 'paused '} {'starts' if not edge else 'done'}", flush=True)
before = state(); t = threading.Thread(target=log); t.start()
try: r = call.case(spec, secs, 5, False, ['rest1', 'send1', 'send2', 'rest2'], tick, lead=8, settle=5, drop=True)  # start-up fades first; the receiver does not decode
finally: stop.set(); t.join()
w = {}
for n in ('rest1', 'send1', 'send2', 'rest2'):
    if (n, 1) not in edges: continue
    (a, x), (b, y) = edges[n, 0], edges[n, 1]; v = [p for q, p in rows if a <= q <= b]; c = next(z for z in r['windows'] if z['name'] == n)
    w[n] = dict(watts_mean=round(st.mean(v), 3), watts_median=round(st.median(v), 3), watts_sd=round(st.pstdev(v), 3), samples=len(v), browser_cores=c['cores'], other_cores=round((y-x)/(b-a)-c['cores'], 2))
res = dict(what='call power, software encoding', case=spec, started=time.strftime('%F %T'), before=before, after=state(), ok=r['done'].get('ok') and len(w) == 4, windows=w, call=r)
if res['ok']:
    d = [w['send1']['watts_median']-w['rest1']['watts_median'], w['send2']['watts_median']-w['rest2']['watts_median']]
    drift = abs(w['rest1']['watts_median']-w['rest2']['watts_median']); noisy = max(x['other_cores'] for x in w.values())
    res.update(sending_costs_watts=round(st.mean(d), 2), each=[round(x, 2) for x in d], paused_drift_watts=round(drift, 2), usable=drift < 1 and noisy < .35 and before == res['after'])
    print(f"\n{spec}: sending adds {st.mean(d):.2f} W (two halves {d[0]:.2f}, {d[1]:.2f}); paused moved {drift:.2f} W; busiest other work {noisy} cores\n" + ('Usable.' if res['usable'] else 'NOT usable: something else was running or the screen or charger changed. Run it again when quiet.'))
else: print('FAILED:', r['done'].get('error'))
out.write_text(json.dumps(res, indent=1)+'\n'); print('saved', out); sys.exit(0 if res['ok'] else 1)
