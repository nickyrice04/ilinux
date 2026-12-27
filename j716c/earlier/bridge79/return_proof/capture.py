#!/usr/bin/python3 -IB
"""Record the two attended recovery checks on the return to 58, or verify a saved record.

Only the 'record --attended' mode runs commands. A capture never grants permission
for a boot, workload, installation, repair, cleanup, or change to a marker.
"""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from return_proof import series

c, s, p = series.observations, series.screening, series.proof
B = '/var/lib/eyelinux-trial79-recovery'
SCHEMA = 'eye79-attended-pair/1'
SIZE = p.MAX * 4
ERRORS = series.INCOMPLETE + (subprocess.SubprocessError, KeyboardInterrupt)


def path_for(challenge):
    s.require(type(challenge) is str and p.HEX.fullmatch(challenge), 'challenge')
    suffix = s.digest(b'eye79-return\0' + challenge.encode('ascii'))
    return c.RECORDS / ('return-' + suffix + '.json')


def run(action):
    """Only the operator's two fixed, non-interactive diagnostic commands."""
    s.require(action in ('raw-esp', 'status'), 'command')
    argv = ['/usr/bin/sudo', '-n', '/usr/bin/python3', '-IB', B+'/ktrial.py',
            action, B+'/plan.json', '--live', '--confirm', 'adcef525220a']
    child = subprocess.Popen(argv, cwd='/', stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             env={'PATH': '/usr/bin', 'LC_ALL': 'C.UTF-8'})
    try:
        # Any extra output invalidates the exact transcript, including warnings.
        raw = c.capture(child, 120, action, maximum=p.MAX)
        return child.returncode, raw
    except BaseException:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=1)
        raise


