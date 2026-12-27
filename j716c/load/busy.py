#!/usr/bin/env python3
"""busy.py LABEL LOAD...: everyday actions in a private desktop, idle against busy. Run under ../lab.lock.
Options: --rounds N, --order IBBI, --policy NAME (see policy.py), --page (browser page instead of the small actions).
Starts only its own scopes, in its own slices that sit where session.slice and app.slice sit. Changes no setting. Raw rows go to runs/LABEL.jsonl."""
import argparse, json, os, signal, subprocess as sp, sys, threading, time
from pathlib import Path
# The runtime directory holds sockets and small logs only. Socket paths must stay under 108 characters.
# LAB_NAME and LAB_FILES give a test its own units, slices, runtime folder and files. The defaults are shared by everyone who runs this under the lock.
H = Path(__file__).resolve().parent; N = os.environ.get('LAB_NAME', 'load'); S = Path(os.environ.get('LAB_FILES', H / 'scratch')).resolve(); R = Path(f'/run/user/1000/{N}lab'); sys.path[:0] = [str(H / 'lab'), str(H.parent / 'clock')]
from quiet import settle; from burst_lib import HOT, PWR, POL
import policy
UG = Path('/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service')
def scope(unit, slice_, cmd, mem, tasks=400, props=(), **kw):
    return sp.Popen(['systemd-run', '--user', '--scope', '-q', '--collect', f'--unit={unit}', f'--slice={slice_}', '-p', f'MemoryMax={mem}', '-p', 'MemorySwapMax=0', '-p', f'TasksMax={tasks}',
                     *[x for p in props for x in ('-p', p)], '--', *map(str, cmd)], **kw)
def stop(unit): sp.run(['systemctl', '--user', 'stop', unit + '.scope'], stderr=sp.DEVNULL)
def meminfo(): return {k: int(v.split()[0]) for k, v in (l.split(':') for l in open('/proc/meminfo'))}
def psi(p): return {l.split()[0]: int(l.rsplit('total=', 1)[1]) / 1e3 for l in open(p)}
def disk(): x = next(l.split() for l in open('/proc/diskstats') if l.split()[2] == 'nvme0n1'); return dict(rd_mb=int(x[5]) / 2048, wr_mb=int(x[9]) / 2048, flushes=int(x[18]), flush_ms=int(x[19]))
def cap(): return int((POL[2] / 'scaling_max_freq').read_text()) // 1000
def wait_ready():
    """quiet, cool, and the heat limit back to full: after a 110 C trip the ceiling takes a while to climb from 2 GHz"""
    end = time.monotonic() + 45
    while cap() < 4300 and time.monotonic() < end: time.sleep(.5)
    return [*settle(limit=1.2, hot=66, wait=25), cap()]
