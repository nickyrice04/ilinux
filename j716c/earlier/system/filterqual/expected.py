#!/usr/bin/python3 -IB
"""Compare a new Filter test with the movies from December 15 and 16. Reads saved logs only.

expected.py            the five saved passing runs agree with each other
expected.py FOLDER     a new parity/runs/clip-... folder made the same movies, byte for byte
"""
import json
from pathlib import Path
import re
import sys

RUNS = Path(__file__).resolve().parents[3]/'parity/runs'
SAVED = ['clip-' + n for n in ('verify-cu07__4l', 'verify-fqnx8vf5', 'tests-6l26x20c', 'tests-qxlx73fq', 'final-460cy2d8')]


def movies(folder):
    """{(clip, step): {hashes}} from every finished job. The mode is left out, because all modes must agree."""
    found = {}
    order = json.loads((folder/'plan.json').read_bytes())['order']
    if len(json.loads((folder/'report.json').read_bytes())['jobs']) != len(order):
        raise ValueError(f'{folder.name} is incomplete')
    for i, clip in enumerate(order):
        log = (folder/f'{i}.log').read_text()
        for step, value in re.findall(r'^(made \d+|encoded \S+) .*?\b([0-9a-f]{64})\b', log, re.M):
            found.setdefault((clip, step), set()).add(value)
        if not (f'proof {clip} ' in log or f'correct rejection {clip}' in log):
            raise ValueError(f'{folder.name}: {clip} did not finish')
    return found


def known(folders=None):
    total = {}
    for folder in folders or [RUNS/name for name in SAVED]:
        for key, values in movies(folder).items():
            total.setdefault(key, set()).update(values)
    if not total or any(len(values) != 1 for values in total.values()):
        raise ValueError('The saved runs disagree')
    return total


if __name__ == '__main__':
    want = known()
    if sys.argv[1:]:
        got = movies(Path(sys.argv[1]))
        wrong = [key for key, values in got.items() if values != want.get(key)]
        if wrong or not got:
            raise SystemExit(f'Different movies: {wrong}')
        print(len(got), 'movies are identical to the saved ones.')
    else:
        print(len(want), 'different movies, each identical in every saved run.')
