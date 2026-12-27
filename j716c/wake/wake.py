"""wake.py PART: the measuring half of live-wake.sh, which loads the module, holds the lab lock and undoes everything. Not for use on its own.
Settings compared: off (as today), wait (last CPU of the machine), groups (last CPU of each group), nopark (no module: a resting group keeps its clock), both (wait + nopark)."""
import json, os, re, shutil, signal, statistics as st, subprocess as sp, sys, threading, time
from pathlib import Path
H = Path(__file__).resolve().parent; RO = H.parent; sys.path.insert(0, str(RO / 'clock')); PART = sys.argv[1]; FAKE = os.environ['FAKE']; SU = os.environ['SU'].split(); QUICK = bool(FAKE) and not os.environ.get('LONG')
from quiet import settle; from burst_lib import PWR
NOMOD = bool(os.environ.get('NOMOD'))   # live-nopark.sh: no module is loaded, only off and nopark are compared
P = str(H / 'runs/nomod') if NOMOD else f'{FAKE}/sys/module/lastwait/parameters'; Q = f'{FAKE}/sys/devices/system/cpu'
#        max_us scope refill_ms latency limit
ARMS = dict(off=(0, 0, 15, 0), wait=(70, 0, 15, 0), groups=(70, 1, 15, 0), nopark=(0, 0, 15, 100), both=(70, 0, 15, 100), free=(70, 0, 1000, 0))
signal.signal(signal.SIGTERM, lambda *_: sys.exit(5)); T0 = time.time(); OUT = dict(part=PART, at=time.strftime('%F %T'), rehearsal=QUICK, arms=ARMS)
def pick(A): return ['off', 'nopark'] if NOMOD else A
def root(*c): return sp.run([*SU, *c], capture_output=True, text=True, check=True).stdout
def warned():
    r = [l for l in root('dmesg', '--level=emerg,alert,crit,err,warn').splitlines() if not re.search(os.environ['WARN'], l)]
    if len(r) > int(os.environ['WARN0']): print('STOP, new kernel warning:', *r[int(os.environ['WARN0']):][:5], sep='\n  '); sys.exit(6)
def arm(name, unlimited=False):
    m, scope, refill, lim = ARMS[name]; warned()
    # Waiting off first, then the rest, then on. Setting max_us also refills the time account and forgets what was learnt.
    root('sh', '-c', f'cd {P} && echo 0 > max_us && echo {scope} > scope && echo {1000 if unlimited else refill} > refill_ms && echo 1000 > bank_ms && echo {m} > max_us; for c in 0 6 12; do echo {lim} > {Q}/cpu$c/power/pm_qos_resume_latency_us; done')
def stats(): return {k: int(v) for k, v in (l.split() for l in Path(P, 'stats').read_text().splitlines())}
def used(a): b = stats(); return {k: b[k] - a[k] for k in b if b[k] != a[k]}
def parks():
    try: return sum(int(x) for x in re.findall(r'parks (\d+)', root('cat', '/sys/kernel/debug/apple-cpufreq/park')))
    except sp.CalledProcessError: return 0
def save(): f = H / f'runs/live-{PART}{"-rehearsal" if QUICK else ""}-{time.strftime("%H%M%S")}.json'; f.write_text(json.dumps(OUT) + '\n'); print('saved', f.relative_to(H))
mid = st.median

