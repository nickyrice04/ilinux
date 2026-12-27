"""In-process controls for held glfix tools. No real scope, input, device or command."""
from contextlib import ExitStack
import datetime as dt
import fcntl
import io
import os
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay
import test_contain as T
import contain as K

CLEAR = 'low 0\nhigh 0\nmax 0\noom 0\noom_kill 0\noom_group_kill 0'


class Guard(T.Base):
    def setUp(self):
        super().setUp()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(T.sp, 'Popen', side_effect=AssertionError('command')))
        self.stack.enter_context(patch('builtins.print'))
        self.c = T.Session.host(self)
        self.c.EVIDENCE.mkdir(mode=0o700)

    def test_pressure_even_if_process_recovers(self):
        for field in ('max', 'oom', 'oom_kill', 'oom_group_kill'):
            with self.subTest(field=field):
                row = CLEAR.replace('\n' + field + ' 0', '\n' + field + ' 1')
                self.assertEqual(T.Scope.fake(self, **{'memory.events': row}), ['memory.events.' + field])
        self.assertEqual(T.Scope.fake(self, **{'pids.events': 'max 1'}), ['pids.events.max'])
        self.assertEqual(T.Scope.fake(self, **{'memory.events': CLEAR + '\nfuture 13'}), [])

    def test_bad_events(self):
        for name, data in [('memory.events', CLEAR + '\noom 0'), ('memory.events', 'max 0'),
                           ('pids.events','max -1'), ('pids.events','max 0.0'), ('pids.events','')]:
            self.assertIn('cannot be read', T.Scope.fake(self, **{name: data})[0])

    def test_clean_and_env_refuse_before_directory_access(self):
        # Check the actual project, including the disabled cleanup, without a real working tree.
        with patch.dict(sys.modules):
            common = replay.load('common','tools/common.py',1,T)
            replay.load('src','tools/src.py',1,T)
            build = replay.load('build','tools/build.py',1,T)
            common.WORK = self.dir / 'private'
            common.WORK.mkdir(mode=0o700)
            before = common.WORK.stat()
            with patch.object(build.os,'umask'), patch.object(build.shutil,'rmtree',side_effect=AssertionError), \
                 patch.object(build,'check_env',side_effect=AssertionError):
                with self.assertRaisesRegex(SystemExit,'clean disabled'):
                    build.main(['clean'])
                with patch.object(common,'contained',side_effect=SystemExit('scope')) as check:
                    with self.assertRaisesRegex(SystemExit,'scope'):
                        build.main(['env'])
                    check.assert_called_once_with('light','build')
            self.assertTrue(os.path.samestat(common.WORK.stat(),before))

    def test_active_worker_lock_and_release(self):
        fd = os.open(self.c.EVIDENCE, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close,fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with patch.object(K,'require'), patch.object(K.sp,'run',return_value=SimpleNamespace(returncode=0)) as run:
            with self.assertRaisesRegex(K.Refused,'another worker'):
                K.inside('build',1300,self.c)
            run.assert_not_called()
            fcntl.flock(fd,fcntl.LOCK_UN)
            for kind,p in K.PROFILES.items():
                run.reset_mock()
                K.inside(kind,p['least'],self.c)
                self.assertEqual(len(p['steps']),run.call_count)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_failed_worker_releases_lock(self):
        with patch.object(K,'require'), patch.object(K.sp,'run',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                K.inside('light',120,self.c)
        fd = os.open(self.c.EVIDENCE, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_recheck_after_last_step(self):
        # Last check fails even though both tools exited 0.
        with patch.object(K,'verify',side_effect=[[],[],[],['memory.events.oom']]), \
             patch.object(K.sp,'run',return_value=SimpleNamespace(returncode=0)) as run:
            with self.assertRaisesRegex(K.Refused,'memory.events.oom'):
                K.inside('light',120,self.c)
            self.assertEqual(run.call_count,2)
        with patch.object(K,'require'), patch.object(K.sp,'run',return_value=SimpleNamespace(returncode=0)):
            clock = Mock(side_effect=[0, 0, 1, 5])
            with self.assertRaisesRegex(K.Refused,'time limit'):
                K.session('light',5,self.c,run=K.sp.run,clock=clock)

    def test_guard_each_step(self):
        for key,value in (('ac',0),('avail_mib',0),('C',None),('C',80.0)):
            self.c.sense = Mock(side_effect=[T.GOOD,{**T.GOOD,key:value}])
            with patch.object(K,'require'), patch.object(K.sp,'run',return_value=SimpleNamespace(returncode=0)) as run:
                with self.assertRaises(K.Refused):
                    K.inside('light',120,self.c)
                self.assertEqual(run.call_count,1)

    def test_scope_and_time_limits(self):
        with patch.object(K.sp,'run',side_effect=AssertionError):
            for kind,p in K.PROFILES.items():
                for duration in (0, p['least']-1, p['seconds']+1):
                    with self.assertRaisesRegex(K.Refused,'unexpected duration'):
                        K.inside(kind,duration,self.c)
        now = dt.datetime(2026,12,21,13)
        windows = {'slots':[['2026-12-21T12','2026-12-21T17','ok']],
                   'blocked':[['2026-12-21T13','2026-12-21T14','stop']]}
        self.assertEqual(K.window_left(windows, False, now),0)
        self.assertEqual(K.window_left(windows, False, now-dt.timedelta(seconds=1)),1)

    def test_changed_preflight(self):
        def change():
            self.c.WINDOWS.write_text('{}')
            return T.GOOD
        self.c.sense = change
        with patch.object(K,'DISK_FREE',0), self.assertRaisesRegex(K.Refused,'window ended'):
            K.enter('light',self.c,Mock(side_effect=AssertionError))

    def test_symlinked_scratch(self):
        self.c.WORK.symlink_to(self.c.EVIDENCE)
        with self.assertRaisesRegex(K.Refused,'redirected'):
            K.enter('build',self.c,Mock(side_effect=AssertionError))

    def test_deadlines_before_and_after_wait(self):
        for seconds,deadline,why,starts in [(0,None,'not started: timeout',0),
                                             (0.4,None,'timeout',1),
                                             (5,100,'not started: slot deadline',0),
                                             (5,100.4,'slot deadline',1),
                                             (5,105,None,1)]:
            fake = replay.Simulation()
            with patch.object(T.NEW,'time',fake), patch.object(T.NEW,'signal_tree',fake.signal), \
                 patch.object(T.sp,'Popen',fake.start):
                result = T.NEW.guarded(['/usr/bin/sleep','0.45'],self.dir/'log',self.dir/'trace', seconds,
                                       deadline=deadline,sense_fn=lambda:dict(T.GOOD,t=fake.now),
                                       blocked_fn=lambda:(False,''))
            self.assertEqual((result['stop'],len(fake.calls)),(why,starts))

    def test_log_limit(self):
        for size in (14,15,16):
            sim = replay.Simulation()
            def spawn(*a,**kw):
                p = sim.start(*a, **kw)
                p.stdout = io.BytesIO(b'x'*size)
                return p
            with patch.object(T.NEW,'time',sim), patch.object(T.NEW,'signal_tree',sim.signal), \
                 patch.object(T.sp,'Popen',spawn),patch.object(T.NEW,'LOG_MAX',15):
                rec = self.job(T.NEW,['/usr/bin/sleep','0.1'])
            self.assertEqual(rec['stop'],None if size<=15 else 'output incomplete')
            self.assertEqual((self.dir/'log').stat().st_size,min(15,size))


if __name__ == '__main__':
    sys.addaudithook(replay.audit)
    results = unittest.main(exit=False).result
    raise SystemExit(bool(replay.forbidden or not results.wasSuccessful() or results.skipped))
