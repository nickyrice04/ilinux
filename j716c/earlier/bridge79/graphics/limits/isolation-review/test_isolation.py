#!/usr/bin/env python3
"""Synthetic tests of the sigterm and sigkill scenarios of contain_check.py, before and after isolation.patch.

Everything is in memory: a fake clock, user manager, processes and entry files. No scope, signal, child process or
systemctl. Compare the archived original with the integrated diagnostic, or pass --proposal to test isolation.patch.
"""
import hashlib
import importlib.util
import re
import signal
import sys
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK = HERE.parent / 'contain_check.py'
BASE = 'ab9f42aa0efb3d2e44beba47dff84957fa5b30bd9527b32dc9c6cfa89671d976'
SEQUENCE = ('refusal', 'preexisting', 'sigterm', 'sigkill')     # the order of a full run; these leave entry files


def patched(text, reverse=False):
    """Apply isolation.patch to text, exactly: line numbers and context must match."""
    src, out, pos = text.splitlines(True), [], 0
    drop, add = '+-' if reverse else '-+'
    for line in (HERE / 'isolation.patch').read_text().splitlines(True)[2:]:
        m = re.match(r'@@ -(\d+),\d+ \+(\d+),\d+ @@', line)
        if m:
            start = int(m[2 if reverse else 1]) - 1
            out += src[pos:start]
            pos = start
        elif line[0] == add:
            out.append(line[1:])
        else:
            assert src[pos] == line[1:], (pos + 1, line)
            pos += 1
            if line[0] != drop:
                out.append(line[1:])
    return ''.join(out + src[pos:])


ORIGINAL = (HERE.parent / 'before' / 'contain_check.py.txt').read_text()
if hashlib.sha256(ORIGINAL.encode()).hexdigest() != BASE:
    raise ValueError('changed diagnostic archive')
PROPOSAL = '--proposal' in sys.argv
if PROPOSAL:
    sys.argv.remove('--proposal')
PATCHED = patched(ORIGINAL) if PROPOSAL else CHECK.read_text()

spec = importlib.util.spec_from_file_location('b79limits', HERE.parent.parent / 'tools' / 'b79limits.py')
L = importlib.util.module_from_spec(spec)
sys.modules['b79limits'] = L
spec.loader.exec_module(L)


class Entry:
    """A path in the fake .entry directory."""
    def __init__(self, sim, name=''):
        self.sim, self.name = sim, name

    parent = property(lambda self: self)
    def mkdir(self, **kw): pass
    def __truediv__(self, name): return Entry(self.sim, name)
    def __str__(self): return '/work/' + self.name
    def glob(self, pattern): return [Entry(self.sim, n) for n in self.sim.entries]


class Proc:
    def __init__(self, sim, pid, kind):
        self.sim, self.pid, self.kind, self.rc, self.reaped = sim, pid, kind, None, False

    def poll(self):
        self.reaped = self.reaped or self.rc is not None
        return self.rc

    def wait(self): return self.poll()
    def kill(self): self.sim.kill(self.pid, signal.SIGKILL)