def speed():
    D = H / 'runs/tree'; F = H / 'runs/scratch.bin'; N = 200 if QUICK else 1000; D.mkdir(exist_ok=True); S = RO / 'versus/storbench'
    for i in range(N): (D / f'{i}.c').write_bytes(os.urandom(3000 + i % 9000))
    (D / 'hello.c').write_text('#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\nint main(void){puts("x");return 0;}\n'); sp.run([S, 'seqwrite', F, '-m', '256' if QUICK else '1024', '-b', '8192'], stdout=sp.DEVNULL, check=True); os.sync()
    def files():
        for i in range(N): fd = os.open(D / f'{i}.c', os.O_RDONLY); os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED); os.close(fd)
        t = time.perf_counter()
        for i in range(N): (D / f'{i}.c').read_bytes()
        return (time.perf_counter() - t) * 1e3
    def run(*c, n=5):
        v = []
        for _ in range(n): time.sleep(.08); t = time.perf_counter(); sp.run(c, stdout=sp.DEVNULL, stderr=sp.DEVNULL); v.append((time.perf_counter() - t) * 1e3)
        return mid(v)
    def pipe():
        c = sp.Popen(['cat'], stdin=sp.PIPE, stdout=sp.PIPE, bufsize=0); v = []
        for _ in range(80): time.sleep(.006); t = time.perf_counter(); c.stdin.write(b'x'); c.stdout.read(1); v.append((time.perf_counter() - t) * 1e6)
        c.stdin.close(); c.wait(); return mid(v)
    def reads(cpu): return json.loads(sp.run(['taskset', '-c', cpu, S, 'randread', F, '-b', '4', '-s', '0.5'], capture_output=True, text=True, check=True).stdout.splitlines()[0])['lat_us_p50']
    J = {f'{N} small files, first read, ms': files, '4 KiB read on CPU 13, us': lambda: reads('13'), '4 KiB read on any CPU, us': lambda: reads('0-17'), 'wake another program and back, us': pipe,
         'shell start, ms': lambda: run('bash', '-c', 'exit'), 'python start, ms': lambda: run('python3', '-Ic', 'pass'), 'git start, ms': lambda: run('git', '--version'), 'compile one file, ms': lambda: run('gcc', '-O2', '-c', str(D / 'hello.c'), '-o', '/dev/null')}
    A = pick(['off', 'wait', 'groups', 'nopark', 'both']); R = {k: {a: [] for a in A} for k in J}; W = {k: {a: [] for a in A} for k in J}; print('quiet', settle(), flush=True)
    try:
        arm('off'); [f() for f in J.values()]     # warm-up, not counted
        for n in range(1 if QUICK else 8 if NOMOD else 5):
            o = A if NOMOD else A[n % 5:] + A[:n % 5]
            for a in (o if n % 2 == 0 else o[::-1]):
                arm(a, True); time.sleep(.3)          # no energy limit here: what the wait can do. "waited" below shows what the limit has to allow for that.
                for k, f in J.items(): s = stats(); R[k][a].append(f()); W[k][a].append(used(s))
    finally: shutil.rmtree(D, ignore_errors=True); F.unlink(missing_ok=True)
    OUT.update(results=R, counts=W); print(f'{"middle of rounds":36}' + ''.join(f'{a:>16}' for a in A) + '   waited per job (wait)')
    for k in J:
        b = mid(R[k]['off']); print(f'{k:36}{b:16.2f}' + ''.join(f'{mid(R[k][a]):9.2f} {100 * (mid(R[k][a]) / b - 1):+5.0f}%' for a in A[1:]) + f'   {mid(w.get("waited_us", 0) for w in W[k][A[1]]) / 1e3:.1f} ms')
    pairs = {k: {a: [y / x - 1 for x, y in zip(R[k]['off'], R[k][a])] for a in A[1:]} for k in J}
    print('rounds in which it was faster than off: ' + '; '.join(f'{k.split(",")[0]} ' + '/'.join(f'{sum(d < 0 for d in pairs[k][a])}' for a in A[1:]) for k in J) + f'  of {len(R[k]["off"])} (order: wait/groups/nopark/both)')

def keys():
    """Key press to frame shown, in the private desktop of ../load (headless, nothing on the owner's screen)."""
    R = Path('/run/user/1000/wakelab'); L = RO / 'load/lab'; shutil.rmtree(R, ignore_errors=True); A = pick(['off', 'wait', 'nopark', 'both']); V = {a: [] for a in A}; S = H / 'runs'
    def scope(n, sl, cmd, **kw): return sp.Popen(['systemd-run', '--user', '--scope', '-q', '--collect', f'--unit=wakelab-{n}', f'--slice={sl}', '-p', 'MemoryMax=4G', '-p', 'MemorySwapMax=0', '-p', 'TasksMax=400', '--', *map(str, cmd)], **kw)
    comp = scope('comp', 'session.slice', [L / 'stack.sh', R], stdout=open(S / 'stack.out', 'w'), stderr=sp.STDOUT); app = None
    try:
        for _ in range(150):
            if (R / 'up').exists() and (R / 'up').stat().st_size: break
            time.sleep(.1)
        else: raise SystemExit('the private desktop did not start')
        app = scope('app', 'app.slice', [sys.executable, '-B', L / 'agent.py', R, S], stdin=sp.PIPE, stdout=sp.PIPE, text=True)
        def ask(c): app.stdin.write(c + '\n'); app.stdin.flush(); return json.loads(app.stdout.readline())
        app.stdout.readline(); time.sleep(1.5); ask('key 10'); print('quiet', settle(limit=1.0), flush=True)
        for n in range(1 if QUICK else 6):
            for a in (A if n % 2 == 0 else A[::-1]): arm(a); time.sleep(.4); s = stats(); V[a].append(dict(ask('key 24'), used=used(s)))
    finally:
        for u in ('app', 'comp'): sp.run(['systemctl', '--user', 'stop', f'wakelab-{u}.scope'], stderr=sp.DEVNULL)
        comp.wait()
    OUT['results'] = V
    for i, k in enumerate(('key reaches the program', 'program has drawn', 'frame shown (120 Hz)')):
        x = {a: sorted(t[i] for v in V[a] for t in v['key']) for a in A}; print(f'{k:26}' + ''.join(f'{a:>9} {mid(x[a]):6.2f} ms ({x[a][int(.95 * len(x[a]))]:.2f})' for a in A))
    print(f'middle (slowest twentieth), {len(x["off"])} keys each, lost: {sum(v["lost"] for a in A for v in V[a])}; run-queue wait of the compositor, ms per round:', {a: round(mid(v['wait']['comp'][1] for v in V[a]), 2) for a in A})

