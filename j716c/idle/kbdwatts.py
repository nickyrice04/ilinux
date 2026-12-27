#!/usr/bin/env python3
"""kbdwatts.py: what does the keyboard light cost? Steps it 0, present level, full, in 4.5 s blocks, 9 rounds in changing order. Reads the power sensor. Puts the level back.
Each block counts its quiet fifth, so short bursts of other work fall away. Under two minutes."""
import glob, itertools, json, random, statistics as st, subprocess as sp, time
from pathlib import Path
L = Path('/sys/class/leds/kbd_backlight/brightness'); was = int(L.read_text())
P = next(Path(f) for f in glob.glob('/sys/class/hwmon/hwmon*/power*_label') if 'Total System' in Path(f).read_text()); P = Path(str(P).replace('_label', '_input'))
def level(v): sp.run(['brightnessctl', '-q', '-d', 'kbd_backlight', 'set', str(v)], check=True)
rows = []; steps = [0, was or 105, 255]
try:
    for r in range(9):
        random.Random(r).shuffle(steps); row = {}
        for v in steps:
            level(v); time.sleep(2); x = []
            for _ in range(25): x.append(int(P.read_text()) / 1e6); time.sleep(.1)
            row[v] = sorted(x)[len(x) // 5]
        rows.append(row); print({k: round(row[k], 2) for k in sorted(row)}, flush=True)
finally: level(was)
for v in sorted(steps)[1:]: d = [r[v] - r[0] for r in rows]; print(f'level {v} against off: {st.median(d):+.3f} W, rounds {[round(x, 2) for x in d]}')
floor = {v: st.mean(sorted(r[v] for r in rows)[:4]) for v in steps}; print('quietest four blocks:', {v: round(floor[v], 2) for v in sorted(steps)})
print('restored', L.read_text().strip())
