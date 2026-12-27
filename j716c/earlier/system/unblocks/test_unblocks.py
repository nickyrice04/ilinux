"""Offline checks. No real lock, process, sleep or hardware read."""
import errno
import fcntl
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import candidates
from compare import COMMANDS
from fakes import NEVER, World, run

ONLY = fcntl.LOCK_EX | fcntl.LOCK_NB
CLEAR = 'holds the shared lock'


class Unblocks(unittest.TestCase):
    def each(self, check, ideas=tuple(candidates.IDEAS)):
        for name, source, args in COMMANDS:
            for idea in ideas:
                with self.subTest(command=name, idea=idea):
                    check(source(idea), args, idea)

    def test_sources_are_current(self):
        self.assertEqual(candidates.auto(), candidates.BUILT.read_text())
        for idea in ('explain', 'wait'):
            self.assertEqual((HERE/(idea+'.diff')).read_text(), candidates.diff(idea))
            compile(candidates.boost(idea), 'boost', 'exec')
            compile(candidates.auto(idea), 'auto', 'exec')

    def test_problem_today(self):
        def check(source, args, _):
            world = World(NEVER)
            status, text = run(source, args, world)
            self.assertEqual((status, world.started), (1, []))
            self.assertRegex(text, r'^(Boost stopped|Stopped): \[Errno 11\] Resource temporarily unavailable$')
        self.each(check, ['today'])

    def test_check_already_explains(self):
        world = World(NEVER)
        status, text = run(candidates.boost(), ['--check'], world)
        self.assertEqual((status, text), (1, 'Boost stopped: a boost or benchmark is active, please retry later'))

    def test_free_or_old_file_starts_at_once(self):
        def check(source, args, _):
            world = World(0)
            status, text = run(source, args, world)
            self.assertEqual((status, len(world.started), world.now-world.start), (0, 1, 0))
            self.assertNotIn(CLEAR, text)
        self.each(check)

    def test_refusal_is_clear_and_starts_nothing(self):
        def check(source, args, idea):
            world = World(NEVER)
            status, text = run(source, args, world)
            self.assertEqual((status, world.started), (1, []))
            for part in (CLEAR, 'Nothing was started', 'run this again', 'Ctrl+Z'):
                self.assertIn(part, text)
            self.assertNotIn('Errno', text)
            self.assertLessEqual(world.now-world.start, 0 if idea == 'explain' else 3.11)
        self.each(check, ['explain', 'wait'])

    def test_exclusion_is_unchanged(self):
        for holds in (0, .4, 2, NEVER):
            def check(source, args, idea):
                world = World(holds)
                run(source, args, world)
                self.assertEqual({op for _, op in world.tries}, {ONLY})
                self.assertEqual(len(world.opens), 1)
                self.assertTrue(world.file.closed)
                if idea == 'explain':
                    self.assertEqual(len(world.tries), 1)
                if holds == NEVER:
                    self.assertFalse(world.started)
            self.each(check)

    def test_other_errors_are_not_called_busy(self):
        for case in (dict(open_error=errno.ELOOP), dict(open_error=errno.EACCES), dict(lock_error=errno.ENOLCK)):
            def check(source, args, _):
                world = World(**case)
                status, text = run(source, args, world)
                self.assertEqual((status, world.started, world.now-world.start), (1, [], 0))
                self.assertNotIn(CLEAR, text)
                self.assertIn('Errno', text)
            self.each(check)

    def test_ctrl_c_while_waiting(self):
        def check(source, args, _):
            world = World(NEVER, interrupt_after=1)
            status, _text = run(source, args, world)
            self.assertEqual((status, world.started), (130, []))
        self.each(check, ['wait'])

    def test_moved_line_is_refused(self):
        with self.assertRaises(ValueError):
            candidates.edit('nothing here', 'explain')
        with self.assertRaises(ValueError):
            candidates.edit(candidates.OLD*2, 'explain')


if __name__ == '__main__':
    unittest.main()
