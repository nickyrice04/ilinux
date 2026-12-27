"""Tests on made-up readings only. Any attempt to read this machine's memory state fails the test.

    test_headroom.py          run the tests
    test_headroom.py show     print the made-up samples as the tool would show them
"""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import headroom as H

HEALTH = HERE.parents[1]/'eyelinux/src/health.py'
KIB = 1024
SHM = 65_548_320_768            # Capacity in the incident report. RAM below is twice that, the tmpfs default.
TOTAL = 2*SHM//KIB


def live(*_, **__):
    raise AssertionError('live read')


H.os = SimpleNamespace(open=live, read=live, close=live, lstat=live, statvfs=live)


def space(free=SHM-496*KIB, files=4_000_000, files_free=3_999_900):
    block = 16384
    return SimpleNamespace(f_frsize=block, f_blocks=SHM//block, f_bavail=free//block, f_files=files, f_favail=files_free)


def readings(available=111 << 20, everywhere=600_000, swap=(0, 0), some='0.00', full='0.00', kills=0, **changes):
    files = dict(
        meminfo=f'MemTotal:       {TOTAL} kB\nMemFree:        1000 kB\nMemAvailable:   {available} kB\nSwapCached:            0 kB\n'
                f'SwapTotal:      {swap[0]} kB\nSwapFree:       {swap[1]} kB\nShmem:          {everywhere} kB\nShmemHugePages:        0 kB\n',
        pressure=f'some avg10={some} avg60=0.50 avg300=0.10 total=12345\nfull avg10={full} avg60=0.20 avg300=0.05 total=2345\n',
        vmstat=f'nr_free_pages 1\noom_kill {kills}\noom_kill_extra 9\n')
    files = {k: v.encode() for k, v in files.items()} | changes
    def read(name):
        if isinstance(files[name], Exception):
            raise files[name]
        return files[name]
    return read


SAMPLES = {
    'healthy': (readings(), space()),
    'incident-like, RAM exhausted': (readings(available=700_000, everywhere=67_832_480, some='62.00', full='48.00', kills=1), space(free=0)),
    'incident-like, after the kill': (readings(available=56_000_000, everywhere=67_832_480, kills=1), space(free=0)),
    'shared memory near full, RAM fine': (readings(), space(free=SHM//20)),
    'shared files near the limit': (readings(), space(files_free=1000)),
}


def take(name):
    read, fs = SAMPLES[name]
    return H.sample(read, lambda: fs)


class Samples(unittest.TestCase):
    def test_no_double_meminfo_read(self):
        read = mock.Mock(side_effect=readings())
        H.sample(read, space)
        self.assertEqual(read.call_args_list, [mock.call(k) for k in ('meminfo', 'pressure', 'vmstat')])

    def test_raw_thresholds_before_rounding(self):
        for delta in (-1, 1):
            read = readings(available=TOTAL//20+delta, swap=(1_000_000, 100_000+delta))
            result = H.sample(read, lambda: space(free=SHM//10+delta*16384, files_free=400_000+delta))
            self.assertEqual(result['ram']['available_pct'], 5.0)
            self.assertEqual(result['shared_memory']['used_pct'], 90.0)
            self.assertEqual(result['shared_memory']['files_used_pct'], 90.0)
            for signal in ('shared-space-low', 'shared-files-low', 'ram-low'):
                self.assertEqual(signal in result['attention'], delta < 0)
            self.assertEqual('swap-full' in result['notes'], delta < 0)

    def test_each_signal_is_separate(self):
        expected = {
            'healthy': ([], ['no-swap']),
            'incident-like, RAM exhausted': (['shared-space-low', 'ram-low', 'memory-stalls'], ['no-swap', 'oom-earlier']),
            # The case the desktop hit: RAM is back, but the compositor's shared write can still fail.
            'incident-like, after the kill': (['shared-space-low'], ['no-swap', 'oom-earlier']),
            'shared memory near full, RAM fine': (['shared-space-low'], ['no-swap']),
            'shared files near the limit': (['shared-files-low'], ['no-swap'])}
        for name, (low, notes) in expected.items():
            with self.subTest(name):
                r = take(name)
                self.assertEqual((list(r['attention']), list(r['notes']), r['unknown']), (low, notes, {}))
        r = take('incident-like, after the kill')
        self.assertEqual((r['shared_memory']['free_mib'], r['ram']['available_mib'], r['oom_kills_since_start']), (0, 54687, 1))

    def test_ram_low_with_empty_shared_memory(self):
        r = H.sample(readings(available=3_000_000), space)
        self.assertEqual((list(r['attention']), 'space-is-not-ram' in r['notes']), (['ram-low'], True))

    def test_stalls_alone(self):
        for some, full, low in (('9.99', '4.99', []), ('10.00', '0.00', ['memory-stalls']), ('0.00', '5.00', ['memory-stalls'])):
            self.assertEqual(list(H.sample(readings(some=some, full=full), space)['attention']), low)

    def test_swap(self):
        self.assertEqual(take('healthy')['swap'], dict(total_mib=0, free_mib=0))
        for swap, notes in (((8 << 20, 8 << 20), []), ((8 << 20, 1000), ['swap-full'])):
            r = H.sample(readings(swap=swap), space)
            self.assertEqual((list(r['notes']), r['attention']), (notes, {}))

    def test_missing_is_unknown_and_never_zero(self):
        gone = FileNotFoundError()
        r = H.sample(readings(meminfo=gone, pressure=gone, vmstat=gone), mock.Mock(side_effect=PermissionError))
        self.assertEqual(set(r['unknown']), set(H.UNKNOWN))
        self.assertEqual([r[k] for k in ('shared_memory', 'ram', 'swap', 'stalls', 'oom_kills_since_start')], [None]*5)
        self.assertEqual(H.text(r).count('unknown\n'), 6)
        self.assertNotIn('No low reading', H.text(r))
        r = H.sample(readings(pressure=OSError()), space)       # Other readings still count.
        self.assertEqual((list(r['unknown']), r['ram']['available_mib']), (['stalls'], 111*KIB))
        no_limit = H.sample(readings(), lambda: space(files=0, files_free=0))
        self.assertEqual((no_limit['shared_memory']['files_used_pct'], no_limit['unknown']), (None, {}))

    def test_malformed_and_huge(self):
        good = readings()
        info, wait = good('meminfo'), good('pressure')
        for name, data, unknown in (
                ('meminfo', info*2, ['ram', 'swap']), ('meminfo', info+b'x'*H.LIMIT, ['ram', 'swap']), ('meminfo', b'', ['ram', 'swap']),
                ('meminfo', re.sub(rb'MemAvailable: +\d+', b'MemAvailable: '+b'9'*400, info), ['ram']),
                ('meminfo', re.sub(rb'MemAvailable: +\d+', b'MemAvailable: %d' % (TOTAL+1), info), ['ram']),
                ('meminfo', re.sub(rb'MemAvailable: +\d+', b'MemAvailable: -5', info), ['ram']),
                ('pressure', wait.replace(b'avg10=0.00', b'avg10=101.00'), ['stalls']), ('pressure', wait.replace(b'0.00', b'nan'), ['stalls']),
                ('pressure', wait.split(b'\n')[0], ['stalls']), ('vmstat', b'oom_kill '+b'1'*5000, ['oom-kills']),
                ('vmstat', b'nr_free_pages 1\n', ['oom-kills']), ('vmstat', b'\xff\0'*100, ['oom-kills'])):
            with self.subTest(name, data=data[-40:]):
                self.assertEqual(list(H.sample(readings(**{name: data}), space)['unknown']), unknown)
        for fs in (space(free=SHM*2), space(files_free=5_000_000), SimpleNamespace(), space(free=-16384),
                   SimpleNamespace(**{**vars(space()), 'f_blocks': 1 << 60})):
            self.assertEqual(list(H.sample(good, lambda: fs)['unknown']), ['shared-memory'])


class Reading(unittest.TestCase):
    def fake(self, **calls):
        return mock.patch.object(H, 'os', SimpleNamespace(**{k: getattr(os, k) for k in dir(os) if k.startswith('O_')}, **calls))

    def test_read_is_bounded(self):
        for pieces, size in (([b'ab', b'c', b''], 3), (None, None)):
            total, close = [], mock.Mock()
            def read(fd, count):
                total.append(min(count, 4096))
                return pieces.pop(0) if pieces is not None else b'x'*min(count, 4096)
            with self.fake(open=lambda *_: 7, read=read, close=close):
                if pieces is None:                      # A source that never ends.
                    self.assertRaises(ValueError, H.read_file, 'vmstat')
                    self.assertEqual(sum(total), H.LIMIT+1)
                else:
                    self.assertEqual(len(H.read_file('vmstat')), size)
            close.assert_called_once_with(7)

    def test_shared_memory_must_be_its_own_mount(self):
        def status(mode, device):
            return lambda p: SimpleNamespace(st_mode=mode if p == H.SHM else stat.S_IFDIR, st_dev=device if p == H.SHM else 1)
        for mode, device, ok in ((stat.S_IFDIR, 2, True), (stat.S_IFDIR, 1, False), (stat.S_IFLNK, 2, False)):
            with self.fake(lstat=status(mode, device), statvfs=lambda p: 'space'):
                if ok:
                    self.assertEqual(H.read_shared(), 'space')
                else:
                    self.assertRaises(ValueError, H.read_shared)


class Output(unittest.TestCase):
    def test_exit_codes(self):
        partial = H.sample(readings(vmstat=OSError()), space)
        for r, code in ((take('healthy'), 0), (take('incident-like, after the kill'), 1), (partial, 2)):
            for args in ([], ['--json']):
                with mock.patch.object(H, 'sample', return_value=r), contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(H.main(args), code)
            self.assertEqual(json.loads(out.getvalue()), json.loads(json.dumps(r)))

    def test_wording_and_privacy(self):
        texts = [H.text(take(name)) + json.dumps(take(name)) for name in SAMPLES]
        for text in texts:
            self.assertIn('cannot tell whether a job will fit', text)
            self.assertNotRegex(text, r'(?i)/dev|/proc|/run|/home|\bpid\b|\bleak|\bsafe\b|healthy|\bOK\b')
        self.assertIn('0 MiB free of 61.0 GiB, 100.0% used', texts[2])
        self.assertLess(max(map(len, texts)), 8192)


def health(patched):
    text = HEALTH.read_text()
    diff = (HERE/'eyelinux-health.patch').read_text().splitlines()[2:]
    new = []
    lines, at = text.splitlines(), 0
    for line in diff:
        if head := re.match(r'@@ -(\d+)', line):
            new += lines[at:int(head[1])-1]
            at = int(head[1])-1
            continue
        if line[:1] != '+':
            assert lines[at] == line[1:], 'health.py differs from the reviewed source'
            at += 1
        if line[:1] != '-':
            new.append(line[1:])
    module = ModuleType('health')
    exec(compile('\n'.join(new+lines[at:])+'\n' if patched else text, 'health.py', 'exec'), module.__dict__)
    return module


class Health(unittest.TestCase):
    BASE = dict(kernel='7.3', full=False, verified=[], failures=[], notes=['n'], devices=dict(camera=True), devices_ready=True)

    def call(self, patched, args, failures=(), helper=None):
        """Run main() with fake snapshots and a fake helper. No subprocess can start."""
        module = health(patched)
        base = {**self.BASE, 'failures': list(failures), 'full': '--snapshot' not in args}
        run = mock.Mock(side_effect=helper if isinstance(helper, Exception) else None, return_value=helper)
        old = os.umask(0o077)
        try:
            with mock.patch.multiple(module, snapshot=lambda: base, report=lambda: base, run=run), \
                    mock.patch.object(module.sp, 'run', side_effect=AssertionError('process')), \
                    mock.patch.object(sys, 'argv', ['eyelinux-health', *args]), contextlib.redirect_stdout(io.StringIO()) as out:
                return module.main(), out.getvalue(), run.call_count
        finally:
            os.umask(old)

    def test_existing_keys_and_exit_status_are_stable(self):
        for name in SAMPLES:
            raw = json.dumps(take(name))
            for failures in ((), ('Device check failed',)):
                old, new = (self.call(p, ['--snapshot', '--json'], failures, raw) for p in (False, True))
                before, after = json.loads(old[1]), json.loads(new[1])
                self.assertEqual(new[0], old[0])
                self.assertEqual(new[0], int(bool(failures)))
                self.assertEqual(after.pop('headroom'), json.loads(raw))
                self.assertEqual(after, before)
                old, new = (self.call(p, ['--snapshot'], failures, raw) for p in (False, True))
                added = ''.join(f'Note {t}\n' for t in take(name)['attention'].values())
                self.assertEqual(new[:2], (old[0], old[1]+added))

    def test_helper_problem_leaves_output_unchanged(self):
        good = json.dumps(take('healthy'))
        for helper in (FileNotFoundError(), ValueError('x'), subprocess.TimeoutExpired('x', 1), '', '[]', '{}', '[' * 5000, 'x' * 9000,
                       good.replace('eyelinux-headroom/1', 'other/2'), good.replace('"notes": {', '"notes": {"x": 3, '),
                       good.replace('"oom_kills_since_start": 0', '"oom_kills_since_start": NaN'), good.replace('One sample', '\\ud800')):
            for args in (['--snapshot', '--json'], ['--snapshot']):
                with self.subTest(str(helper)[:40], args=args):
                    old, new = (self.call(p, args, (), helper) for p in (False, True))
                    self.assertEqual(new[:2], old[:2])

    def test_full_check_does_not_use_it(self):
        old, new = (self.call(p, ['--json'], (), json.dumps(take('healthy'))) for p in (False, True))
        self.assertEqual((new, new[2]), (old, 0))


if __name__ == '__main__':
    if sys.argv[1:] == ['show']:
        print('\n\n'.join(f'=== Made-up sample: {name}\n{H.text(take(name))}' for name in SAMPLES))
    else:
        unittest.main()