class Sim:
    """The user manager and its processes. fault: what goes wrong in the child of the signal scenarios."""
    python, systemctl, systemd_run, out = '/py', '/ctl', '/run', None

    def __init__(self, fault=None, boot=0.3, setup=0.5):
        self.fault, self.boot, self.setup = fault, boot, setup
        self.t, self.pids, self.events, self.seq = 1000.0, 100, [], 0
        self.environ, self.units, self.entries, self.procs, self.sent = {}, {}, {}, {}, []

    # The Host interface
    def now(self): return 1766300000.0 + self.t
    def mono(self): return self.t
    def pid(self): return 42

    def at(self, delay, action):
        self.seq += 1
        self.events.append((self.t + delay, self.seq, action))

    def sleep(self, s):
        end = self.t + s
        while self.events and min(self.events)[0] <= end:
            event = min(self.events)
            self.events.remove(event)
            self.t = max(self.t, event[0])
            event[2]()
        self.t = end

    def scope(self, unit, owner, runtime, stamp, outer, state='contained'):
        """systemd creates the scope now, the runner answers after `setup` seconds, RuntimeMaxSec ends it."""
        self.units[unit] = owner
        ends = self.t + runtime

        def answer():
            if unit in self.units:
                self.entries[unit + '.json'] = dict(state=state, unit=unit, stamp=stamp, outer_pid=outer, pid=owner.pid,
                                                    ends_mono=ends)
                if state != 'contained':
                    self.end(unit, 2)
        if self.fault != 'mute' or outer == 42:
            self.at(self.setup, answer)
        self.at(runtime, lambda: self.end(unit, -15))

    def end(self, unit, rc):
        owner = self.units.pop(unit, None)
        if owner and owner.rc is None:
            owner.rc = rc

    def spawn(self, argv, env):
        self.pids += 1
        proc = self.procs[self.pids] = Proc(self, self.pids, 'runner')
        if 'outer' in argv:
            proc.kind, proc.started = 'entry', self.t
            name = argv[argv.index('outer') + 1]
            given = argv[argv.index('outer') + 3:]
            self.at(self.boot, lambda: self.entry_process(proc, name, given))
        elif argv[0] == self.systemd_run:
            runtime = int(next(a for a in argv if a.startswith('RuntimeMaxSec=')).split('=')[1])
            self.scope(env['B79G_SCOPE'], proc, runtime, env['B79G_STAMP'], 42)
        else:                                       # the runner without a scope
            unit = env['B79G_SCOPE']
            self.entries[unit + '.json'] = dict(state='refused', unit=unit, stamp=env['B79G_STAMP'], outer_pid=42,
                                                problems=['scope unit: got x, want y'])
            proc.rc = 2
        return proc

    def entry_process(self, proc, name, given):
        """What outer() does once Python is up."""
        if proc.rc is not None:
            return
        proc.unit = None
        if self.fault == 'launch':                  # systemd-run failed: outer() prints it and exits 0
            proc.rc = 0
            return
        stamp = given[0] if given else CC.scenario_stamp(self.now(), list(CC.SCENARIOS).index(name))
        proc.unit = L.unit_name(CC.BUILD, CC.SUBSET, stamp, proc.pid)
        self.pids += 1
        proc.runner = Proc(self, self.pids, 'runner')
        self.scope(proc.unit, proc.runner, 15, stamp, proc.pid, 'refused' if self.fault == 'refused' else 'contained')

        def watch():                                # run_scoped() returns when its runner has ended
            if proc.rc is None:
                if proc.runner.rc is None:
                    self.at(0.2, watch)
                else:
                    proc.rc = 0
                    self.entries.pop(proc.unit + '.json', None)
        self.at(0.2, watch)

    def kill(self, pid, sig):
        proc = self.procs[pid]
        if proc.reaped:
            raise ProcessLookupError(pid)
        self.sent.append((pid, proc.kind, int(sig), dict(self.units), proc))
        if proc.kind == 'runner':
            for unit in [u for u, p in self.units.items() if p is proc]:
                self.end(unit, -int(sig))
            proc.rc = -int(sig) if proc.rc is None else proc.rc
            return
        unit = getattr(proc, 'unit', None)
        if self.fault == 'deaf' and sig == signal.SIGTERM:
            return
        proc.rc = -int(sig)
        if unit and self.fault == 'hits-companion':
            for u in [u for u in self.units if u != unit]:
                self.end(u, -9)
        if unit and self.fault != 'outlives':
            answered = unit + '.json' in self.entries
            if sig == signal.SIGTERM or answered:   # without a handshake there is no parent-death signal yet
                self.end(unit, -9)
            if sig == signal.SIGTERM:
                self.entries.pop(unit + '.json', None)

    def run(self, argv):
        unit = argv[-1]
        if 'show' in argv:
            if self.fault == 'no-manager':
                return None, '', ''
            up = unit in self.units
            return 0, f'ActiveState={"active" if up else "inactive"}\nLoadState={"loaded" if up else "not-found"}\n', ''
        assert 'kill' in argv, argv
        self.end(unit, -9)
        return 0, '', ''


def load(text):
    m = types.ModuleType('contain_check')
    m.__file__ = str(CHECK)
    exec(compile(text, 'contain_check.py', 'exec'), m.__dict__)
    return m


CC = None


def sequence(text, names=SEQUENCE, **kw):
    """Run scenarios through the real run_one() and judge(). Returns ({name: problems}, sim)."""
    global CC
    CC, sim = load(text), Sim(**kw)
    saved = L.HOST, L.read_entry, L.entry_path, L.before_scope
    L.HOST = sim
    L.read_entry = lambda p: dict(sim.entries[p.name]) if p.name in sim.entries else None
    L.entry_path = lambda work, unit: Entry(sim, unit + '.json')
    L.before_scope = lambda unit: ({'exit': 2 if unit in sim.units else 6}, None)
    problems = {}
    try:
        for name in names:
            stamp = CC.scenario_stamp(sim.now(), list(CC.SCENARIOS).index(name))
            problems[name] = CC.run_one(name, Entry(sim), stamp, sim)['problems']
    finally:
        L.HOST, L.read_entry, L.entry_path, L.before_scope = saved
    return problems, sim


