#!/usr/bin/python3 -IB
"""Read-only build 58/79 media and audio snapshot for the J716c. JSON on stdout.

Exit 0 pass, 1 regression, 2 unavailable or pending. Reads sysfs, procfs, the pacman database,
the speaker self-check binding and (unless --no-journal) the current boot's journal. Opens no
device, writes nothing and prints no serial numbers, boot IDs, user names or host names.
"""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import evaluate, journal, system  # noqa: E402

SCHEMA = 'bridge79-media-probe/1'


def run(root='/', release=None, uptime=None, use_journal=True, journal_reader=None, cmp=None):
    start = time.monotonic()
    r = system.Root(root, release=release, uptime=uptime)
    snap = system.collect(r)
    plat = snap['platform']
    f = evaluate.Findings()
    if not plat['board_ok']:
        f.unavailable.append('not a J716c device tree')
    if plat['build'] == 'other':
        f.unavailable.append(f"release {plat['release']} is neither build 58 nor build 79")
    if not f.unavailable:
        evaluate.engines(snap, f, plat['build'])
        evaluate.avd(snap, f)
        evaluate.audio(snap, f)
        evaluate.speakers(snap, f, plat['release'], plat['uptime_s'])
        evaluate.packages(snap, f, **({'cmp': cmp} if cmp else {}))
        evaluate.routes(snap, f, plat['build'])
    summary = None
    if use_journal and not f.unavailable:
        reader = journal_reader or (lambda: journal.boot_summary('0', timeout=3.0))
        summary = reader()
        if summary is not None and summary.get('release') not in (None, plat['release']):
            f.attention.append('journal boot 0 reports a different release; journal check skipped')
            summary = None
        evaluate.journal(summary, f, plat['build'])
    name, code = evaluate.verdict(f)
    out = {'schema': SCHEMA, 'verdict': name, 'exit': code, 'platform': plat, **f.as_dict(),
           'untested': evaluate.UNTESTED, 'snapshot': {k: v for k, v in snap.items() if k != 'platform'},
           'journal': summary and {'events': summary['events']},
           'elapsed_ms': round((time.monotonic() - start) * 1000)}
    return out, code


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--no-journal', action='store_true', help='skip the current boot journal')
    p.add_argument('--root', default='/', help=argparse.SUPPRESS)  # synthetic trees in tests
    p.add_argument('--release', help=argparse.SUPPRESS)
    p.add_argument('--uptime', type=int, help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    try:
        out, code = run(a.root, a.release, a.uptime, use_journal=not a.no_journal and a.root == '/')
    except Exception as exc:  # a probe must never hide a crash as a pass
        out, code = {'schema': SCHEMA, 'verdict': 'unavailable', 'exit': 2,
                     'error': f'{type(exc).__name__}: {exc}'}, 2
    json.dump(out, sys.stdout, indent=1, sort_keys=False)
    sys.stdout.write('\n')
    return code


if __name__ == '__main__':
    sys.exit(main())
