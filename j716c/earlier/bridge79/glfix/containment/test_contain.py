"""Small offline tests. Scopes, cgroups, sensors and windows are fake. The only real children are short Python
commands and sleeps. The current tools are read, patched in memory and never changed.

    nice -n 19 prlimit --as=134217728 --cpu=15 --core=0 --fsize=1048576 -- python3 -IB test_contain.py
"""
import datetime as dt
import json
import os
from pathlib import Path
import re
import resource
import subprocess as sp
import sys
import tempfile
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import contain as K

PREFIX = 'summit/bridge79/glfix/'
PY = ['/usr/bin/python3', '-IBSc']


def patched(name, reverse=False):
    """Apply one file of the staged patch in memory, with no fuzz or offset."""
    old = (HERE.parent/name).read_text().splitlines()
    part = (HERE/'glfix-containment.patch').read_text().split(f'--- a/{PREFIX}{name}\n+++ b/{PREFIX}{name}\n')[1].split('\n--- a/')[0]
    drop, add = '+-' if reverse else '-+'
    out, at = [], 0
    for line in part.splitlines():
        if head := re.match(r'@@ -(\d+)\S* \+(\d+)', line):
            start = int(head[2 if reverse else 1]) - 1
            out += old[at:start]
            at = start
            continue
        if line[0] != add:
            if old[at:at+1] != [line[1:]]:
                raise ValueError(f'{name} differs from the reviewed source at line {at+1}')
            at += 1
        if line[0] != drop:
            out.append(line[1:])
    return '\n'.join(out + old[at:]) + '\n'


def versions(name):
    """(before, after) whether or not the patch has been applied to the project."""
    text = (HERE.parent/name).read_text()
    try:
        return text, patched(name)
    except ValueError:
        return patched(name, reverse=True), text


def load(text, label):
    module = ModuleType(label)
    module.__file__ = str(HERE.parent/'tools/common.py')
    exec(compile(text, label, 'exec'), module.__dict__)
    return module


OLD, NEW = (load(text, label) for text, label in zip(versions('tools/common.py'), ('old', 'new')))
GOOD = dict(C=50.0, ac=1, W=10.0, avail_mib=60000)


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def job(self, module, argv, *readings, blocked=lambda: (False, ''), timeout=20, **options):
        """Run the real guard on a tiny child. The last fake reading repeats."""
        rows = [dict(GOOD, **r) for r in readings] or [GOOD]
        sense = lambda: dict(rows.pop(0) if len(rows) > 1 else rows[0], t=time.monotonic())
        return module.guarded(argv, self.dir/'log', self.dir/'sensors', timeout, nice=0, sleep=0.05,
                              sense_fn=sense, blocked_fn=blocked, **options)


