"""The saved macOS jobs again on today's Linux: one busy core (131,072 blocks) with whole-Mac energy, and storage. AC, screen as it is."""
import glob, json, os, statistics as st, subprocess as sp, sys, threading, time
from pathlib import Path
P = next(Path(f) for f in glob.glob('/sys/class/hwmon/hwmon*/power*_label') if 'Total System' in Path(f).read_text()); P = Path(str(P).replace('_label', '_input'))
S = []; stop = False
def sample():
    while not stop: S.append((time.monotonic(), int(P.read_text()) / 1e6)); time.sleep(.1)
def joules(a, b):
    q = [(t, w) for t, w in S if a - .2 <= t <= b + .2]; return sum((t2 - t1) * (w1 + w2) / 2 for (t1, w1), (t2, w2) in zip(q, q[1:])) * (b - a) / (q[-1][0] - q[0][0])
def job(exe):
    p = sp.Popen([exe, *ARGS], stdin=sp.PIPE, stdout=sp.PIPE, text=True); assert 'ready' in p.stdout.readline()
    time.sleep(6); base = joules(time.monotonic() - 4, time.monotonic()) / 4
    p.stdin.write('go\n'); p.stdin.flush(); assert 'start' in p.stdout.readline(); a = time.monotonic(); p.stdout.readline(); b = time.monotonic()
    time.sleep(max(6, 15 - (b - a)) + .3); out, _ = p.communicate('done\n', timeout=3); assert p.returncode == 0
    return dict(s=b - a, J_plus6=joules(a, b + 6), J_15=joules(a, a + 15), before_W=base)
def disk(*a):
    o = sp.run(['./storbench', a[0], 'scratch.bin', *a[1:]], capture_output=True, text=True, timeout=60); return o.stdout.strip() or o.stderr.strip()
sys.path.insert(0, '/home/omarchy/Projects/eyelinux/parity/src')
from labkit import gated
import integers
full = gated.command('H'); i = next(k for k, x in enumerate(full) if x == str(gated.BINARY)); ARGS = full[i + 1:]
exes = dict(original=str(gated.BINARY), m5=str(integers.check('first', 'original-m5')[0]))
threading.Thread(target=sample, daemon=True).start(); res = dict(at=time.time(), args=ARGS, jobs=[], disk=[])
for k in ('original', 'm5', 'm5', 'original', 'original', 'm5'):
    r = dict(kind=k, **job(exes[k])); res['jobs'].append(r); print({x: round(y, 3) if isinstance(y, float) else y for x, y in r.items()}, flush=True)
if '--disk' in sys.argv:
    try:
        for n in range(3):
            for a in (('seqwrite', '-m', '1024', '-b', '8192'), ('seqread', '-b', '8192'), ('seqread', '-b', '8192', '-t', '4'), ('randread', '-b', '4', '-s', '2'), ('randread', '-b', '4', '-t', '8', '-s', '2'), ('randread', '-b', '16', '-s', '2'), ('syncwrite', '-b', '4', '-s', '2')):
                o = disk(*a); res['disk'].append((a, o)); print(' '.join(a), '|', o.replace('\n', ' ; ')[:200], flush=True)
    finally: Path('scratch.bin').unlink(missing_ok=True)
stop = True; Path(f'one-{int(time.time())}.json').write_text(json.dumps(res))
for k in exes: v = [r for r in res['jobs'] if r['kind'] == k]; print(k, {x: round(st.median(r[x] for r in v), 2) for x in ('s', 'J_plus6', 'J_15', 'before_W')})
