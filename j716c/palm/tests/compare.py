#!/usr/bin/env python3
"""compare.py A.log B.log ...   What the desktop gets per scene, and whether the kernel events are the same as in A."""
import math, sys
BTN = {'0x110': 'left', '0x111': 'right', '0x112': 'middle'}

def load(path):
    scenes, cur = {}, None
    for l in open(path):
        l = l.rstrip('\n')
        if l.startswith('S '): cur = scenes[l[2:]] = dict(E=[], L=[], H=None)
        elif cur is None: continue
        elif l.startswith('E '): cur['E'].append(l[2:])
        elif l.startswith('L '): cur['L'].append(l[2:].split())
        elif l.startswith('H '): cur['H'] = l[2:]
    return scenes

def desktop(ev):
    move = sum(math.hypot(float(e[2]), float(e[3])) for e in ev if e[1] == 'move')
    net = [sum(float(e[i]) for e in ev if e[1] == 'move') for i in (2, 3)]
    scroll = sum(math.hypot(float(e[2]), float(e[3])) for e in ev if e[1] == 'scroll')
    b = [BTN.get(e[2], e[2]) for e in ev if e[1] == 'button' and e[3] == '1']
    g = sorted({e[4] for e in ev if e[1] == 'gesture' and e[2] in ('800', '803')})
    out = []
    if move >= .5: out.append(f'pointer {move / 100:.0f} mm')
    if scroll >= .5: out.append(f'scroll {scroll:.0f}')
    if b: out.append('+'.join(b) + ' click')
    if g: out.append('/'.join(g) + '-finger gesture')
    return ', '.join(out) or 'nothing'

def main():
    runs = [load(p) for p in sys.argv[1:]]
    names = [p.split('/')[-1][:-4] for p in sys.argv[1:]]
    print('| Scene | ' + ' | '.join(names) + ' |'); print('|---' * (len(runs) + 1) + '|')
    fuzz = [[0, 0] for _ in runs]
    for s in runs[0]:
        if s.startswith('fuzz'):
            for i, r in enumerate(runs):
                if s in r: fuzz[i][0] += r[s]['H'] == runs[0][s]['H']; fuzz[i][1] += 1
            continue
        row = []
        for i, r in enumerate(runs):
            t = desktop(r[s]['L'])
            if i: t += ' (=)' if r[s]['E'] == runs[0][s]['E'] else ' (~)' if r[s]['L'] == runs[0][s]['L'] else ''
            row.append(t)
        print(f'| {s} | ' + ' | '.join(row) + ' |')
    print('\n(=) every kernel event identical to the first column, (~) kernel events differ but the desktop events are identical')
    if fuzz[0][1]:
        for n, (a, b) in zip(names, fuzz): print(f'random hands without a palm: {n}: {a} of {b} identical to {names[0]}, event by event')
main()
