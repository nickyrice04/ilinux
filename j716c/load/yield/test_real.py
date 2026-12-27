#!/usr/bin/env python3
"""test_real.py: real ninja, make and makepkg builds under the service, in scopes of its own (yieldtest-*). It cannot touch any other program.
Two builds at once, a closed terminal, and a pause like lid rest makes. Takes the lab lock, about two minutes, all cores. Files stay in ./work-real. Nothing is installed."""
import os, pty, shutil, signal, subprocess as sp, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; W = H / 'work-real'; UG = Path(f'/sys/fs/cgroup/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service')
if not os.environ.get('LAB'): os.execvp('flock', ['flock', '-w', '3400', str(H.parents[1] / 'lab.lock'), 'env', 'LAB=1', 'timeout', '-k', '15', '280', sys.executable, '-B', __file__])
def until(f, secs):
    t = time.monotonic()
    while time.monotonic() - t < secs:
        if f(): return time.monotonic() - t
        time.sleep(.02)
bad = 0
def ok(what, good, more=''): global bad; bad += not good; print('ok  ' if good else 'FAIL', what, more, flush=True)
def scopes(): return sorted(p for p in UG.glob('background.slice/yield-*.scope'))
def names(g):
    out = []
    for p in (g / 'cgroup.procs').read_text().split():
        try: out.append((int(p), Path(f'/proc/{p}/comm').read_text().strip(), os.readlink(f'/proc/{p}/cwd')))
        except OSError: pass
    return out
def mine(d): return [g for g in scopes() if any(c.startswith(str(W / d)) for _, _, c in names(g))]
def source(d, n):
    (W / d).mkdir(parents=True)
    for i in range(n): (W / d / f'f{i}.cc').write_text(f'#include <regex>\n#include <iostream>\nint f{i}(const std::string &s) {{ static std::regex r("a+(b|c)*{i}"); std::cout << s; return std::regex_search(s, r); }}\n')
    (W / d / 'Makefile').write_text('O = $(patsubst %.cc,%.o,$(wildcard *.cc))\nall: $(O)\n%.o: %.cc\n\t@g++ -O2 -c -o $@ $<\n')
    (W / d / 'build.ninja').write_text('rule cc\n command = g++ -O2 -c -o $out $in\n' + ''.join(f'build f{i}.o: cc f{i}.cc\n' for i in range(n)))