class Guard(Base):
    SLEEP = ['/usr/bin/sleep', '20']

    def test_negative_control_current_guard(self):
        """The same fake readings on both versions. The current guard must show both faults for this to pass."""
        # A lasting shortage: paused with its memory held until the whole timeout is used, against stopped at once.
        old, new = (self.job(m, self.SLEEP, {}, {}, dict(avail_mib=100), timeout=1) for m in (OLD, NEW))
        self.assertEqual((old['stop'], old['paused_s'] > 0.5), ('timeout', True))
        self.assertEqual((new['stop'], new['paused_s']), ('memory', 0))
        self.assertLess(new['wall_s'], 0.8)
        # Repeated short pauses, one fake second per reading. Each resume extends the current timeout of 20 s, so
        # only the fake slot deadline at 60 s ends that job.
        stops = []
        for module in (OLD, NEW):
            clock, wave = [0], [50]*2 + ([85]*5 + [60])*20
            def sense():
                clock[0] += 1
                return dict(GOOD, C=float(wave[clock[0]]), t=clock[0])
            with mock.patch.object(module, 'time', SimpleNamespace(monotonic=lambda: clock[0], time=lambda: clock[0])):
                rec = module.guarded(self.SLEEP, self.dir/'log', self.dir/'sensors', 20, nice=0, sleep=0.01, deadline=60,
                                     sense_fn=sense, blocked_fn=lambda: (False, ''))
            stops.append((rec['stop'], rec['wall_s']))
        self.assertEqual(stops[0], ('slot deadline', 60))
        self.assertEqual(stops[1][0], 'timeout')
        self.assertLess(stops[1][1], 25)

    def test_every_hold_stops_a_running_job(self):
        for reading, why in ((dict(ac=0), 'not on AC'), (dict(C=None), 'die temperature unreadable'), (dict(avail_mib=None), 'available memory unreadable'),
                             (dict(C=90.0, avail_mib=100), 'memory')):
            with self.subTest(why):
                rec = self.job(NEW, self.SLEEP, {}, {}, reading)
                self.assertEqual((rec['stop'], rec['paused_s']), (why, 0))
        calls = iter([(False, '')]*3)
        self.assertEqual(self.job(NEW, self.SLEEP, blocked=lambda: next(calls, (True, 'closed')))['stop'], 'window: closed')

    def test_nothing_starts_when_held(self):
        with mock.patch.object(NEW.sp, 'Popen', side_effect=AssertionError('started')):
            for reading, blocked, why in ((dict(C=80.0), False, 'hot'), (dict(avail_mib=8191), False, 'memory'), ({}, True, 'window: x')):
                rec = self.job(NEW, self.SLEEP, reading, blocked=lambda: (blocked, 'x'))
                self.assertEqual((rec['rc'], rec['stop']), (None, 'not started: '+why))

    def test_cooling_pause_resumes_or_ends(self):
        rec = self.job(NEW, ['/usr/bin/sleep', '0.3'], {}, {}, *[dict(C=85.0)]*3, dict(C=75.0), dict(C=60.0))
        self.assertEqual((rec['rc'], rec['stop'], rec['paused_s'] > 0), (0, None, True))
        with mock.patch.object(NEW, 'COOL_MAX_S', 0.3):
            rec = self.job(NEW, self.SLEEP, {}, {}, dict(C=85.0))
        self.assertEqual(rec['stop'], 'still hot after the cooling limit')
        self.assertEqual(self.job(NEW, self.SLEEP, {}, {}, dict(C=85.0), timeout=0.3)['stop'], 'timeout')

    def test_output_is_bounded_and_never_silently_cut(self):
        with mock.patch.object(NEW, 'LOG_MAX', 5000):
            for code, size, stop in (("print('x'*4999)", 5000, None), ("print('x'*5000)", 5000, 'output incomplete'),
                                     ("while True: print('x'*999)", 5000, 'output incomplete')):
                rec = self.job(NEW, [*PY, code])
                self.assertEqual((rec['stop'], (self.dir/'log').stat().st_size), (stop, size))
        rec = self.job(NEW, [*PY, "print('ok', flush=True); import sys; print('err', file=sys.stderr); sys.exit(3)"])
        self.assertEqual((rec['rc'], rec['stop'], (self.dir/'log').read_text()), (3, None, 'ok\nerr\n'))


