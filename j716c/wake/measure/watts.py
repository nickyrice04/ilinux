"""What does one waiting core cost? Laptop power with nothing extra, with a slow and a full-clock waiting core. Order alternates, 6 s each, first 1.5 s dropped. About 150 s; run under ../../lab.lock."""
import json, statistics as st, subprocess as sp, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; sys.path.insert(0, str(H.parents[1] / 'clock'))
from quiet import settle; from burst_lib import PWR
BG = ['systemd-run', '--user', '--scope', '-q', '--slice=background.slice', '--']
A = {'rest': None, 'isb, full clock, cpu 13': [str(H / 'spin'), '6', '13', 'isb'], 'yield, full clock, cpu 13': [str(H / 'spin'), '6', '13', 'yield'], 'isb, full clock, cpu 1': [str(H / 'spin'), '6', '1', 'isb'], 'isb, lowest clock, cpu 13': [*BG, str(H / 'keep'), '6', '13'], 'isb, lowest clock, cpu 1': [*BG, str(H / 'keep'), '6', '1']}
R = {k: [] for k in A}; T = []; print('quiet', settle(), flush=True)
for n in range(4):
    for k in (list(A) if n % 2 == 0 else list(A)[::-1]):
        p = sp.Popen(A[k]) if A[k] else None; time.sleep(1.5); w = []; end = time.monotonic() + 4.3; last = None
        while time.monotonic() < end: x = PWR.read_text(); T.append((time.monotonic(), x)); w.append(int(x) / 1e6); time.sleep(.05)
        R[k].append(st.fmean(w)); p and p.wait()
        if not p: time.sleep(.2)
json.dump(R, open(H.parent / 'runs/watts.json', 'w'))
ch = [b[0] - a[0] for a, b in zip(T, T[1:]) if a[1] != b[1]]; print(f'meter changes in {len(ch)} of {len(T)} samples taken 50 ms apart')
base = st.median(R['rest'])
for k, v in R.items(): print(f'{k:28} {st.median(v):6.2f} W  {st.median(v) - base:+5.2f}   each round: ' + ' '.join(f'{x:.2f}' for x in v))
