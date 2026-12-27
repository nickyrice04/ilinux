"""Sleep or clock speed? Everyday jobs with keepers that ask for no clock (slow) or full clock (fast), on one group or all three. Order rotates. About 85 s; run under ../../lab.lock."""
import json, os, shutil, statistics as st, subprocess as sp, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; D = H.parent / 'runs/scratch-tree'; D.mkdir(parents=True, exist_ok=True); N = 1000
sys.path.insert(0, str(H.parents[1] / 'clock'))
from quiet import settle
for i in range(N): (D / f'{i}.c').write_bytes(os.urandom(3000 + i % 9000))
(D / 'hello.c').write_text('#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\nint main(void){puts("x");return 0;}\n'); os.sync()
def files():
    for i in range(N): fd = os.open(D / f'{i}.c', os.O_RDONLY); os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED); os.close(fd)
    t = time.perf_counter()
    for i in range(N): (D / f'{i}.c').read_bytes()
    return time.perf_counter() - t
def run(*c, n=4):
    v = []
    for _ in range(n): time.sleep(.1); t = time.perf_counter(); sp.run(c, stdout=sp.DEVNULL, stderr=sp.DEVNULL); v.append(time.perf_counter() - t)
    return st.median(v)
def pipe():
    c = sp.Popen(['cat'], stdin=sp.PIPE, stdout=sp.PIPE, bufsize=0); v = []
    for _ in range(100): time.sleep(.006); t = time.perf_counter(); c.stdin.write(b'x'); c.stdout.read(1); v.append(time.perf_counter() - t)
    c.stdin.close(); c.wait(); return st.median(v)
J = {'1000 small files, first read': files, 'wake another program and back': pipe, 'shell': lambda: run('bash', '-c', 'exit'), 'python': lambda: run('python3', '-Ic', 'pass'), 'compile': lambda: run('gcc', '-O2', '-c', str(D / 'hello.c'), '-o', '/dev/null'), 'git status': lambda: run('git', '--version')}
A = [('nobody awake', None, ()), ('one group, slow', 'slow', '11'), ('three groups, slow', 'slow', ('5', '11', '17')), ('three groups, fast', 'fast', ('5', '11', '17'))]
R = {k: [[] for _ in A] for k in J}; print('quiet', settle(), flush=True)
try:
    for n in range(4):
        for i in [(n + j) % 4 for j in range(4)] if n % 2 == 0 else [(n - j) % 4 for j in range(4)]:
            _, m, c = A[i]; c = (c,) if isinstance(c, str) else c
            s = sp.Popen(['systemd-run', '--user', '--scope', '-q', '--slice=background.slice', '--', 'env', f'KEEP={m}', str(H / 'keep'), '20', *c]) if m else None
            try:
                time.sleep(.3)
                for k, f in J.items(): R[k][i].append(f())
            finally:
                if s: sp.run(['pkill', '-x', 'keep']); s.wait()
finally: shutil.rmtree(D)
json.dump({k: dict(zip([a[0] for a in A], v)) for k, v in R.items()}, open(H.parent / 'runs/arms.json', 'w'))
print(f'{"middle of 4 rounds, ms":32}' + ''.join(f'{a[0]:>20}' for a in A))
for k, v in R.items(): print(f'{k:32}' + ''.join(f'{st.median(x) * 1e3:20.3f}' for x in v))
