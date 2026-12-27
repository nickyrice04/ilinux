"""Offline tests. No system power interface is used."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import suspend_check as sc


class Test(unittest.TestCase):
    def test_unsafe_live_stages_blocked_before_any_power_io(self):
        for mode in ('devices', 'platform'):
            with patch.object(sys, 'argv', ['suspend_check.py', '--test', mode]), \
                 patch.object(sc, 'check') as check, patch.object(sc, 'trial') as trial:
                with self.assertRaisesRegex(RuntimeError, 'restart'):
                    sc.main()
                check.assert_not_called()
                trial.assert_not_called()
            with patch.object(Path, 'open') as op:
                with self.assertRaisesRegex(RuntimeError, 'restart'):
                    sc.put(sc.LEVEL, mode)
                op.assert_not_called()

    def setUp(self):
        self.level = 'none'
        self.commands = []
        self.fault = None

    def get(self, p):
        self.assertEqual(p, sc.LEVEL)
        return '[' + self.level + ']'

    def send(self, p, value):
        self.commands.append(value)
        if p == sc.LEVEL:
            if self.fault != 'ignored':
                self.level = value
            if self.fault == 'partial' and value != 'none':
                raise OSError()
        else:
            self.assertEqual(p, sc.PM / 'state')
            self.assertEqual(value, 'freeze')
            self.assertIn(self.level, sc.MODES)
            if self.fault == 'driver':
                raise OSError()

    def test_levels(self):
        for level in sc.MODES:
            sc.trial(level, self.get, self.send)
            self.assertEqual(self.commands[-3:], [level, 'freeze', 'none'])
            self.assertEqual(self.level, 'none')

    def test_reject(self):
        for level in ['none', 'mem', 'deep', 'core']:
            with self.assertRaises(RuntimeError):
                sc.trial(level, self.get, self.send)
        self.level = 'devices'
        with self.assertRaises(RuntimeError):
            sc.trial('freezer', self.get, self.send)
        self.assertFalse(self.commands)

    def test_ignored(self):
        self.fault = 'ignored'
        with self.assertRaises(RuntimeError):
            sc.trial('devices', self.get, self.send)
        self.assertEqual(self.commands, ['devices'])

    def test_recovery(self):
        for self.fault in ['partial', 'driver']:
            with self.assertRaises(OSError):
                sc.trial('devices', self.get, self.send)
            self.assertEqual(self.level, 'none')


if __name__ == '__main__':
    unittest.main()
