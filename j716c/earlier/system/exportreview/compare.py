#!/usr/bin/python3 -IB
"""Compare the versions and the rejected alternatives in the oracle. Writes results.json beside this file."""
import collections
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compose
import oracle

DISKS = ('btrfs', 'exfat', 'fat', 'hfs', 'write-only')
FALLBACK_START = '    except OSError as e:\n        if e.errno not in (errno.EACCES,errno.EPERM,errno.EINVAL'
FALLBACK_END = 'def named(fd,dest):'


def cut(text, start, end, new):
    assert text.count(start) == text.count(end) == 1
    return text[:text.index(start)] + new + text[text.index(end):]


def sources():
    """Text of both launchers for the current, reviewed and combined versions and three alternatives."""
    texts = compose.versions()
    found = {name: (t[compose.SHARE], t[compose.FILTER]) for name, t in texts.items()}
    share, frame = found['combined']
    found['report only'] = cut(share, FALLBACK_START, FALLBACK_END, '    except OSError:raise\n'), frame
    found['whole disk, one call'] = cut(
        share, '    """Have Linux store', FALLBACK_END,
        "    if LIBC.syncfs(fd):raise failure(folders[0])\n"
        "    need(not os.fstatvfs(fd).f_flag&os.ST_RDONLY,'The disk became read-only')\n"), frame
    found['one flush, after naming'] = compose.edit(
        share, ('    try:\n        os.fsync(fd)\n        quiet()\n', '    try:\n        quiet()\n'),
        ('    try:\n        for folder in folders:\n', '    try:\n        os.fsync(fd)\n        for folder in folders:\n')), frame
    return found


def compare(texts, tool):
    """Every single-change case on every kind of disk."""
    cases, breaks, saved, flushes = 0, collections.Counter(), {}, {}
    for disk in DISKS:
        normal, found = oracle.survey(texts, tool, disk)
        cases += len(found)
        breaks.update(problem for _, _, problems in found for problem in problems)
        wrong = oracle.judge(normal)
        saved[disk] = 'broken promise' if wrong else 'saved' if normal.code == 0 else 'refused'
        flushes[disk] = [call for call in normal.trace if call.startswith('flush') or call == 'syncfs']
    return dict(cases=cases, broken=dict(sorted(breaks.items())), undisturbed=saved, flushes=flushes)


if __name__ == '__main__':
    # The alternatives differ only in publishing, which both tools share, so Export covers them.
    rows = {f'{name}, {tool}': compare(texts, tool) for name, texts in sources().items()
            for tool in ('export', 'filter') if tool == 'export' or name in ('current', 'reviewed', 'combined')}
    (HERE/'results.json').write_text(json.dumps(dict(
        note='Synthetic cases in oracle.py. Counts of simulated cases, not probabilities or performance.',
        inputs=compose.PINS, disks=DISKS, versions=rows), indent=1) + '\n')
    for name, row in rows.items():
        print(f"{name}: {row['cases']} cases, {row['undisturbed']}")
        for problem, count in row['broken'].items():
            print(f'  {count:5}  {problem}')
