#!/usr/bin/python3 -IB
"""Offline check of the raw ESP and status transcripts saved after a build 79 trial.

It reads only the named files and the pinned plan. It never runs ktrial or inspects this machine.
A pass describes saved text. It is neither the present boot state nor approval for another trial.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

SUMMIT = Path(__file__).resolve().parents[2]
PLAN = (SUMMIT/'bootlab/validated/d6e7c4ad830dbdc7939eaec54feee7e560b4eba6b817e6b1028159def535dc9f'
        /'plans/c82817b6f0e1-guarded.json')
PLAN_SHA = '302c604504617f14ade0b4cc27f1d749af6bf892bd4ec3472710b4aca99d7eca'
VOLUME = 'FAT32, 4096-byte clusters, partition at byte 493594738688'   # From the 21 December report.
SCHEMA, BINDING = 'eye79-return-proof/1', 'eye79-return-capture/1'
MAX = 16384
SPAN = 300                      # Longest time in seconds from the raw check to the end of status.
TMP = '.ktrial-tmp'
HEX = re.compile('[0-9a-f]{64}')

# Fixed text only. Input, paths and exception messages never reach the output.
FINDINGS = {
    'usage': (2, 'Check the command options.'),
    'unreadable': (2, 'An input is missing, empty, too large or not a regular file.'),
    'plan-changed': (2, 'The saved plan is not the reviewed build 79 plan.'),
    'malformed': (2, 'A transcript is not complete, plain ktrial output.'),
    'row-missing': (2, 'A mandatory row is missing.'),
    'row-repeated': (2, 'A row appears more than once.'),
    'row-unknown': (2, 'A transcript has an unknown row.'),
    'row-order': (2, 'The rows are out of order.'),
    'other-volume': (2, 'The raw check describes a different volume layout.'),
    'pair-disagrees': (2, 'The transcripts report different states and cannot be one capture.'),
    'binding-malformed': (2, 'The capture record is invalid.'),
    'binding-files': (2, 'The capture record is for other transcripts or another plan.'),
    'binding-stale': (2, 'The capture record is for another boot or request.'),
    'binding-order': (2, 'The capture times are out of order or too far apart.'),
    'internal': (2, 'The check could not finish.'),
    'armed': (1, 'The build 79 request is still armed. The next start may try it.'),
    'deferred': (1, 'The request stayed armed across a restart. Stage 1 did not take it.'),
    'trial-running': (1, 'The trial was still running.'),
    'not-default': (1, 'The default build was not running.'),
    'wrong-slot': (1, 'The marker belongs to another trial.'),
    'not-spent': (1, 'No spent marker for this trial was recorded.'),
    'unexpected-state': (1, 'The trial files are removed, partial, promoted or foreign.'),
    'marker-count': (1, 'The raw volume does not show exactly one marker.'),
    'broken-volume': (1, 'The raw volume has a broken, shared or ambiguous entry.'),
    'default-changed': (1, 'The default Stage 2 does not match the plan.'),
    'fallback-changed': (1, 'The build 58 payload does not match the plan.'),
    'payload-changed': (1, 'A build 79 boot file does not match the plan.'),
    'modules-changed': (1, 'The build 79 modules are not complete.'),
    'leftover': (1, 'A temporary boot file remains.'),
    'reported-problem': (1, 'ktrial reported a problem.'),
}
LIMITS = ('unsigned text', 'no proof that build 79 reached Linux',
          'marker contents, build 58 payload and modules come from the mounted view only',
          'raw digests are 64-bit prefixes')
STATES = {'consumed': None, 'armed': 'armed', 'trial-running': 'trial-running', 'staged': 'not-spent',
          **dict.fromkeys(('clean', 'partial', 'foreign', 'promoted', 'unknown'), 'unexpected-state')}


class Stop(Exception):
    """A single reason to stop reading one input."""


def need(ok, code):
    if not ok:
        raise Stop(code)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_plan(data):
    need(digest(data) == PLAN_SHA, 'plan-changed')
    return json.loads(data)


def targets(plan):
    stage2 = plan['efi']['stage2']
    return {**{p: tuple(v) for p, v in plan['efi']['payload'].items()}, stage2['path']: (stage2['sha256'], stage2['size'])}


def lines(data):
    need(0 < len(data) <= MAX and data.endswith(b'\n') and re.fullmatch(rb'[\n\x20-\x7e]+', data), 'malformed')
    return data.decode('ascii')[:-1].split('\n')


def same_rows(found, wanted):
    """Exactly the wanted names, once each and in order."""
    need(len(set(found)) == len(found), 'row-repeated')
    need(not set(found) - set(wanted), 'row-unknown')
    need(not set(wanted) - set(found), 'row-missing')
    need(found == wanted, 'row-order')


def status_rows(plan):
    """The only status text that passes, as (name, value, finding if it differs)."""
    return [('state', 'consumed', 'unexpected-state'), ('running', 'default', 'not-default'),
            ('marker', f"spent {plan['efi']['stage2']['path']} (this trial)", 'not-spent'),
            ('modules', 'complete', 'modules-changed'), ('default Stage 2 unchanged', 'True', 'default-changed'),
            ('v10 payload unchanged', 'True', 'fallback-changed'), ('marker temp file', 'False', 'leftover'),
            *((f'efi {p}', 'expected', 'payload-changed') for p in sorted(targets(plan)))]


def raw_rows(plan, state='consumed'):
    """Rows ktrial prints for a state, with the only passing details."""
    rows = [("this plan's paths are consistent (no broken, shared or ambiguous entry)", 'ok', 'broken-volume'),
            ('one aura-try', 'aura-try', 'marker-count')]
    if state == 'armed':
        rows += [('marker data on a 4 KiB block', None, None), ('marker armed for this trial', None, None)]
    rows.append(('default Stage 2 unchanged', plan['base']['default_stage2_sha256'][:16], 'default-changed'))
    if state in ('armed', 'staged', 'consumed', 'trial-running'):
        rows += [(p, f'{size} bytes {sha[:16]}', 'payload-changed') for p, (sha, size) in targets(plan).items()]
    return [('raw ESP: '+name, detail, code) for name, detail, code in rows]


def read_status(data, plan):
    """Return the recorded state and every finding."""
    rows = []
    for line in lines(data):
        name, colon, value = line.partition(': ')
        need(colon, 'malformed')
        rows.append((name, value))
    ends = [name for name, _ in rows if name in ('problem', 'note')]
    need(ends == sorted(ends, reverse=True) and [n for n, _ in rows][len(rows)-len(ends):] == ends, 'row-order')
    body, tail = rows[:len(rows)-len(ends)], rows[len(rows)-len(ends):]
    paths = targets(plan)
    temporary = [n for n, v in body if v == 'tmp' and n in {f'efi {p}{TMP}' for p in paths}]
    need(len(set(temporary)) == len(temporary), 'row-repeated')
    body = [row for row in body if row[0] not in temporary]
    wanted = status_rows(plan)
    same_rows([name for name, _ in body], [name for name, _, _ in wanted])
    value = dict(body)
    mark = re.fullmatch(r'(?:(absent|unrecognized) |(armed|spent) (aurora/[A-Za-z0-9_.-]{1,80}\.bin)( \(this trial\))?)',
                        value['marker'])
    ours = bool(mark and mark[3] == plan['efi']['stage2']['path'])
    need(mark and ours == bool(mark[4]) and value['state'] in STATES
         and value['running'] in ('default', 'trial', 'other')
         and value['modules'] in ('absent', 'complete', 'changed', 'partial', 'removing', 'unexpected')
         and all(value[n] in ('True', 'False') for n in ('default Stage 2 unchanged', 'v10 payload unchanged', 'marker temp file'))
         and all(value[f'efi {p}'] in ('absent', 'expected', 'unexpected') for p in paths), 'malformed')
    armed = mark[2] == 'armed' and ours
    late = [text.startswith('still armed after a restart: ') for name, text in tail if name == 'note']
    need(late in ([], [True]) and (armed or not late), 'row-unknown')
    found = []
    for name, good, code in wanted:
        if value[name] == good:
            continue
        if name == 'state':
            code = STATES[value[name]]
        elif name == 'running' and value[name] == 'trial':
            code = 'trial-running'
        elif name == 'marker' and mark[3]:
            code = 'armed' if armed else 'wrong-slot'
        found.append(code)
    found += ['deferred']*bool(late) + ['leftover']*bool(temporary) + ['reported-problem']*('problem' in ends)
    return value['state'], found


def read_raw(data, plan):
    head, *body = lines(data)
    volume, split, state = head.partition('; state ')
    need(split and re.fullmatch(r'FAT(12|16|32), \d{1,9}-byte clusters, partition at byte \d{1,15}', volume)
         and state in STATES, 'malformed')
    need(volume == VOLUME, 'other-volume')
    wanted = raw_rows(plan, state)
    known = {name for name, _, _ in raw_rows(plan, 'armed')}
    names = []
    for line in body:
        need(re.match('  (OK   |BLOCK|WARN ) ', line), 'malformed')
        name = [n for n in known if line[8:].startswith(f'{n:<34} ')]
        need(name, 'row-unknown')
        names += name
    same_rows(names, [name for name, _, _ in wanted])
    found = [STATES[state]] if STATES[state] else []
    for line, (name, detail, code) in zip(body, wanted):
        if code and line != f'  OK    {name:<34} {detail}':
            found.append(code)
    return state, found


def boot_fingerprint(boot_id):
    """Match the per-boot value in check.py observations without keeping the boot ID."""
    need(re.fullmatch(rb'[0-9a-f-]{36}', boot_id), 'binding-malformed')
    return digest(b'eye79-passive\0'+boot_id)


def bind(raw, status, *, boot_before, boot_after, trial_boot, challenge, times):
    """Make a capture record from values the operator noted. Unsigned, so it is only their statement."""
    a, b, c, d = times
    doc = dict(schema=BINDING, plan=PLAN_SHA, boot_before=boot_before, boot_after=boot_after,
               trial_boot=trial_boot, challenge=challenge, raw=dict(sha256=digest(raw), start=a, end=b),
               status=dict(sha256=digest(status), start=c, end=d))
    data = (json.dumps(doc, sort_keys=True)+'\n').encode()
    check_binding(data, raw, status, boot_before, challenge)
    return data


def check_binding(data, raw, status, boot, challenge):
    """The expected boot and challenge must come from the operator, never from the record itself."""
    def unique(items):
        need(len(dict(items)) == len(items), 'binding-malformed')
        return dict(items)
    try:
        doc = json.loads(data.decode('ascii'), object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise Stop('binding-malformed') from None
    text = ('plan', 'boot_before', 'boot_after', 'trial_boot', 'challenge')
    need(type(doc) is dict and set(doc) == {'schema', 'raw', 'status', *text} and doc['schema'] == BINDING
         and all(type(doc[k]) is dict and set(doc[k]) == {'sha256', 'start', 'end'} for k in ('raw', 'status')), 'binding-malformed')
    hashes = [boot, challenge, *(doc[k] for k in text), doc['raw']['sha256'], doc['status']['sha256']]
    times = [doc[k][end] for k in ('raw', 'status') for end in ('start', 'end')]
    need(all(type(v) is str and HEX.fullmatch(v) for v in hashes)
         and all(type(t) in (int, float) and 0 <= t < 1e10 for t in times), 'binding-malformed')
    need(doc['plan'] == PLAN_SHA and doc['raw']['sha256'] == digest(raw) and doc['status']['sha256'] == digest(status), 'binding-files')
    need(doc['boot_before'] == doc['boot_after'] == boot != doc['trial_boot'] and doc['challenge'] == challenge, 'binding-stale')
    need(times == sorted(times) and times[3]-times[0] <= SPAN, 'binding-order')


def report(found, scope='archive'):
    found = list(dict.fromkeys(found))
    levels = {FINDINGS[code][0] for code in found}
    level = 1 if 1 in levels else 2 if levels else 0       # A recorded contradiction outranks a gap.
    result = ('return-recorded', 'return-not-established', 'inconclusive')[level]
    return level, dict(schema=SCHEMA, result=result, scope=scope, findings={c: FINDINGS[c][1] for c in found},
                       limits=LIMITS, present_state=False, approval=False)


def verify(raw, status, plan, binding=None, boot=None, challenge=None):
    """Check bytes only. Returns the exit code and a report with fixed text."""
    fresh = any(v is not None for v in (binding, boot, challenge))
    found, states = [], []
    try:
        plan = load_plan(plan)
    except Stop as stop:
        return report(stop.args)
    for reader, data in ((read_raw, raw), (read_status, status)):
        try:
            state, codes = reader(data, plan)
            states.append(state)
            found += codes
        except Stop as stop:
            found += stop.args
    if len(set(states)) == 2:
        found.append('pair-disagrees')
    if fresh:
        try:
            need(None not in (binding, boot, challenge), 'binding-malformed')
            check_binding(binding, raw, status, boot, challenge)
        except Stop as stop:
            found += stop.args
    if not found:       # A pass also requires the whole text, not just the parsed fields.
        text = [VOLUME+'; state consumed', *(f'  OK    {n:<34} {d}' for n, d, _ in raw_rows(plan))]
        if lines(raw) != text or lines(status) != [f'{n}: {v}' for n, v, _ in status_rows(plan)]:
            found.append('malformed')
    return report(found, 'bound-capture' if fresh and not found else 'archive' if not fresh else 'unbound')


def read_file(path):
    try:
        before = Path(path).lstat()
        need(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= MAX, 'unreadable')
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, 'rb') as f:
            def unchanged(st):
                return (stat.S_ISREG(st.st_mode) and st.st_dev == before.st_dev
                        and st.st_ino == before.st_ino and st.st_size == before.st_size
                        and st.st_ctime_ns == before.st_ctime_ns)
            need(unchanged(os.fstat(fd)), 'unreadable')
            data = f.read(before.st_size+1)
            need(len(data) == before.st_size and unchanged(os.fstat(fd))
                 and unchanged(Path(path).lstat()), 'unreadable')
        return data
    except (OSError, ValueError):
        raise Stop('unreadable') from None


class Parser(argparse.ArgumentParser):
    def error(self, message):       # The default message repeats the arguments.
        raise Stop('usage')


def main(argv=None):
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        sub = parser.add_subparsers(dest='action', required=True, parser_class=Parser)
        check = sub.add_parser('check', allow_abbrev=False, help='check a raw ESP and status pair')
        make = sub.add_parser('bind', allow_abbrev=False, help='print a capture record for a fresh pair')
        for command in (check, make):
            command.add_argument('raw')
            command.add_argument('status')
        check.add_argument('--binding', help='capture record. Also needs --boot and --challenge')
        check.add_argument('--boot', help='expected fingerprint of the return boot')
        check.add_argument('--challenge', help='value chosen before this capture')
        for name in ('--boot-before', '--boot-after', '--trial-boot', '--challenge'):
            make.add_argument(name, required=True)
        make.add_argument('--times', nargs=4, type=float, required=True, metavar='S',
                          help='boot-clock seconds at raw start, raw end, status start and status end')
        opt = parser.parse_args(argv)
        raw, status = read_file(opt.raw), read_file(opt.status)
        if opt.action == 'bind':
            sys.stdout.write(bind(raw, status, boot_before=opt.boot_before, boot_after=opt.boot_after,
                                  trial_boot=opt.trial_boot, challenge=opt.challenge, times=opt.times).decode())
            return 0
        code, result = verify(raw, status, read_file(PLAN), read_file(opt.binding) if opt.binding is not None else None,
                              opt.boot, opt.challenge)
    except Stop as stop:
        code, result = report(stop.args, 'none')
    except Exception:
        code, result = report(['internal'], 'none')
    print(json.dumps(result, indent=1))
    return code


if __name__ == '__main__':
    sys.exit(main())
