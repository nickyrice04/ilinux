#!/usr/bin/env python3
"""Markdown matrix of glmatrix runs: one row per scene, one column per run. A cell is the scene status, plus the
driver messages printed while that scene ran (attributed through the 'glmatrix: begin SCENE' markers on stderr and
classified with src/lab/gfx.py PATTERNS), plus the first failure reason in the notes below the table.

usage: report.py RUN_DIR...   (e.g. the CPU reference first, then the GPU runs)
"""
import json
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(LAB / 'src/lab'))
import gfx  # noqa: E402

SHORT = {'draw-outside-profile': 'refused', 'dropping-render': 'drop-render', 'dropping-batch': 'drop-batch',
         'no-proven-encoding': 'no-encoding', 'mesa-error': 'mesa-error', 'validation': 'vk-validation',
         'gpu-fault': 'GPU-FAULT'}


def load(d):
    d = Path(d).resolve()
    lines = [json.loads(l) for l in (d / 'stdout.txt').read_text(errors='replace').splitlines() if l.startswith('{')]
    info = next((l for l in lines if 'glmatrix' in l), {})
    scenes = {l['scene']: l for l in lines if 'scene' in l}
    seg, cur = {}, None
    for line in (d / 'stderr.txt').read_text(errors='replace').splitlines():
        if line.startswith('glmatrix: begin '):
            cur = line.split()[-1]
            seg[cur] = []
        elif cur:
            seg[cur].append(line)
    msgs = {}
    for sc, ls in seg.items():
        counts, reasons = gfx.classify('\n'.join(ls))
        msgs[sc] = (counts, reasons)
    res = json.loads((d / 'result.json').read_text()) if (d / 'result.json').exists() else {}
    return dict(dir=d, info=info, scenes=scenes, msgs=msgs, res=res, client=' '.join(map(str, res.get('client') or [])))


def column_name(r):
    rend = r['info'].get('renderer', '?')
    kind = 'llvmpipe' if 'llvmpipe' in rend else 'zink' if rend.startswith('zink') else 'native'
    ver = r['info'].get('version', '')
    git = ver.split('git-')[-1].rstrip(')') if 'git-' in ver else ''
    stamp = r['dir'].name.rsplit('-', 1)[-1]          # run time HHMMSS keeps columns of the same driver apart
    corrupt = ' corrupt' if 'corrupt' in r['client'] else ''
    return f'{kind}{corrupt} {stamp}' + (f' (mesa {git})' if git else '')


def main(dirs):
    runs = [load(d) for d in dirs]
    names = [column_name(r) for r in runs]
    order = []
    for r in runs:
        for s in r['scenes']:
            if s not in order:
                order.append(s)
    print('| Scene | ' + ' | '.join(names) + ' |')
    print('|---|' + '---|' * len(runs))
    notes = []
    for s in order:
        cells = []
        for r, n in zip(runs, names):
            l = r['scenes'].get(s)
            if not l:
                cells.append('-')
                continue
            st = l['status']
            counts, reasons = r['msgs'].get(s, ({}, {}))
            tags = [f'{SHORT.get(k, k)} {v}' for k, v in sorted(counts.items())]
            cells.append(f'**{st}**' + (f' ({", ".join(tags)})' if tags else '') if st != 'pass' else
                         'pass' + (f' ({", ".join(tags)})' if tags else ''))
            if st != 'pass' and l.get('reason'):
                notes.append(f'- {s}, {n}: {l["reason"][:400]}')
            for why, k in sorted(reasons.items()):
                notes.append(f'- {s}, {n}: driver refused {k} draw(s): "{why[:200]}"')
        print(f'| {s} | ' + ' | '.join(cells) + ' |')
    print()
    for r, n in zip(runs, names):
        res = r['res']
        tally = {}
        for l in r['scenes'].values():
            tally[l['status']] = tally.get(l['status'], 0) + 1
        print(f'- {n}: `{r["dir"].relative_to(LAB)}`, renderer "{r["info"].get("renderer", "?")}", GL '
              f'{r["info"].get("gl", "?")}, {", ".join(f"{k} {v}" for k, v in sorted(tally.items()))}; trial '
              f'{res.get("status", "?")}, {res.get("wall_s", "?")} s, new GPU kernel lines {res.get("kernel_new_lines", "?")}, '
              f'renderer check {res.get("renderer_ok", "n/a")}, mapping {json.dumps(res.get("mapping")) if res.get("mapping") else "n/a"}')
    if notes:
        print()
        print('\n'.join(notes))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(sys.argv[1:])