class Sampler(threading.Thread):
    def __init__(s): super().__init__(daemon=True); s.rows = []; s.on = threading.Event(); s.quit = False; s.start()
    def run(s):
        while not s.quit:
            m = meminfo(); s.rows.append((time.monotonic(), m['Dirty'] / 1024, m['Writeback'] / 1024, int(HOT.read_text()) / 1e3, [int((p / 'scaling_cur_freq').read_text()) // 1000 for p in POL], int(PWR.read_text()) / 1e6, cap()))
            if m['MemAvailable'] < 40 << 20: stop(f'{N}lab-load'); print('STOP: memory below 40 GB', flush=True); os._exit(9)
            time.sleep(.2)
    def cut(s, a, b):
        r = [x for x in s.rows if a <= x[0] <= b]; mean = lambda f: round(sum(map(f, r)) / len(r), 1)
        return dict(dirty_mb=mean(lambda x: x[1]), dirty_max=round(max(x[1] for x in r)), writeback_mb=mean(lambda x: x[2]), hot=max(x[3] for x in r), mhz=[round(mean(lambda x: x[4][i])) for i in range(3)], W=mean(lambda x: x[5]), cap_min=min(x[6] for x in r), trace=[[round(x[0] - a, 1), round(x[3]), x[6], x[4][2], round(x[5])] for x in s.rows if a - 12 <= x[0] <= b][::2])
class Service:
    """yield/yieldd as it would run when installed, but it can only see this test's own groups. Notes when it acted, in seconds after the build started."""
    def __init__(s):
        sp.run(['gcc', '-O2', '-o', S / 'yieldd', H / 'yield/yieldd.c'], check=True); s.log = []; s.t0 = None
        s.p = sp.Popen([S / 'yieldd', H / 'yield/programs.txt', '--test', f'{N}app.slice', str(90 << 30)], stdout=sp.PIPE, text=True); threading.Thread(target=s.read, daemon=True).start(); time.sleep(3)
    def read(s):
        for l in s.p.stdout: s.log.append([round(time.monotonic() - s.t0, 2) if s.t0 else None, l.strip()])
    def end(s): s.p.terminate(); s.p.wait(); time.sleep(.1); return s.log
def built():
    try: return os.path.getsize(S / 'out/built')
    except OSError: return 0
def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(5))
    a = argparse.ArgumentParser(); a.add_argument('label'); a.add_argument('loads', nargs='+'); a.add_argument('--rounds', type=int, default=5); a.add_argument('--order', default='IBBI'); a.add_argument('--policy', default='base', help='comma list, tried in turn'); a.add_argument('--warm', type=float, default=2.5); a.add_argument('--page', action='store_true'); a.add_argument('--fetch', action='store_true', help='also DNS and one tiny public HTTP request per round')
    a = a.parse_args(); out = open(H / 'runs' / f'{a.label}.jsonl', 'a', buffering=1); sp.run(['rm', '-rf', str(R)]); q = settle(); sam = Sampler(); pols = a.policy.split(',')
    comp = scope(f'{N}lab-comp', f'{N}session.slice', [H / 'lab/stack.sh', R], '4G', stdout=open(S / 'stack.out', 'w'), stderr=sp.STDOUT); app = None
    try:
        for _ in range(150):
            if (R / 'up').exists() and (R / 'up').stat().st_size: break
            time.sleep(.1)
        else: raise SystemExit('nested compositor did not start')
        app = scope(f'{N}lab-app', f'{N}app.slice', [*(['node', H / 'lab/page.mjs'] if a.page else [sys.executable, '-B', H / 'lab/agent.py']), R, S], '6G' , stdin=sp.PIPE, stdout=sp.PIPE, text=True)
        def ask(c): app.stdin.write(c + '\n'); app.stdin.flush(); l = app.stdout.readline(); return json.loads(l)
        ready = json.loads(app.stdout.readline()); time.sleep(1.2)
        out.write(json.dumps(dict(kind='run', label=a.label, at=time.time(), profile=sp.run(['powerprofilesctl', 'get'], capture_output=True, text=True).stdout.strip(), policy=pols, quiet=q, ready=ready)) + '\n')
        for load, name in [(l, n) for l in a.loads for n in pols]:
            pol = policy.get(name)
            for k, c in enumerate(a.order):
                q = wait_ready(); proc = svc = None; url = os.environ.get('URL', '')
                if c == 'B':
                    if pol.svc: svc = Service(); svc.t0 = time.monotonic()
                    proc = scope(f'{N}lab-load', pol.load_slice, [*pol.load_prefix, H / 'lab/loads.sh', load, S], os.environ.get('LOADMEM', '90G'), 600, pol.load_props, stdout=sp.DEVNULL, stderr=open(S / 'load.err', 'w'), env={**os.environ, 'URL': url}); time.sleep(.4)
                pol.loaded(UG); groups = pol.show(UG); time.sleep(a.warm if c == 'B' else .3)
                t0 = time.monotonic(); p0 = {n: psi(f'/proc/pressure/{n}') for n in ('cpu', 'io')}; d0 = disk(); b0 = built(); rows = []
                for i in range(a.rounds):
                    for cmd in (['page'] if a.page else ['key 12', 'scroll 700', f'save {S} 3 4096', f'plain {S} 1 1048576', f'read {S}/big.bin 15', 'launch', 'shell', *(['fetch'] if a.fetch and i < 4 else [])]):
                        rows.append(dict(ask(cmd), cmd=cmd.split()[0], round=i))
                t1 = time.monotonic(); p1 = {n: psi(f'/proc/pressure/{n}') for n in ('cpu', 'io')}; d1 = disk(); b1 = built(); alive = proc is None or proc.poll() is None
                acted = svc.end() if svc else None
                rec = dict(kind='cell', service=acted, label=a.label, policy=name, groups=groups, load=load, cell=c, k=k, start=q, secs=round(t1 - t0, 1), built=b1 - b0, load_alive=alive, psi={n: {w: round((p1[n][w] - p0[n][w]) / (t1 - t0) / 10, 1) for w in p0[n]} for n in p0},
                           disk={n: round(d1[n] - d0[n], 1) for n in d0}, **sam.cut(t0, t1), rows=rows); out.write(json.dumps(rec) + '\n')
                if proc:
                    stop(f'{N}lab-load'); proc.terminate(); proc.wait(); sp.run(['find', str(S / 'out'), '-mindepth', '1', '-delete']); e = (S / 'load.err').read_text()[:200]
                    if not alive or e: print('load', load, 'alive', alive, e.strip()[:200])
                    end = time.monotonic() + 12
                    while time.monotonic() < end and meminfo()['Dirty'] > 20000: time.sleep(.2)
                    time.sleep(1.5)
        app.stdin.write('quit\n'); app.stdin.flush(); app.wait(8)
    finally:
        for u in (f'{N}lab-load', f'{N}lab-app', f'{N}lab-comp'): stop(u)
        sam.quit = True; comp.wait()
if __name__ == '__main__': main()
