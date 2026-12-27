"""Upper bound: if processor groups never slept, how much faster would ordinary things be? One lowest-priority busy loop per group against none, alternating. About 60 s."""
import os, shutil, statistics as st, subprocess as sp, time
from pathlib import Path
D = Path('scratch-tree'); D.mkdir(exist_ok=True); N = 1500
for i in range(N): (D / f'{i}.c').write_bytes(os.urandom(3000 + i % 9000))
(D / 'hello.c').write_text('#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\nint main(void){puts("x");return 0;}\n'); os.sync()
def cold():
    for i in range(N): fd = os.open(D / f'{i}.c', os.O_RDONLY); os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED); os.close(fd)
def files():
    cold(); t = time.perf_counter()
    for i in range(N): (D / f'{i}.c').read_bytes()
    return time.perf_counter() - t
def run(*c):
    time.sleep(.15); t = time.perf_counter(); sp.run(c, stdout=sp.DEVNULL, stderr=sp.DEVNULL); return time.perf_counter() - t
def pipe():     # two programs taking turns, like an app and the compositor; a pause before each round lets the groups sleep
    c = sp.Popen(['cat'], stdin=sp.PIPE, stdout=sp.PIPE, bufsize=0); v = []
    for _ in range(150): time.sleep(.006); t = time.perf_counter(); c.stdin.write(b'x'); c.stdout.read(1); v.append(time.perf_counter() - t)
    c.stdin.close(); c.wait(); return st.median(v)
J = {'1500 small files, first read': files, 'wake another program and back': pipe, 'shell': lambda: run('bash', '-c', 'exit'), 'python': lambda: run('python3', '-Ic', 'pass'), 'node': lambda: run('node', '-e', '0'), 'compile': lambda: run('gcc', '-O2', '-c', str(D / 'hello.c'), '-o', '/dev/null'), 'git log': lambda: run('git', '--version')}
R = {k: ([], []) for k in J}
try:
    for n in range(6):
        for on in ((0, 1), (1, 0))[n % 2]:
            s = [sp.Popen(['taskset', '-c', c, 'chrt', '-i', '0', 'sh', '-c', 'while :; do :; done']) for c in ('5', '11', '17')] if on else []
            try:
                time.sleep(.3)
                for k, f in J.items(): R[k][on].append(f())
            finally:
                for p in s: p.kill(); p.wait()
finally: shutil.rmtree(D)
for k, (a, b) in R.items(): x, y = st.median(a) * 1e3, st.median(b) * 1e3; print(f'{k:32} asleep {x:8.3f} ms   awake {y:8.3f} ms   {100 * (y / x - 1):+.0f}%')
