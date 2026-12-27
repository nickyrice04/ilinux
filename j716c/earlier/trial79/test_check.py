"""Simulate the handoff without root, an EFI filesystem or any hardware."""
import contextlib
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

class Trial(unittest.TestCase):
    def setUp(self):
        module = type(__import__('sys'))('helper')
        module.__file__ = str(Path(__file__).with_name('check'))
        exec(compile(Path(module.__file__).read_bytes(), module.__file__, 'exec'), vars(module))
        self.m = module
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.good = dict(kernel=module.TRIAL, ac='1', uptime=222, panel=['enabled'], render=['aurora'],
                         open_timeout='900', handle_boot='Y', die_mC='44000', panic='10',
                         devices={'verdict':'ready'}, verify_rc=0)

    def test_release(self):
        self.assertTrue(self.m.matches())

    def test_rejections(self):
        self.assertTrue(self.m.healthy(self.good))
        for k,v in [('ac','0'), ('panel',[]), ('render', ['unbound']), ('open_timeout','0'),
                    ('handle_boot','N'), ('die_mC','80000'), ('die_mC',None), ('panic','0'),
                    ('verify_rc',1), ('kernel',self.m.DEFAULT), ('unsafe_units',['ilinux-thermald.service'])]:
            with self.subTest(key=k):
                self.assertFalse(self.m.healthy(dict(self.good, **{k:v})))

    def simulate(self, release, start=160, first=None, live=None, settled=None):
        m = self.m
        m.SUMMIT = Path(self.d.name)
        (m.SUMMIT/'logs').mkdir()
        t = [start]
        m.uptime = lambda: t[0]
        m.os = SimpleNamespace(geteuid=lambda: 1000, uname=lambda: SimpleNamespace(release=release),
                               umask=lambda mode:None)
        m.sys = SimpleNamespace(argv=['check'])
        m.time = SimpleNamespace(sleep=lambda seconds:t.__setitem__(0, t[0]+seconds))
        m.sample = mock.Mock(return_value=live or self.good)
        m.gather = mock.Mock(side_effect=[first or dict(self.good, uptime=start), settled or self.good])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            rc = m.main()
        return rc, t[0], m.gather.call_count, output.getvalue()

    def test_default_not_a_trial(self):
        r = self.simulate(self.m.DEFAULT)
        self.assertEqual(r[:3], (0,160,1))
        self.assertIn('Stay here',r[3])
        self.assertFalse(self.m.gather.call_args.args[2])

    def test_one_sample_at_late_login(self):
        self.assertEqual(self.simulate(self.m.TRIAL, 238)[:3], (0,238,1))

    def test_foreground(self):
        self.assertEqual(self.simulate(self.m.TRIAL)[:3], (0,205,2))

    def test_refuse_delay(self):
        self.assertEqual(self.simulate(self.m.TRIAL, 450)[:3], (2,450,0))

    def test_unexpected(self):
        self.assertEqual(self.simulate('7.3.0-1-84-ARCH')[:3], (2,160,0))

    def test_error_during_wait(self):
        self.assertEqual(self.simulate(self.m.TRIAL,live=dict(self.good,ac='0'))[:3], (1,165,1))

    def test_bad_start(self):
        self.assertEqual(self.simulate(self.m.TRIAL,first=dict(self.good,verify_rc=1))[:3], (1,160,1))

    def test_late_failure(self):
        self.assertEqual(self.simulate(self.m.TRIAL,settled=dict(self.good,verify_rc=1))[:3], (1,205,2))

    def test_thermal_warning(self):
        self.m.sample = lambda: dict(self.good)
        self.m.run_checked = mock.Mock(side_effect=[
            SimpleNamespace(stdout='  WARN  unit ilinux-thermald.service loaded/failed\n',stderr='',returncode=0),
            SimpleNamespace(stdout='',stderr='',returncode=2)])
        with contextlib.redirect_stdout(io.StringIO()):
            r=self.m.gather(Path(self.d.name),'sample',True)
        self.assertFalse(self.m.healthy(r))
        self.assertEqual(r['unsafe_units'],['ilinux-thermald.service'])

if __name__ == '__main__':
    unittest.main()