def blocks(A, secs, until, each):
    """Test blocks, each between two blocks of off. The difference is taken against the mean of both neighbours, so slow drift falls out."""
    A = pick(A); B = []; tests = [a for a in A if a != 'off']; i = 0; end = time.monotonic() + until
    def block(a):
        arm(a); time.sleep(1.2); s = stats(); k = parks(); c0 = [int(x) for x in Path('/proc/stat').read_text().split('\n')[0].split()[1:9]]; w = []; t0 = time.monotonic()
        while time.monotonic() - t0 < secs: w.append(int(PWR.read_text()) / 1e6); time.sleep(.1)
        dt = time.monotonic() - t0; c1 = [int(x) for x in Path('/proc/stat').read_text().split('\n')[0].split()[1:9]]; d = [y - x for x, y in zip(c0, c1)]
        B.append(dict(arm=a, W=st.fmean(w), quiet_W=sorted(w)[len(w) // 5], cores=round((sum(d) - d[3] - d[4]) / 100 / dt, 3), parks_s=round((parks() - k) / dt, 1), used=used(s), secs=round(dt, 2)))
    block('off')
    while time.monotonic() < end and each(): block(tests[i % len(tests)]); block('off'); i += 1
    OUT['blocks'] = B
    for a in tests:
        for f, n in (('W', 'mean'), ('quiet_W', 'quiet fifth')):
            d = [B[j][f] - (B[j - 1][f] + B[j + 1][f]) / 2 for j in range(1, len(B) - 1, 2) if B[j]['arm'] == a]
            if len(d) > 1: se = st.stdev(d) / len(d) ** .5; print(f'{a:7} {n:12} {mid(d):+6.3f} W (middle)  {st.fmean(d):+6.3f} +- {se:.3f} W  in {len(d)} blocks')
        x = [b for b in B if b['arm'] == a]; g = lambda k: sum(b['used'].get(k, 0) for b in x) / sum(b['secs'] for b in x)
        if x: print(f'        waited {g("waited_us") / 1e3:.2f} ms a second, {g("useless_us") / 1e3:.2f} of it useless, {g("waits"):.0f} waits; parks a second {mid(b["parks_s"] for b in x):.0f}')
    o = [b for b in B if b['arm'] == 'off']; print(f'off     {mid(b["W"] for b in o):.2f} W, other work {mid(b["cores"] for b in o):.2f} cores, parks a second {mid(b["parks_s"] for b in o):.0f}')
def how_it_sleeps(secs):
    if NOMOD: return
    root('sh', '-c', f'cd {P} && echo 0 > max_us && echo 0 > scope && echo 1 > dry && echo 70 > max_us'); time.sleep(.3); s = stats(); time.sleep(secs); u = used(s); root('sh', '-c', f'cd {P} && echo 0 > max_us && echo 0 > dry')
    OUT['sleeps_a_second'] = {k[7:]: round(v / secs) for k, v in u.items() if k.startswith('sleeps_')}; print('sleeps of the whole machine a second, by length in us:', OUT['sleeps_a_second'])
def rest(): print('quiet', settle(limit=.4), flush=True); how_it_sleeps(1 if QUICK else 6); blocks(['off', 'wait', 'nopark'], 1 if QUICK else 4, 12 if QUICK else 185, lambda: True)
def call():
    """An ordinary video call in software (VP9, 1280x720), sender and receiver on this Mac, recorded clip, no camera, microphone, network or window."""
    n = 26 if QUICK else 176; C = RO / 'camera/call'; prog = f'import sys; sys.path.insert(0, {str(C)!r}); import call; r = call.case("VP9:four-720:1500", {n}, 5, False, ["send1"], lambda a, b: print("mark", a, b, flush=True), lead=2, settle=3, drop=True); w = r["windows"]; print("call", r["done"].get("ok"), [s["fps"] for s in w[0]["streams"]] if w else None, flush=True)'
    p = sp.Popen([str(C / 'box.sh'), sys.executable, '-IB', '-c', prog], cwd=RO / 'camera', stdout=sp.PIPE, stderr=open(H / 'runs/call.err', 'w'), text=True); lines = []; live = threading.Event(); over = threading.Event()
    def follow():
        for l in p.stdout: lines.append(l.strip()); live.set() if l.startswith('mark send1 0') else over.set() if l.startswith('mark send1 1') else None
        over.set(); live.set()
    threading.Thread(target=follow, daemon=True).start()
    try:
        live.wait(45)
        if over.is_set() or not live.is_set(): raise SystemExit(f'the call did not start: {lines}')
        how_it_sleeps(1 if QUICK else 4); blocks(['off', 'wait', 'nopark', 'free'], 1 if QUICK else 4.5, n - (12 if QUICK else 18), lambda: not over.is_set()); over.wait(40); p.wait(20)
    finally:
        if p.poll() is None: p.terminate(); p.wait(10)
    OUT['call'] = lines; print('the call itself:', lines[-1] if lines else 'no word')
try: {'speed': speed, 'keys': keys, 'rest': rest, 'call': call}[PART]()
finally:
    root('sh', '-c', f'echo 0 > {P}/max_us; for c in 0 6 12; do echo 0 > {Q}/cpu$c/power/pm_qos_resume_latency_us; done'); OUT['seconds'] = round(time.time() - T0); save()