units = []
def scope(name): units.append(f'yieldtest-{name}'); return ['systemd-run', '--user', '--scope', '-q', '--collect', f'--unit=yieldtest-{name}', '-p', 'MemoryMax=10G', '-p', 'MemorySwapMax=0', '-p', 'TasksMax=400', '--']
def build(name, d, *cmd): return sp.Popen([*scope(name), 'bash', '-c', '"$@"; r=$?; sleep .1; exit $r', 'terminal', *cmd], cwd=W / d, stdin=sp.DEVNULL, stdout=open(W / f'{name}.log', 'w'), stderr=sp.STDOUT)
def objects(d): return len([p for p in (W / d).rglob('*.o') if p.stat().st_size])
shutil.rmtree(W, ignore_errors=True); W.mkdir()
sp.run(['gcc', '-O2', '-Wall', '-Wextra', '-Werror', '-o', W / 'yieldd', H / 'yieldd.c'], check=True)
d = sp.Popen([W / 'yieldd', H / 'programs.txt', '--test', 'yieldtest-', '10737418240'], stdout=sp.PIPE, text=True); term = None
try:
    time.sleep(3)
    source('ninja', 260); source('make', 260); a = build('ninja', 'ninja', os.path.expanduser('~/.local/bin/ninja'), '-j18')
    t = until(lambda: mine('ninja'), 9); ok('ninja gives way', t is not None, f'after {t or 0:.1f} s'); b = build('make', 'make', 'make', '-j18')
    t = until(lambda: mine('make') and mine('ninja'), 9); ok('a second build at the same time too, each in its own group', t is not None and mine('make') != mine('ninja'), f'after {t or 0:.1f} s')
    ok('ninja finishes', a.wait(90) == 0 and objects('ninja') == 260, objects('ninja')); ok('make finishes', b.wait(90) == 0 and objects('make') == 260, objects('make'))
    ok('no group left behind', until(lambda: not scopes(), 9) is not None)

    source('pkg/src0', 200); (W / 'pkg/PKGBUILD').write_text(f"pkgname=yieldtest\npkgver=1\npkgrel=1\narch=(any)\noptions=(!debug !strip)\nbuild() {{ cp -r '{W}/pkg/src0' .; cd src0; make -j18; }}\npackage() {{ install -Dm644 src0/f0.o \"$pkgdir/usr/share/yieldtest/f0.o\"; }}\n")
    k = build('makepkg', 'pkg', 'env', f'PKGDEST={W}/pkg/out', f'BUILDDIR={W}/pkg/b', 'makepkg', '-fd', '--noconfirm'); (W / 'pkg/out').mkdir()
    t = until(lambda: mine('pkg'), 12); ok('makepkg gives way as a whole', t is not None and 'makepkg' in {n for _, n, _ in names(mine('pkg')[0])}, f'after {t or 0:.1f} s')
    ok('and makes its package', k.wait(60) == 0 and len(list((W / 'pkg/out').glob('*.pkg.tar*'))) == 1, (W / 'makepkg.log').read_text()[-200:] if k.returncode else '')

    source('pause', 330); c = build('pause', 'pause', 'make', '-j18'); home = UG / 'app.slice/yieldtest-pause.scope'; until(lambda: mine('pause'), 9); g = mine('pause')
    ok('a build to pause gives way', bool(g)); s = sp.run([H.parents[1] / 'rest/eyelinux-rest', 'status'], capture_output=True, text=True).stdout; g = g[0]
    ok('lid rest would pause it and its terminal', f'background.slice/{g.name}' in s and 'app.slice/yieldtest-pause.scope' in s)
    for x in (home, g): (x / 'cgroup.freeze').write_text('1')
    time.sleep(.5); n = objects('pause'); time.sleep(8.5); ok('paused: nothing is built', objects('pause') == n and c.poll() is None, f'{n} of 330')
    for x in (home, g):
        if x.exists(): (x / 'cgroup.freeze').write_text('0')
    ok('resumed: it finishes', c.wait(60) == 0 and objects('pause') == 330, objects('pause')); until(lambda: not scopes(), 9)

    source('term', 400); pid, fd = pty.fork()
    if not pid: os.chdir(W / 'term'); os.execvp('systemd-run', [*scope('term'), 'bash', '--norc', '-i'])
    term = fd; units.append('yieldtest-term'); time.sleep(.5); os.write(fd, b'make -j18\n'); t = until(lambda: mine('term'), 9); g = mine('term'); ok('a build typed into a terminal gives way', bool(g), f'after {t or 0:.1f} s')
    os.close(fd); term = None; t = until(lambda: not mine('term') and not (UG / 'app.slice/yieldtest-term.scope').exists(), 8); n = objects('term'); time.sleep(1); ok('closing the terminal ends it', t is not None and objects('term') == n and n < 400, f'after {t or 0:.2f} s, {n} of 400 files'); os.waitpid(pid, 0)
finally:
    d.send_signal(signal.SIGTERM); print('    ' + d.communicate(timeout=10)[0].strip().replace('\n', '\n    '))
    if term: os.close(term)
    for u in units: sp.run(['systemctl', '--user', 'stop', u + '.scope'], stderr=sp.DEVNULL)
    for g in scopes():
        if any(c.startswith(str(W)) for _, _, c in names(g)): sp.run(['systemctl', '--user', 'stop', g.name])
    if not bad: shutil.rmtree(W, ignore_errors=True)
print('FAILED' if bad else 'OK'); sys.exit(bool(bad))
