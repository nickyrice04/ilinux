"""Offline safeguards for the non-GPU scope diagnostic. All host actions are fakes."""
import contextlib
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
attempts = []


def audit(event, args):
    if event in ('open', 'os.listdir', 'os.scandir') and args and isinstance(args[0], (str, bytes)):
        path = str(args[0])
        if not path.startswith(('/proc/', '/sys/', '/dev/', '/run/', '/var/log/')):
            return
    elif event not in ('subprocess.Popen', 'os.system', 'os.fork', 'os.posix_spawn', 'os.kill',
                       'os.killpg', 'socket.connect', 'os.exec', 'os.spawn', 'os.memfd_create'):
        return
    attempts.append(event)
    raise AssertionError('unexpected operating system action ' + event)


sys.addaudithook(audit)
import contain_check as cc


def clean():
    return dict(ok=True, checks=[dict(ok=True)], problems=[], cgroup='fake')


class Diagnostic(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.host = SimpleNamespace(environ={}, now=lambda: 5000, pid=lambda: 320)
        self.enterContext(patch.object(cc.L, 'HOST', self.host))
        self.start = self.enterContext(patch.object(cc.L, 'contain_inner', return_value=clean()))
        self.before = self.enterContext(patch.object(cc.L, 'before_scope', return_value=(None, {})))
        self.free = self.enterContext(patch.object(cc.L, 'meminfo', return_value={'MemAvailable': 64*cc.L.GiB}))
        self.exercise = self.enterContext(patch.object(cc, '_exercise', return_value=0))
        self.launch = self.enterContext(patch.object(cc, 'run_one', side_effect=lambda n,*a: dict(scenario=n,problems=[])))
        self.env('memory')

    def tearDown(self):
        self.assertEqual(attempts, [])

    def env(self, name):
        self.host.environ['B79G_CAPS'] = json.dumps(cc.caps_for(name), sort_keys=True)

    def test_scope_validated_once_for_every_scenario(self):
        original = cc.L.plan_caps
        for name, case in cc.SCENARIOS.items():
            self.env(name)
            self.assertEqual(cc.inner(case['payload']), 0, name)
            self.assertIs(cc.L.plan_caps, original)
        self.assertEqual(self.start.call_count, len(cc.SCENARIOS))
        self.assertEqual(self.exercise.call_count, len(cc.SCENARIOS))

    def test_no_authority_from_env(self):
        for raw in (None, '', '{', 'x'*5000, 'null', '{}', '[]', 'true'):
            self.host.environ['B79G_CAPS'] = raw
            self.assertEqual(cc.inner('alloc'), 2)
        self.start.assert_not_called()
        self.exercise.assert_not_called()

    def test_cap_drift(self):
        for field in cc.caps_for('memory'):
            caps = cc.caps_for('memory')
            caps[field] = 9999999999
            self.host.environ['B79G_CAPS'] = json.dumps(caps, sort_keys=True)
            self.assertEqual(cc.inner('alloc'), 2, field)
        self.start.assert_not_called()
        self.exercise.assert_not_called()

    def test_wrong_session_bound(self):
        self.env('runtime')
        self.assertEqual(cc.inner('alloc'), 2)
        self.assertEqual(cc.inner('unknown'), 2)
        self.start.assert_not_called()
        self.exercise.assert_not_called()

    def test_incomplete_handshake(self):
        for change in ({'checks': []}, {'checks': [{'ok': 1}]}, {'ok': False},
                       {'checks':[{'ok':False}]}, {'problems':['unavailable']}):
            self.start.return_value = {**clean(), **change}
            self.assertEqual(cc.inner('alloc'), 2)
        self.exercise.assert_not_called()

    def test_handshake_exception_restores_policy(self):
        original = cc.L.plan_caps
        self.start.side_effect = ValueError()
        with self.assertRaises(ValueError):
            cc.inner('alloc')
        self.assertIs(cc.L.plan_caps, original)
        self.exercise.assert_not_called()

    def test_unnamed_memory(self):
        # One tiny block stands in for each MiB. Neither an fd nor a file is opened.
        fake = SimpleNamespace(memfd_create=lambda name, flags: 21, MFD_CLOEXEC=1, close=lambda fd: closed.append(fd))
        closed, writes = [], []
        fake.write = lambda fd, b: writes.append((fd, len(b))) or len(b)
        with patch.object(cc, 'os', fake), patch.object(cc, 'MiB', 4096), \
                patch.dict(cc.SMALL, memory_max=64*4096):
            cc._pressure('shm')
            self.assertEqual(writes, [(21,4096)]*65)
            self.assertEqual(closed,[21])
            fake.write = lambda fd,b: len(b)-1
            with self.assertRaises(cc.L.ContainmentError):
                cc._pressure('shm')
            self.assertEqual(closed,[21,21])

    def test_heap_upper_bound(self):
        sizes = []
        def allocate(n):
            sizes.append(n)
            return bytearray(n)
        with patch.object(cc, 'bytearray', allocate, create=True), patch.object(cc,'MiB',4096), \
                patch.dict(cc.SMALL, memory_max=64*4096):
            cc._pressure('alloc')
        self.assertEqual(sizes,[4096]*65)

    def test_unknown_pressure(self):
        with self.assertRaises(ValueError):
            cc._pressure('other')

    def test_threads_require_controller_evidence(self):
        counts = dict(pids_current=16,pids_peak=16,pids_events={'max':1})
        report = dict(threads=15,error='thread creation failed',pids=counts,contained=True,checks_ok=True,
                      payload='threads',problems=[])
        def problems(**fields):
            return cc.judge('tasks',dict(state='finished',rc=0),{**report,**fields},
                            after={'LoadState':'not-found'})
        self.assertFalse(problems())
        for invalid in (0, 1, 14, 16, 15., -1, False, '15', None):
            self.assertTrue(problems(threads=invalid))
        for invalid in ({},None,{'pids_peak':17},{'pids_current':15},{'pids_events':{}},
                        {'pids_events':{'max':0}},{'pids_events':{'max':True}}):
            self.assertTrue(problems(pids=invalid if not invalid else {**counts,**invalid}))
        self.assertTrue(problems(error=None))

    def test_missing_unit_check(self):
        report = dict(checks_ok=True,contained=True,payload='ok',problems=[])
        for missing in (None,{}, {'ActiveState':'inactive'}, {'LoadState':'loaded'}):
            self.assertTrue(cc.judge('verify',dict(state='finished',rc=0),report,after=missing))

    def test_death_alone_cannot_prove_the_cause(self):
        for name in ('memory','shm','runtime','outer-kill'):
            spec = cc.SCENARIOS[name]
            report = dict(checks_ok=True,contained=True,payload=spec['payload'],problems=[])
            end = dict(spec['expect'],wall_s=3.2)
            def problems(e=end,r=report):
                return cc.judge(name,e,r,after={'LoadState':'not-found'})
            self.assertFalse(problems())
            self.assertTrue(problems(r=None))
            for change in ({'contained':False},{'payload':'other'},{'survived':True},{'problems':['late']},
                           {'checks_ok':1}):
                self.assertTrue(problems(r={**report,**change}))
            for change in ({'rc':0},{'outer_killed':not end['outer_killed']},{'reason':'aborted'}):
                self.assertTrue(problems(e={**end,**change}))
            if name=='runtime':
                for change in (1.0, 10, None, float('nan')):
                    self.assertTrue(problems(e={**end,'wall_s':change}))

    def test_invalid_cli(self):
        with patch.object(cc, 'run', side_effect=AssertionError), \
                patch.object(cc.os, 'nice', side_effect=AssertionError):
            for argv in (['run'],['run','--approved','--plan'],['run','--approved','--approved'],
                         ['run','--approved','memory','memory'],['run','--approved','extra'],
                         ['run','--bad','--approved'],['inner'],['outer'],['outer','sigkill','/somewhere']):
                self.assertEqual(cc.main(argv), 2, argv)

    def sequence(self):
        return cc.sequence(['verify','memory','tasks'],Path('unused'),self.host)

    def test_nesting_is_refused(self):
        self.assertTrue(self.sequence()[0]['problems'])
        self.launch.assert_not_called()

    def test_memory_gate(self):
        self.host.environ.clear()
        for available in (0, True, '100GiB',None,12*cc.L.GiB-1):
            self.free.return_value = {'MemAvailable':available}
            self.assertTrue(self.sequence()[0]['problems'])
        self.free.side_effect = OSError()
        self.assertTrue(self.sequence()[0]['problems'])
        self.launch.assert_not_called()

    def test_scope_gate(self):
        self.host.environ.clear()
        self.before.return_value = ({'exit':6},{})
        self.assertTrue(self.sequence()[0]['problems'])
        self.before.side_effect = cc.L.ContainmentError()
        self.assertTrue(self.sequence()[0]['problems'])
        self.launch.assert_not_called()

    def test_each_scenario_gets_a_new_check(self):
        self.host.environ.clear()
        self.assertEqual(len(self.sequence()),3)
        self.assertEqual(self.before.call_count,3)
        self.assertEqual(self.free.call_count,3)
        self.assertEqual(self.launch.call_count,3)

    def test_stop_after_low_reading(self):
        self.host.environ.clear()
        self.free.side_effect = [{'MemAvailable':12*cc.L.GiB},{}]
        rows = self.sequence()
        self.assertTrue(rows[1]['problems'])
        self.assertEqual(self.launch.call_count,1)

    def test_stop_after_failed_scenario(self):
        self.host.environ.clear()
        self.launch.side_effect = lambda n,*a: dict(scenario=n,problems=['unexpected'])
        self.assertEqual(len(self.sequence()),1)
        self.assertEqual(self.before.call_count,1)

    def test_stop_after_missing_companion(self):
        self.host.environ.clear()
        self.launch.side_effect = [dict(scenario='verify',problems=[]),cc.L.ContainmentError('unavailable')]
        rows = self.sequence()
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0],dict(scenario='verify',problems=[]))
        self.assertEqual(rows[1]['scenario'],'memory')
        self.assertTrue(rows[1]['problems'])

    def test_no_empty_runs(self):
        for selected in ([],['tasks','tasks'],['runtime','invalid']):
            with self.assertRaises(ValueError):
                cc.sequence(selected,Path('unused'),self.host)
        self.launch.assert_not_called()

    def test_credit_only_for_full_matching_pass(self):
        self.host.environ.clear()
        self.host.pid = lambda: 320
        names = list(cc.SCENARIOS)
        with patch.object(Path,'mkdir'), patch.object(cc.tempfile,'mkdtemp',return_value='work'), \
                patch.object(cc.L,'write_entry') as write:
            complete = cc.run(names,host=self.host,root=Path('unused'))
            self.assertTrue(complete['ok'] and complete['full_pass'])
            self.assertEqual(len(complete['scenarios']),11)
            self.assertEqual(write.call_args.args[1],complete)
            subset = cc.run(['verify'],host=self.host,root=Path('unused'))
            self.assertTrue(subset['ok'])
            self.assertFalse(subset['full_pass'])
            self.launch.side_effect = lambda *args: dict(scenario='verify',problems=[])
            wrong = cc.run(names,host=self.host,root=Path('unused'))
            self.assertFalse(wrong['ok'] or wrong['full_pass'])
            self.launch.side_effect = OSError()
            failure = cc.run(names,host=self.host,root=Path('unused'))
            self.assertFalse(failure['ok'] or failure['full_pass'])
            self.assertEqual(len(failure['scenarios']),1)
            self.assertEqual(write.call_args.args[1],failure)

    def test_refusal_needs_real_rejection(self):
        end = dict(state='refused',rc=2,entry=dict(problems=['scope unit: wrong']))
        self.assertFalse(cc.judge('refusal',end,{}))
        for rc in (0,1,-9,None):
            self.assertTrue(cc.judge('refusal',{**end,'rc':rc},{}))


if __name__ == '__main__':
    unittest.main()
