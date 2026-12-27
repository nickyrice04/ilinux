#!/usr/bin/python3 -IB
"""Reproduce a single-file launcher checker candidate. Prints a diff, never installs."""
import argparse
import difflib
import hashlib
from pathlib import Path
import textwrap

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
NAME = 'summit/eyelinux/src/health.py'
SOURCE = 'c5979a3ce70b57927872c1b9d46acce28b902bcd95f344cbe2519b3836519a7e'
SAMPLE = '6d4ea791e38e45f9cff425950108194e15509b3723a6635de4c45bef1daf1ac5'


def pinned(path, expected):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError('unexpected input file')
    with path.open('rb') as f:
        raw = f.read(65537)
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('source changed, review first')
    return raw.decode('utf-8')


def generate():
    base = pinned(PROJECT/NAME, SOURCE)
    helper = pinned(HERE/'headroom.py', SAMPLE)
    # No new processes, optional imports from the project, timer or launch dependency.
    body = helper[helper.index('SCHEMA = '):helper.index('\ndef size(')]
    extra = ('def headroom():\n'
             '    """One bounded sample from summit/resilience/headroom/headroom.py. Regenerate with embed.py."""\n'
             '    import re\n' + textwrap.indent(body, '    ') +
             '    return sample()\n\n')
    additions = (
        ('def menu_catalog(components):', extra, True),
        ('        r=snapshot() if args.snapshot else report()\n',
         "        if args.snapshot:\n"
         "            readings=headroom()\n"
         "            unknown=readings['unknown']\n"
         "            # Missing data alone cannot clear a previous warning in the GUI.\n"
         "            if readings['attention'] or not {'shared-memory','ram','stalls'}.intersection(unknown):\n"
         "                r['headroom']=readings\n", False),
        ("            for name in r['failures']:print('FAIL',name)\n",
         "            for note in r.get('headroom',{}).get('attention',{}).values():print('Note',note)\n", False))
    result = base
    for anchor, added, before in additions:
        if result.count(anchor) != 1:
            raise ValueError('unexpected insertion point')
        result = result.replace(anchor, added+anchor if before else anchor+added)
    compile(result, NAME, 'exec')
    patch = ''.join(difflib.unified_diff(base.splitlines(True),result.splitlines(True),
                                         'a/'+NAME,'b/'+NAME))
    return result, patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--diff',action='store_true')
    if parser.parse_args().diff:
        print(generate()[1],end='')
    else:
        result, patch = generate()
        with (HERE/'embedded-health.patch').open('rb') as f:
            if f.read(65537) != patch.encode():
                raise SystemExit('stored diff differs')
        print('Candidate health.py SHA-256',hashlib.sha256(result.encode()).hexdigest())


if __name__ == '__main__':
    main()