def present(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def save(path, data):
    """No valid single-link record until both the file and the final name are flushed."""
    s.require(0 < len(data) <= SIZE, 'size')
    temp = path.with_suffix('.pending')
    st = c.private_records()
    if present(path):
        raise FileExistsError
    folder = os.open(c.RECORDS, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        s.require(os.path.samestat(st, os.fstat(folder)), 'directory')
        fd = os.open(temp.name, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY,
                     0o400, dir_fd=folder)
        with os.fdopen(fd, 'wb') as out:
            s.require(out.write(data) == len(data), 'short write')
            out.flush()
            os.fsync(out.fileno())
            obj = os.fstat(out.fileno())
            s.require(os.path.samestat(st, c.private_records()) and
                      os.path.samestat(obj, temp.lstat()) and stat.S_IMODE(obj.st_mode) == 0o400
                      and c.safe_file(temp, SIZE) == data, 'readback')
            os.link(temp.name, path.name, src_dir_fd=folder, dst_dir_fd=folder, follow_symlinks=False)
            os.fsync(folder)
            s.require(os.path.samestat(st, c.private_records()) and
                      all(os.path.samestat(obj, name.lstat()) for name in (temp, path))
                      and os.fstat(out.fileno()).st_nlink == 2, 'publication')
        # The removal is the last operation. Losing it in a power cut leaves
        # two links, so verification refuses even a byte-complete envelope.
        os.unlink(temp.name, dir_fd=folder)
    finally:
        os.close(folder)


def report(rc, reason, findings=()):
    return rc, dict(schema=SCHEMA, result=('recorded', 'contradiction', 'inconclusive')[rc],
                    reason=reason, findings=list(findings), approval=False, present_state=False)


def record(key, challenge):
    """For an attended return with a saved trial. Fail before status on any raw ambiguity."""
    stage = 'preconditions'
    try:
        c.check_environment()
        s.require(os.isatty(0) and os.isatty(1) and os.tcgetpgrp(0) == os.getpgrp(), 'foreground terminal')
        path = path_for(challenge)
        trial = c.load(key)
        s.require(trial['build'] == '79', 'trial')
        base = c.load('58-' + trial['reference'])
        c.lineage([base, trial])
        build, boot = c.machine()
        s.require(build == '58' and boot not in (base['boot'], trial['boot']), 'return boot')
        s.require(challenge not in (boot, base['boot'], trial['boot'], key[3:],
                                    trial['reference'], p.PLAN_SHA), 'reused id')
        plan_data = c.safe_file(p.PLAN, p.MAX)
        plan = p.load_plan(plan_data)
        s.require(plan['id'][:12] == 'adcef525220a', 'plan')
        if present(path) or present(path.with_suffix('.pending')):
            return report(2, 'challenge-already-recorded')

        stage = 'raw-esp'
        start = c.uptime()
        rc, raw = run('raw-esp')
        end = c.uptime()
        state, findings = p.read_raw(raw, plan)
        if findings:
            code, _ = p.report(findings)
            return report(code, stage, findings)
        expected = [p.VOLUME + '; state consumed',
                    *(f'  OK    {n:<34} {d}' for n, d, _ in p.raw_rows(plan))]
        s.require(rc == 0 and state == 'consumed' and p.lines(raw) == expected, 'raw')
        s.require(c.machine() == (build, boot), 'changed boot')
        middle = c.uptime()
        s.require(0 <= start <= end <= middle and middle-start < p.SPAN, 'clock')

        stage = 'status'
        rc, status = run('status')
        finish = c.uptime()
        after_build, after = c.machine()
        code, result = p.verify(raw, status, plan_data)
        if code:
            return report(code, stage, result['findings'])
        s.require(rc == 0 and (after_build, after) == (build, boot), 'status')

        stage = 'binding'
        binding = p.bind(raw, status, boot_before=boot, boot_after=after, trial_boot=trial['boot'],
                         challenge=challenge, times=(start, end, middle, finish))
        code, result = p.verify(raw, status, plan_data, binding, boot, challenge)
        s.require(code == 0 and result['scope'] == 'bound-capture' and
                  c.tools() == trial['suite'], 'binding')

        stage = 'save'
        data = s.encoded(dict(schema=SCHEMA, trial=key, raw=raw.decode('ascii'),
                              status=status.decode('ascii'), binding=binding.decode('ascii')))
        save(path, data)
        return report(0, 'pair-saved-awaiting-return-observation')
    except ERRORS:
        return report(2, stage)


def verify(key, challenge):
    """Offline only. The independent challenge selects the saved envelope."""
    try:
        path = path_for(challenge)
        c.private_records()
        s.require(not present(path.with_suffix('.pending')) and
                  stat.S_IMODE(path.lstat().st_mode) == 0o400, 'mode')
        data = c.safe_file(path, SIZE)
        envelope = s.decode(data)
        s.require(data == s.encoded(envelope) and envelope['schema'] == SCHEMA and
                  set(envelope) == {'schema', 'trial', 'raw', 'status', 'binding'}, 'envelope')
        raw, status, binding = (envelope[k].encode('ascii') for k in ('raw', 'status', 'binding'))
        code, result = series.check(key, raw, status, binding, challenge, c.safe_file(p.PLAN, p.MAX))
        if not code:
            s.require(c.load(key)['after_trial'] == envelope['trial'], 'trial')
        return code, result
    except ERRORS:
        return series.result(2, 'invalid-capture')


def main(argv=None):
    try:
        parser = p.Parser(description=__doc__, allow_abbrev=False)
        modes = parser.add_subparsers(dest='mode', required=True, parser_class=p.Parser)
        make = modes.add_parser('record', allow_abbrev=False)
        make.add_argument('--attended', action='store_true', required=True)
        make.add_argument('--trial-key', required=True)
        check = modes.add_parser('verify', allow_abbrev=False)
        check.add_argument('--return-key', required=True)
        for op in (make, check):
            op.add_argument('--challenge', required=True)
        opt = parser.parse_args(argv)
        if opt.mode == 'record':
            rc, result = record(opt.trial_key, opt.challenge)
        else:
            rc, result = verify(opt.return_key, opt.challenge)
    except ERRORS:
        rc, result = report(2, 'usage')
    print(json.dumps(result, sort_keys=True))
    return rc


if __name__ == '__main__':
    sys.exit(main())