class Scope(Base):
    def fake(self, kind='build', **changes):
        """A fake /proc and cgroup tree with all limits in place, then one change."""
        p = K.PROFILES[kind]
        unit = changes.pop('unit', f'glfix-{kind}-{"a"*16}.scope')
        group, proc, work = self.dir/'cg/user.slice'/unit, self.dir/'proc', '/w'
        for folder in (group, proc/'self', proc/'1'):
            folder.mkdir(parents=True, exist_ok=True)
        files = {'memory.max': p['memory'], 'memory.swap.max': 0, 'pids.max': p['tasks'], 'memory.oom.group': 1,
                 'memory.events': 'low 0\nhigh 0\nmax 0\noom 0\noom_kill 0\noom_group_kill 0',
                 'pids.events': 'max 0'}
        for name, value in files.items():
            (group/name).write_text(f"{changes.pop(name, value)}\n")
        (proc/'1/comm').write_text(changes.pop('comm', 'bwrap')+'\n')
        (proc/'self/cgroup').write_text(changes.pop('cgroup', f'0::/user.slice/{unit}')+'\n')
        mounts = changes.pop('mounts', {'/w': 'tmpfs', '/tmp': 'tmpfs'})
        (proc/'self/mountinfo').write_text(''.join(f'9 1 0:9 / {m} rw - {t} x rw\n' for m, t in mounts.items()))
        sizes = {'/w': p['scratch'], '/tmp': p['tmp'], **changes.pop('sizes', {})}
        limits = {resource.RLIMIT_CORE: 0, resource.RLIMIT_FSIZE: K.FSIZE, **changes.pop('rlimits', {})}
        self.assertFalse(changes)
        return K.verify(('build',), Path(work), proc, self.dir/'cg', lambda m: SimpleNamespace(f_frsize=1, f_blocks=sizes[m]),
                        lambda which: (limits[which],)*2)

    def test_all_limits_required(self):
        self.assertEqual(self.fake(), [])
        for change, problem in (
                ({'memory.max': 'max'}, 'memory.max'), ({'memory.max': 12*K.GiB+4096}, 'memory.max'), ({'memory.swap.max': 'max'}, 'memory.swap.max'),
                ({'memory.swap.max': 4096}, 'memory.swap.max'), ({'pids.max': 'max'}, 'pids.max'), ({'memory.oom.group': 0}, 'memory.oom.group'),
                ({'comm': 'systemd'}, 'private PID namespace'), ({'mounts': {'/w': 'btrfs', '/tmp': 'tmpfs'}}, 'sized private scratch'),
                ({'mounts': {'/w': 'tmpfs'}}, 'sized private /tmp'), ({'sizes': {'/w': 64*K.GiB}}, 'sized private scratch'),
                ({'sizes': {'/tmp': 0}}, 'sized private /tmp'), ({'rlimits': {resource.RLIMIT_CORE: -1}}, 'core size'),
                ({'rlimits': {resource.RLIMIT_FSIZE: -1}}, 'file size')):
            with self.subTest(change):
                self.assertEqual(self.fake(**change), [problem])
        for change in ({'kind': 'shim'}, {'unit': 'app-terminal.scope'}, {'cgroup': '0::/'}, {'cgroup': '1:x:/a\n0::/b'}):
            self.assertEqual(len(self.fake(**change)), 1)

    def test_this_test_process_is_refused(self):
        with self.assertRaises(SystemExit):
            NEW.contained('light', 'build', 'shim')

    def test_command_has_every_limit(self):
        for kind, p in K.PROFILES.items():
            cmd = K.command(kind, 'u.scope', 77, Path('/w'), ['/e'])
            text = ' '.join(cmd)
            for part in (f"MemoryMax={p['memory']}", 'MemoryHigh=infinity', 'MemorySwapMax=0', f"TasksMax={p['tasks']}", 'OOMPolicy=kill', 'RuntimeMaxSec=77',
                         'TimeoutStopSec=3', '--scope', '--unshare-pid', '--unshare-net', '--die-with-parent', '--ro-bind / /', '--bind /e /e',
                         f"--perms 0700 --size {p['scratch']} --tmpfs /w"):
                self.assertIn(part, text)
            sized = [cmd[i-2] for i, a in enumerate(cmd) if a == '--tmpfs']
            self.assertEqual(sized, ['--size']*3)
            self.assertNotIn('--dev-bind', cmd)
            self.assertLess(p['scratch'] + p['tmp'] + int(NEW.TMP_SIZE), p['memory'])


