#!/usr/bin/python3 -IB
"""Recover exact observation keys from a specific visit. Never run a trial or change EFI."""
import argparse
import json
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import paired as p

c, s = p.passive, p.s
LIMIT = 256
MODES = ('base', 'reference', 'trial', 'return')
ERRORS = (s.Stop, OSError, ValueError, KeyError, TypeError, AttributeError,
          OverflowError, IndexError, RecursionError, RuntimeError)


def lookup(prefix, build):
    """A prefix is an explicit selection, never a request for the newest file."""
    s.require(re.fullmatch(build + r'-[0-9a-f]{16,64}', prefix), 'key format')
    st = c.private_records()
    match = None
    with os.scandir(c.RECORDS) as entries:
        for n, entry in enumerate(entries):
            s.require(n < LIMIT, 'too many records')
            if entry.name.startswith(prefix) and re.fullmatch(build+r'-[0-9a-f]{64}\.json', entry.name):
                s.require(match is None, 'ambiguous key')
                match = entry.name[:-5]
    end = c.private_records()
    s.require(match and os.path.samestat(st, end)
              and st.st_ctime_ns == end.st_ctime_ns, 'missing or changed selection')
    return match


def receipt(snap):
    """Require the sealed same-boot link and the complete saved graphics verdict."""
    pointer = c.safe_file(p.pointer('58'))
    run = p.latest('58')
    digest = s.digest(c.safe_file(p.record(run)))
    link = p.pair_record(snap, run, digest, None)
    p.binding(link)
    # Use the original verifier. This hashes the pinned files on disk without
    # executing them. Never call the workload runner, probe or live supervisor.
    original = sys.path[:]
    try:
        sys.path.insert(0, str(HERE/'inference'))
        from shape import proof
    finally:
        sys.path[:] = original
    s.require(Path(proof.__file__).resolve() == HERE/'inference/shape/proof.py', 'wrong verifier')
    doc, actual = proof.recorded(58, current=False)
    s.require(actual == digest and doc['s2']['run'] == run, 'wrong reference')
    p.binding(link)
    s.require(c.safe_file(p.pointer('58')) == pointer and
              s.digest(c.safe_file(p.record(run))) == digest, 'changed receipt')
    return digest


def resolve(mode, prefix):
    s.require(mode in MODES, 'unknown role')
    build = '79' if mode == 'trial' else '58'
    key = lookup(prefix, build)
    row = c.load(key)
    s.require(row['build'] == build, 'wrong build')
    if mode in ('base', 'reference'):
        s.require(row['reference'] is None and row['after_trial'] is None, 'need independent 58')
        keys = {'BASE': key}
        if mode == 'reference':
            keys['PACKED'] = receipt(row)
        rows = [row]
    else:
        # Recovery must also be possible after a skipped or failed active step.
        trial = row if mode == 'trial' else c.load(row['after_trial'])
        s.require(trial['build'] == '79', 'need a trial')
        base = c.load('58-'+trial['reference'])
        rows = [base, trial] + ([row] if mode == 'return' else [])
        c.lineage(rows)
        keys = {'TRIAL' if mode == 'trial' else 'RETURN': key}
    s.require(all(c.load(c.token(x)) == x for x in rows) and lookup(prefix, build) == key,
              'files changed')
    return keys


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('mode', choices=MODES)
    parser.add_argument('key', help='selected 58- or 79- and at least 16 lowercase hex digits')
    parser.add_argument('--fields', action='store_true',
                        help='only the value, or BASE and PACKED separated by a space for reference')
    args = parser.parse_args(argv)
    try:
        keys = resolve(args.mode, args.key)
    except ERRORS:
        print('No unique verified selection. Check the original report and role. '
              'No boot, recovery or workload decision was made.', file=sys.stderr)
        return 2
    if args.fields:
        print(*keys.values())
    else:
        print(json.dumps(dict(role=args.mode, keys=keys, scope='saved_identifiers_only',
                              current_boot_checked=False, efi_checked=False,
                              approval=False, comparison_checked=False)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
