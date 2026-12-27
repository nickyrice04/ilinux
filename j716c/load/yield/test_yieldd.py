#!/usr/bin/env python3
"""test_yieldd.py: runs the service against make-believe builds in its own scopes (yieldtest-*). It cannot see any other program. Takes the lab lock, about one minute, 40 busy threads.
Files stay in ./work. Nothing is installed and no setting changes."""
import ctypes, os, shutil, signal, struct, subprocess as sp, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; W = H / 'work'; UG = Path(f'/sys/fs/cgroup/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service'); L = ctypes.CDLL(None)
if not os.environ.get('LAB'): os.execvp('flock', ['flock', '-w', '3000', str(H.parents[1] / 'lab.lock'), 'env', 'LAB=1', 'timeout', '-k', '10', '150', sys.executable, '-B', __file__])
def ns(t): b = ctypes.create_string_buffer(56); return None if L.syscall(275, int(t), b, 56, 0) else struct.unpack('IIQiIQQQII', b.raw)[5]
def group(p):
    try: return Path(f'/proc/{p}/cgroup').read_text().strip()[3:].split('.service/', 1)[1]
    except OSError: return None
def tree(p):
    try: kids = Path(f'/proc/{p}/task/{p}/children').read_text().split()
    except OSError: return []
    return [p] + [x for k in kids for x in tree(int(k))]
def until(f, secs):
    t = time.monotonic()
    while time.monotonic() - t < secs:
        if f(): return time.monotonic() - t
        time.sleep(.02)
bad = 0
def ok(what, good, more=''): global bad; bad += not good; print('ok  ' if good else 'FAIL', what, more, flush=True)
shutil.rmtree(W, ignore_errors=True); W.mkdir(); (W / 'spin.c').write_text('#include <stdlib.h>\n#include <time.h>\nint main(int c, char **v) { time_t e = time(0) + atoi(v[c - 1]); while (time(0) < e) for (volatile int i = 0; i < 1000000; i++) ; }\n')
sp.run(['gcc', '-O1', '-o', W / 'cc1', W / 'spin.c'], check=True); shutil.copy(W / 'cc1', W / 'game'); shutil.copy('/usr/bin/bash', W / 'make')
sp.run(['gcc', '-O2', '-Wall', '-Wextra', '-Werror', '-o', W / 'yieldd', H / 'yieldd.c'], check=True)
units = []
def run(name, jobs, secs, *pre, props=(), prog='cc1', kind='--scope', tail='', then=''):
    u = f'yieldtest-{name}'; units.append(u); go = f'for i in $(seq {jobs}); do {W}/{prog} {secs} & done; wait; {then}'
    p = sp.Popen(['systemd-run', '--user', kind, '-q', '--collect', f'--unit={u}', '-p', 'MemoryMax=512M', '-p', 'MemorySwapMax=0', '-p', 'TasksMax=100', *[x for q in props for x in ('-p', q)], '--', *(['bash', '-c', '"$@"; :', 'terminal'] if kind == '--scope' else []), *pre, W / 'make', '-c', go], stdin=sp.DEVNULL)      # as in a terminal, a shell stays behind in the scope
    if kind == '--scope': until(lambda: len(tree(p.pid)) > 2, 3); return p, tree(p.pid)[1]
    p.wait(); return p, int(sp.run(['systemctl', '--user', 'show', '-P', 'MainPID', u], capture_output=True, text=True).stdout)
def service(*a): p = sp.Popen([W / 'yieldd', H / 'programs.txt', '--test', 'yieldtest-', *a], stdout=sp.PIPE, text=True); time.sleep(3); return p     # its first alert may be a false one
def end(d): d.send_signal(signal.SIGTERM); out = d.communicate(timeout=10)[0]; print('    ' + out.strip().replace('\n', '\n    ')); return out
d = None
try:
    d = service('536870912')
    build = run('build', 8, 1, then=f'for r in 1 2 3 4 5 6 7 8 9; do for i in $(seq 8); do {W}/cc1 1 & done; wait; done; sleep 60'); home = group(build[1]); t0 = time.monotonic()
    leave = dict(nice=run('nice', 5, 14, 'nice', '-n', '5'), cpus=run('cpus', 5, 14, 'taskset', '-c', '0-9'), quota=run('quota', 5, 14, props=['CPUQuota=900%']), weight=run('weight', 5, 14, props=['CPUWeight=50']),
                 small=run('small', 2, 14), game=run('game', 5, 14, prog='game'), service=run('service', 5, 14, kind='--property=Type=exec'))
    was = {n: group(p) for n, (_, p) in leave.items()}
    t = until(lambda: (group(build[1]) or '').startswith('background.slice/yield-'), 9); ok('a busy build is moved', t is not None, f'after {time.monotonic() - t0:.1f} s'); time.sleep(2.5)
    now = tree(build[1]); g = {group(p) for p in now} - {None}; s = {ns(p) for p in now} - {None}; ok('with all its processes, also those born later', len(now) > 4 and len(g) == 1 and 'background' in str(g), f'{len(now)} processes'); ok('all have the longer time slice', s == {10_000_000}, s)
    ok('the build keeps running', build[0].poll() is None)
    for n, (_, p) in leave.items(): x = {group(q) for q in tree(p)} - {None}; ok(f'left alone: {n}', x == {was[n]} and {ns(q) for q in tree(p)} - {None} == {2_800_000}, '' if x == {was[n]} else x)
    t = until(lambda: group(build[1]) == home, 25); ok('put back once the compilers are done', t is not None); ok('with a normal time slice', {ns(p) for p in tree(build[1])} == {2_800_000}); ok('and still running', build[0].poll() is None)
    ok('no scope left behind', not list(UG.glob('background.slice/yield-*')) or until(lambda: not list(UG.glob('background.slice/yield-*')), 3) is not None)
    os.kill(build[1], signal.SIGTERM); again = run('again', 24, 20); home = group(again[1]); t = until(lambda: 'background' in (group(again[1]) or ''), 9); ok('a second build is moved', t is not None, f'after {t or 0:.1f} s'); time.sleep(.5)
    out = end(d); d = None; ok('stopping the service puts it back', group(again[1]) == home and {ns(p) for p in tree(again[1])} == {2_800_000}); ok('and it keeps running', again[0].poll() is None and len(tree(again[1])) == 25)
    d = service(); time.sleep(6.5); ok('a build with a memory limit is left alone', group(again[1]) == home); d.kill(); d.wait(); d = None; ok('killing the service leaves the build alone', again[0].poll() is None)
finally:
    if d: end(d)
    for u in units: sp.run(['systemctl', '--user', 'stop', u + '.scope', u + '.service'], stderr=sp.DEVNULL)
    for g in UG.glob('background.slice/yield-*'):
        if any('/work/' in Path(f'/proc/{p}/cmdline').read_text() for p in (g / 'cgroup.procs').read_text().split()): sp.run(['systemctl', '--user', 'stop', g.name])
    shutil.rmtree(W, ignore_errors=True)
print('FAILED' if bad else 'OK'); sys.exit(bool(bad))