class Session(Base):
    def host(self, now=dt.datetime.now(), minutes=60, blocked=(), **reading):
        window = [now.isoformat(), (now+dt.timedelta(minutes=minutes)).isoformat(), 'test']
        C = load(versions('tools/common.py')[1], 'host')
        (self.dir/'windows.json').write_text(json.dumps(dict(slots=[window], blocked=list(blocked))))
        C.WINDOWS, C.WORK, C.EVIDENCE, C.OUT = (self.dir/n for n in ('windows.json', 'work', 'evidence', 'out'))
        C.sense = lambda: dict(GOOD, t=0, **reading) if not reading else {**GOOD, 't': 0, **reading}
        return C

    def child(self, *results):
        child = mock.Mock()
        child.wait.side_effect = list(results)
        child.poll.return_value = None if isinstance(results[0], BaseException) else results[0]
        return child

    def test_enter(self):
        for results, ok, kills in (((0,), True, 0), ((1,), False, 0), ((sp.TimeoutExpired('x', 1), -9), False, 1)):
            child = self.child(*results)
            popen = mock.Mock(return_value=child)
            with mock.patch.object(K, 'DISK_FREE', 0):
                self.assertEqual(K.enter('build', self.host(), popen), ok)
            self.assertEqual(child.kill.call_count, kills)
        child = self.child(KeyboardInterrupt(), -9)
        with mock.patch.object(K, 'DISK_FREE', 0), self.assertRaises(KeyboardInterrupt):
            K.enter('build', self.host(), mock.Mock(return_value=child))
        child.kill.assert_called_once()

    def test_enter_refuses(self):
        soon = [[(dt.datetime.now()+dt.timedelta(minutes=5)).isoformat(), '2099-01-01', 'x']]
        never = mock.Mock(side_effect=AssertionError('started'))
        for C, text in ((self.host, dict(minutes=10)), (self.host, dict(blocked=soon)), (self.host, dict(avail_mib=20000)),
                        (self.host, dict(C=85.0)), (self.host, dict(ac=0)), (self.host, dict(avail_mib=None))):
            with self.subTest(text), mock.patch.object(K, 'DISK_FREE', 0), self.assertRaises(SystemExit):
                K.enter('build', C(**text), never)
        C = self.host()
        (C.WORK/'left').mkdir(parents=True)
        with mock.patch.object(K, 'DISK_FREE', 0), self.assertRaisesRegex(SystemExit, 'not empty'):
            K.enter('build', C, never)
        with self.assertRaisesRegex(SystemExit, 'patch first'):
            K.enter('build', OLD, never)
        for kind in K.PROFILES:         # The project's real windows are suspended.
            with self.assertRaises(SystemExit):
                K.enter(kind, NEW, never)

    def test_steps_stop_at_first_failure(self):
        C = SimpleNamespace(WORK=Path('/w'))
        for results, count in (([0, 0, 0], 3), ([0, 1, 0], 2), ([sp.TimeoutExpired('x', 1)], 1)):
            run = mock.Mock(side_effect=[r if isinstance(r, Exception) else SimpleNamespace(returncode=r) for r in results])
            with mock.patch.object(K, 'verify', return_value=[]), mock.patch('builtins.print'):
                if count == 3:
                    K.session('shim', 9, C, run)
                else:
                    self.assertRaises(SystemExit, K.session, 'shim', 9, C, run)
            self.assertEqual(run.call_count, count)
        run = mock.Mock()
        with self.assertRaises(SystemExit):     # No scope, no step.
            K.session('shim', 9, C, run)
        run.assert_not_called()


class Gates(unittest.TestCase):
    def test_every_heavy_entry_checks_window_then_containment(self):
        for name, slot, gate in (('build', "'preflight needs", "C.contained('light')"), ('build', "'not inside a granted", "C.contained('build')"),
                                 ('src', "'export needs", "C.contained('light', 'build')"), ('piglit', "'fetch needs", "C.contained('fetch')"),
                                 ('piglit', "'not inside a granted", "C.contained('build')"), ('launch', "'GPU mode refused: ' + why)\n    C.", "C.contained('gpu' if")):
            old, new = versions(f'tools/{name}.py')
            self.assertNotIn('C.contained', old)
            self.assertLess(0, new.index(gate) - new.index(slot), (name, gate))
            self.assertLess(new.index(gate) - new.index(slot), 130, (name, gate))
            self.assertEqual(new.count("'--tmpfs'"), new.count("'--size', C.TMP_SIZE, '--tmpfs'"))
        for old_line in ('def blocked_now', 'def light_ok', 'def gpu_slot_now', 'BUILD_HOT_C, BUILD_COOL_C = 80.0, 70.0',
                         'GPU_START_MAX_C, GPU_STOP_C = 60.0, 75.0', 'MIN_AVAIL_MIB = 8192'):
            self.assertTrue(all(old_line in text for text in versions('tools/common.py')))


if __name__ == '__main__':
    unittest.main()
