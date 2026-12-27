"""Final power set: per case and hint, each send-minus-paused pair (medians), with the frame rate, encode time and key frames."""
import json; from collections import defaultdict; from pathlib import Path
T = defaultdict(list)
for f in sorted(Path(__file__).resolve().parent.glob('results/p-*.json')):
    d = json.loads(f.read_text()); w = d['windows']; hint = f.stem.split('-')[2]; c = {x['name']: x for x in d['call']['windows']}
    if not d['ok']: print('failed', f.name); continue
    for a, b in (('rest1', 'send1'), ('rest2', 'send2')):
        s = c[b]['streams'][0]; T[d['case'], hint].append((w[b]['watts_median']-w[a]['watts_median'], w[a]['watts_median'], w[b]['browser_cores'], max(w[a]['other_cores'], w[b]['other_cores']), s['fps'], s['encode_ms'], s['keyframes'], s['qp']))
for k, v in sorted(T.items()):
    g = [x for x in v if x[3] < .35]; m = lambda i: sorted(x[i] for x in g)[len(g)//2] if g else 0
    print(f"{k[0]:20} hint {k[1]:4} pairs {len(g)}/{len(v)} adds {sum(x[0] for x in g)/max(1,len(g)):5.2f} W ({min(x[0] for x in g):.2f}-{max(x[0] for x in g):.2f})  paused {m(1):.1f} W  cores {m(2):.2f}  {min(x[4] for x in g):.2f} fps min  {m(5)} ms  key {max(x[6] for x in g)}")
