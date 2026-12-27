#!/usr/bin/env python3
"""trips.py FILE [POLICY]: temperature, clock ceiling, clock and power over time in each busy cell. t = 0 is the first probe; the build starts about 8 s earlier."""
import json, sys
for l in open(sys.argv[1]):
    d = json.loads(l)
    if d['kind'] != 'cell' or d['cell'] != 'B' or 'trace' not in d or (len(sys.argv) > 2 and d['policy'] != sys.argv[2]): continue
    t = d['trace']; on = [x for x in t if x[0] >= -7]; print(f"\n{d['policy']}: {d['built'] / d['secs']:.1f} files/s, ceiling under 2.2 GHz {100 * sum(x[2] < 2200 for x in on) / len(on):.0f}% of the time, hottest {max(x[1] for x in on)} C")
    print('   t s  hot C  ceiling  clock    W'); [print(f"{x[0]:6.1f}{x[1]:7}{x[2]:9}{x[3]:7}{x[4]:5}") for x in t[::5]]
