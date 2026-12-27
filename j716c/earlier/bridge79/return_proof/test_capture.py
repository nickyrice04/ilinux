"""Purely synthetic checks with archived transcripts. Never run a child or query a boot."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import call, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))


def offline(event, args):
    if event in ('subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn', 'socket.connect'):
        raise AssertionError('unexpected live call')
    if event == 'open' and str(args[0]).startswith(('/proc/', '/sys/', '/dev/', '/boot/', '/var/lib/')):
        raise AssertionError('unexpected live input')


if __name__ == '__main__':
    sys.addaudithook(offline)

from return_proof import capture as api
from return_proof.test_series import Series as _Series, CHALLENGE
from return_proof.test_proof import RAW, STATUS, SPENT, OURS, ARMED_ROWS
c, s, p = api.c, api.s, api.p
setup_records = _Series.setUp
store_record = _Series.store
capture_record = _Series.capture
del _Series


class Record(unittest.TestCase):
    store = store_record
    capture = capture_record

    def setUp(self):
        setup_records(self)
        self.visit = c.token(self.trial)
        self.identity = ('58', self.back['boot'])
        self.path = api.path_for(CHALLENGE)
        self.fake(c, 'check_environment', return_value=None)
        self.terminal = self.fake(api.os, 'isatty', return_value=True)
        self.fg = self.fake(api.os, 'tcgetpgrp', return_value=os.getpgrp())
        self.machine = self.fake(c, 'machine', return_value=self.identity)
        self.clocks = self.fake(c, 'uptime', side_effect=[61.5, 62, 63, 65.25])
        self.run = self.fake(api, 'run', side_effect=[(0, RAW), (0, STATUS)])

    def fake(self, obj, name, **kw):
        mod = patch.object(obj, name, **kw)
        self.addCleanup(mod.stop)
        return mod.start()

    def expect(self, code=0, stage='pair-saved-awaiting-return-observation', *, key=None,
               challenge=CHALLENGE, calls=2):
        rc, result = api.record(self.visit if key is None else key, challenge)
        self.assertEqual((rc, result['reason']), (code, stage), result)
        self.assertIs(result['approval'], False)
        self.assertIs(result['present_state'], False)
        for item in (self.visit, CHALLENGE, self.back['boot'], 'PRIVATE'):
            self.assertNotIn(item, json.dumps(result))
        self.assertEqual(self.run.call_args_list, [call('raw-esp'), call('status')][:calls])
        self.run.reset_mock()
        return result

    def test_end_to_end_then_offline(self):
        self.expect()
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o400)
        env = s.decode(self.path.read_bytes())
        self.assertEqual(env['raw'].encode(), RAW)
        self.assertEqual(env['status'].encode(), STATUS)
        self.assertEqual(env['trial'], self.visit)
        capture = s.decode(env['binding'].encode())
        self.assertEqual([capture[which][edge] for which in ('raw', 'status') for edge in ('start', 'end')],
                         [61.5, 62, 63, 65.25])
        self.machine.side_effect = self.run.side_effect = AssertionError
        self.assertEqual(api.verify(self.key, CHALLENGE), api.series.result(0, 'return-and-trial-linked'))
        self.assertEqual(api.verify(self.key, '8'*64)[0], 2)
        self.assertEqual(api.verify(c.token(self.base), CHALLENGE)[0], 2)

    def test_require_attendance_before_a_command(self):
        self.terminal.return_value = False
        self.expect(2, 'preconditions', calls=0)
        self.terminal.return_value = True
        self.fg.return_value = os.getpgrp()+1
        self.expect(2, 'preconditions', calls=0)
        self.machine.assert_not_called()

    def test_missing_wrong_or_reused_trial(self):
        for key in ('79-'+'f'*64, self.key, c.token(self.base), '../PRIVATE'):
            self.expect(2, 'preconditions', key=key, calls=0)
        for ident in (('79', self.back['boot']), ('58', self.base['boot']), ('58', self.trial['boot'])):
            self.machine.return_value = ident
            self.expect(2, 'preconditions', calls=0)

    def test_challenge(self):
        for challenge in ('', 'PRIVATE', 'A'*64, self.base['boot'], self.trial['boot'],
                          self.back['boot'], self.visit[3:], self.trial['reference'], p.PLAN_SHA):
            self.expect(2, 'preconditions', calls=0, challenge=challenge)

    def test_consumed_exit_zero_is_insufficient(self):
        for raw in (b'', RAW[:-1], RAW + b'PRIVATE\n', RAW.replace(b' ok\n', b' wrong\n'),
                    RAW.replace(b'OK ', b'WARN ', 1), RAW.replace(b'4096', b'2048', 1)):
            self.clocks.side_effect = [1, 2]
            self.run.side_effect = [(0, raw)]
            rc, result = api.record(self.visit, CHALLENGE)
            self.assertNotEqual(rc, 0, result)
            self.assertEqual(result['reason'], 'raw-esp')
            self.run.assert_called_once_with('raw-esp')
            self.run.reset_mock()
            self.assertFalse(self.path.exists())

    def test_armed_even_with_success_exit(self):
        rows = RAW.splitlines(keepends=True)
        armed = b''.join([rows[0].replace(b'consumed', b'armed'), *rows[1:3], ARMED_ROWS, *rows[3:]])
        self.run.side_effect = [(0, armed)]
        self.assertIn('armed', self.expect(1, 'raw-esp', calls=1)['findings'])
        self.assertFalse(self.path.exists())

    def test_contradiction_survives_nonzero_exit(self):
        self.run.side_effect = [(1, RAW.replace(b'0449c2c5e110719b', b'0'*16))]
        self.assertIn('default-changed', self.expect(1, 'raw-esp', calls=1)['findings'])

    def test_status_armed(self):
        self.run.side_effect = [(0, RAW), (0, STATUS.replace(SPENT, b'marker: armed '+OURS+b' (this trial)'))]
        self.assertIn('armed', self.expect(1, 'status')['findings'])
        self.assertFalse(self.path.exists())

    def test_stop_on_nonzero_or_no_termination(self):
        for step in range(2):
            for error in ((1, (RAW, STATUS)[step]), (-9, (RAW, STATUS)[step]),
                          KeyboardInterrupt(), subprocess.TimeoutExpired('PRIVATE', 0.01), OSError('PRIVATE')):
                self.clocks.side_effect = [10, 20, 21, 22]
                self.run.side_effect = [(0, RAW)]*step + [error]
                self.expect(2, ('raw-esp', 'status')[step], calls=step+1)
                self.assertFalse(self.path.exists())

    def test_boot_identity_changes(self):
        for at in (1, 2):
            for changed in (('79', self.back['boot']), ('58', 'e'*64)):
                self.clocks.side_effect = [10, 20, 21, 22]
                self.machine.side_effect = [self.identity]*at + [changed]
                self.run.side_effect = [(0, RAW), (0, STATUS)]
                self.expect(2, ('raw-esp', 'status')[at-1], calls=at)
                self.assertFalse(self.path.exists())

    def test_capture_clock_reverses_or_stalls(self):
        for times in ([2, 1, 3, 4], [1, 3, 2, 4], [1, 251, 301, 302], [1, 2, 4, 3], [1, 2, 3, 302]):
            self.clocks.side_effect = times
            self.run.side_effect = [(0, RAW), (0, STATUS)]
            before = times[:3] != sorted(times[:3]) or times[2]-times[0] >= 300
            self.expect(2, 'raw-esp' if before else 'binding', calls=1 if before else 2)
            self.assertFalse(self.path.exists())

    def test_no_replace_or_follow(self):
        self.path.symlink_to(self.folder/'missing')
        self.expect(2, 'challenge-already-recorded', calls=0)
        self.path.unlink()
        self.expect()
        before = self.path.read_bytes()
        self.expect(2, 'challenge-already-recorded', calls=0)
        with self.assertRaises(FileExistsError):
            api.save(self.path, b'PRIVATE')
        self.assertEqual(before, self.path.read_bytes())
        os.link(self.path, self.folder/'link')
        self.assertEqual(api.verify(self.key, CHALLENGE)[0], 2)

    def test_failed_commit(self):
        with patch.object(api.os, 'fsync', side_effect=OSError('PRIVATE')):
            self.expect(2, 'save')
        self.assertFalse(self.path.exists())
        self.assertTrue(self.path.with_suffix('.pending').exists())
        self.assertEqual(api.verify(self.key, CHALLENGE)[0], 2)
        self.expect(2, 'challenge-already-recorded', calls=0)

    def test_failed_folder_flush_with_complete_data(self):
        with patch.object(api.os, 'fsync', side_effect=[None, OSError('PRIVATE')]):
            self.expect(2, 'save')
        self.assertEqual(self.path.stat().st_nlink, 2)
        self.assertEqual(api.verify(self.key, CHALLENGE)[0], 2)
        self.expect(2, 'challenge-already-recorded', calls=0)

    def test_interrupted_publication(self):
        with patch.object(api.os, 'unlink', side_effect=KeyboardInterrupt()):
            self.expect(2, 'save')
        self.assertEqual(self.path.stat().st_nlink, 2)
        self.assertEqual(api.verify(self.key, CHALLENGE)[0], 2)
        self.expect(2, 'challenge-already-recorded', calls=0)

    def test_wrong_permissions_tamper_and_return_before_capture(self):
        self.expect()
        env = s.decode(self.path.read_bytes())
        def replace(obj):
            self.path.chmod(0o600)
            self.path.write_bytes(s.encoded(obj))
            self.path.chmod(0o400)
        self.path.chmod(0o600)
        self.assertEqual(api.verify(self.key, CHALLENGE)[0], 2)
        for change in (dict(private='PRIVATE'), dict(trial='79-'+'0'*64), dict(binding=''),
                       dict(binding=env['binding'].replace(CHALLENGE, 'f'*64))):
            replace({**env, **change})
            self.assertEqual(api.verify(self.key, CHALLENGE)[0], 2)
        replace({**env, 'status':env['status'].replace('running: default', 'running: trial')})
        self.assertEqual(api.verify(self.key, CHALLENGE)[0], 1)
        replace({**env, 'binding':self.capture(times=(2800, 2801, 2802, 2803)).decode()})
        self.assertEqual(api.verify(self.key, CHALLENGE)[0], 2)

    def test_options(self):
        for opts in ([], ['record', '--trial-key', self.visit, '--challenge', CHALLENGE],
                     ['record', '--att', '--trial-key', self.visit, '--challenge', CHALLENGE],
                     ['verify', '--return-key', self.key, '--challenge', CHALLENGE, '--attended'],
                     ['record', '--attended', '--trial-key', self.visit, '--challenge', CHALLENGE,
                      '--command', 'PRIVATE']):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(api.main(opts), 2)
                self.assertNotIn('PRIVATE', out.getvalue())
            self.run.assert_not_called()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(api.main(['record', '--attended', '--trial-key', self.visit,
                                       '--challenge', CHALLENGE]), 0)
            self.assertEqual(api.main(['verify', '--return-key', self.key, '--challenge', CHALLENGE]), 0)


class Commands(unittest.TestCase):
    def test_only_the_reviewed_absolute_commands(self):
        with patch.object(subprocess, 'Popen') as start, patch.object(c, 'capture', return_value=RAW) as read:
            start.return_value.returncode = 0
            for bad in ('arm', 'rollback', 'disarm', 'install', 'live', 'status --gates', 'raw'):
                with self.assertRaises(s.Stop):
                    api.run(bad)
            start.assert_not_called()
            for action in ('raw-esp', 'status'):
                self.assertEqual(api.run(action), (0, RAW))
                args, kw = start.call_args
                self.assertEqual(args[0], ['/usr/bin/sudo', '-n', '/usr/bin/python3', '-IB',
                    '/var/lib/eyelinux-trial79-recovery/ktrial.py', action,
                    '/var/lib/eyelinux-trial79-recovery/plan.json', '--live', '--confirm', 'adcef525220a'])
                self.assertEqual(kw, dict(cwd='/', stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, env={'PATH':'/usr/bin', 'LC_ALL':'C.UTF-8'}))
                read.assert_called_with(start.return_value, 120, action, maximum=16384)

    def test_timeout_does_not_leave_a_success(self):
        with patch.object(subprocess, 'Popen') as start, patch.object(c, 'capture', side_effect=KeyboardInterrupt):
            child = start.return_value
            child.poll.return_value = None
            child.wait.side_effect = [subprocess.TimeoutExpired('PRIVATE', 2), 1]
            with self.assertRaises(KeyboardInterrupt):
                api.run('status')
            child.terminate.assert_called_once()
            child.kill.assert_called_once()


if __name__ == '__main__':
    unittest.main()