def signals(sim):
    """(signal, whether that entry process had an active scope) for each signal sent to an entry process."""
    return [(sig, getattr(p, 'unit', None) in units) for _, kind, sig, units, p in sim.sent if kind == 'entry']


TERM, KILL = int(signal.SIGTERM), int(signal.SIGKILL)
FAULTS = {'launch': SEQUENCE[2:], 'refused': SEQUENCE[2:], 'mute': SEQUENCE[2:], 'no-manager': SEQUENCE[2:],
          'outlives': SEQUENCE[2:], 'hits-companion': SEQUENCE[2:], 'deaf': ('sigterm',)}


class Original(unittest.TestCase):
    def test_sequence_passes_without_testing_anything(self):
        """The flaw: both scenarios pass although the signalled process never had a scope."""
        problems, sim = sequence(ORIGINAL)
        self.assertEqual(problems, {n: [] for n in SEQUENCE})
        self.assertEqual(signals(sim), [(TERM, False), (KILL, False)])

    def test_sequence_hides_broken_isolation(self):
        """Negative control for this file: these faults are real, and the unpatched check reports none of them."""
        for fault in sorted(set(FAULTS) - {'no-manager'}):
            problems, _ = sequence(ORIGINAL, fault=fault)
            self.assertEqual(problems, {n: [] for n in SEQUENCE}, fault)

    def test_alone(self):
        """Run alone it works, but a refusal passes and a failed launch aborts the run."""
        problems, sim = sequence(ORIGINAL, names=['sigkill'])
        self.assertEqual((problems, signals(sim)), ({'sigkill': []}, [(KILL, True)]))
        for name, sig in (('sigterm', TERM), ('sigkill', KILL)):
            problems, sim = sequence(ORIGINAL, names=[name], fault='refused')
            self.assertEqual((problems, signals(sim)), ({name: []}, [(sig, False)]))
        with self.assertRaises(ProcessLookupError):
            sequence(ORIGINAL, names=['sigkill'], fault='launch')


class Patched(unittest.TestCase):
    def test_sequence_signals_a_live_scope(self):
        problems, sim = sequence(PATCHED)
        self.assertEqual(problems, {n: [] for n in SEQUENCE})
        self.assertEqual(signals(sim), [(TERM, True), (KILL, True)])
        self.assertFalse(sim.units)

    def test_slow_start_is_no_false_alarm(self):
        problems, sim = sequence(PATCHED, setup=9.0)
        self.assertEqual(problems, {n: [] for n in SEQUENCE})
        self.assertEqual(signals(sim), [(TERM, True), (KILL, True)])

    def test_every_fault_is_reported_and_cleaned_up(self):
        for fault, names in FAULTS.items():
            problems, sim = sequence(PATCHED, names=SEQUENCE[1:] if fault != 'no-manager' else names, fault=fault)
            for name in names:
                self.assertTrue(problems[name], (fault, name))
            if fault != 'no-manager':
                self.assertEqual(problems['preexisting'], [], fault)
            self.assertFalse(sim.units, fault)
            self.assertFalse([p.pid for p in sim.procs.values() if p.rc is None], fault)

    def test_an_end_by_runtime_does_not_count(self):
        """Judged alone: a scope that is gone, seen only after its own RuntimeMaxSec."""
        judge = load(PATCHED).judge
        good = dict(handshake=True, own_before='active', own_state='not-found', entry_rc=-KILL, own_left_s=9.0,
                    other_state='active')
        self.assertEqual(judge('sigkill', None, None, extra=good), [])
        for change in (dict(own_left_s=-0.1), dict(own_left_s=None), dict(entry_rc=0), dict(entry_rc=-TERM),
                       dict(entry_rc=None), dict(own_before='inactive'), dict(handshake=False), dict(own_state=None),
                       dict(own_state='active'), dict(other_state='not-found')):
            self.assertEqual(len(judge('sigkill', None, None, extra=dict(good, **change))), 1, change)
        # The two signal cases of X3 in test_contain.py stay rejected
        self.assertTrue(judge('sigterm', None, None, extra={'own_state': 'active', 'other_state': 'active'}))
        self.assertTrue(judge('sigkill', None, None, extra={'own_state': 'not-found', 'other_state': 'inactive'}))


if __name__ == '__main__':
    unittest.main()
