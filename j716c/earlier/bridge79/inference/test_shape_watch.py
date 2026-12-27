"""Guard tests use dictionaries, stub leases and an in-memory child. No external processes."""
import datetime as dt
import io
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bindings as b
from shape import check, trial, watch
from test_probe import example


class Guards(unittest.TestCase):
    def test_time(self):
        now = dt.datetime(2030,1,3,12).timestamp()
        with patch.object(watch.time,'time',return_value=now) as wall, \
             patch.object(watch,'boot_time',return_value=205) as boot:
            slot = watch.Window(79,'12:00:45')
            slot.admit(45)
            for until in ('11:59:59','12:00:44','12:15:01'):
                self.assertRaises(watch.NotReady,watch.Window,79,until)
            for until in ('24:00:00','12:00:60','+300','12:05','12:01:00\n'):
                self.assertRaises(b.Mismatch,watch.Window,79,until)
            for uptime in (0,204,405,450,900):
                boot.return_value = uptime
                self.assertRaises(watch.NotReady,watch.Window,79,'12:01:00')
            boot.return_value = 205
            wall.return_value = now + 45
            self.assertRaises(watch.Stop,slot.during)
            wall.return_value = now - 300
            boot.return_value = 250
            self.assertRaises(watch.Stop,slot.during)
            boot.return_value = 30000
            watch.Window(58,'12:00:00').admit(45)

    def test_pre_lease(self):
        for build in (58,79):
            r = example(build)
            self.assertEqual(watch.before_lease(r,build),'already_stock')
            r['holds'] = ['stock_clocks']
            r['snapshot']['stock_clocks'] = False
            if build == 58:
                self.assertEqual(watch.before_lease(r,build),'awaiting_inhibitor')
                self.assertRaises(b.Mismatch,trial.candidate.verify_snapshot,r,build)
            else:
                self.assertRaises(watch.NotReady,watch.before_lease,r,build)
            r['snapshot']['ac_online'] = False
            self.assertRaises(watch.NotReady,watch.before_lease,r,build)
            r['holds'].append('ac_online')
            self.assertRaises(watch.NotReady,watch.before_lease,r,build)
        r = example(58)
        r['snapshot']['die_c'] = 60
        self.assertRaises(watch.NotReady,watch.before_lease,r,58)

    def test_handoff(self):
        ok, waiting = example(58), example(58)
        waiting['holds'] = ['stock_clocks']
        waiting['snapshot']['stock_clocks'] = False
        lease = object()
        with patch.object(watch,'lease_valid') as valid, \
             patch.object(trial.probe,'probe',side_effect=[waiting,ok]), \
             patch.object(trial.time,'sleep') as delay:
            trial.handoff(58,lease,Mock())
            delay.assert_called_once()
            self.assertEqual(valid.call_count,2)
        with patch.object(watch,'same_file',side_effect=[True,False]):
            self.assertRaises(watch.Stop,watch.lease_valid,Mock())
        with patch.object(watch,'helper') as helper:
            helper.return_value.acquire.side_effect = RuntimeError('busy')
            self.assertRaises(watch.NotReady,watch.acquire)

    def test_meter(self):
        s = example(58)['snapshot']
        self.assertEqual(watch.telemetry(s,51,40,25,True),51)
        self.assertEqual(watch.telemetry(s,69.9,164.9,40.9,False),69.9)
        for temp,power,battery in [(0,3,25),(70,3,25),(50,165,25),(50,0,25),(50,70,41),
                                   (True,11,2),(10,float('inf'),1),(4,7,float('nan'))]:
            self.assertRaises(watch.Stop,watch.telemetry,s,temp,power,battery,False)
        for temp,power in [(60,10),(45,75)]:
            self.assertRaises(watch.NotReady,watch.telemetry,s,temp,power,25,True)
        for flag in ('stock_clocks','fresh_thermal','ac_online','mlx_gpu_gt_52g','ram_gt_64g'):
            self.assertRaises(watch.Stop,watch.telemetry,{**s,flag:False},43,40,25,False)

    def test_activity(self):
        self.assertEqual(watch.activity(1,19000001,1),19)
        for x,y,t in [(2,1,1),(1,2,.2),(1,2,5),(0,40000000,1)]:
            self.assertRaises(watch.NotReady,watch.activity,x,y,t)
        with patch.object(watch.probe,'render',return_value=Path('/no-device')), \
             patch.object(watch.probe,'read') as read:
            read.return_value=b'pstate 2\nbusy_ns 1801\n'
            self.assertEqual(watch.busy(),1801)
            for line in (b'busy_ns stale',b'',b'busy_ns 100\nbusy_ns 110\n'):
                read.return_value = line
                self.assertRaises(watch.NotReady,watch.busy)

    def test_kernel_metadata(self):
        with patch.object(watch.subprocess,'run') as command:
            command.return_value=SimpleNamespace(returncode=0,stdout=b'{"__CURSOR":"old"}\n',stderr=b'')
            self.assertEqual(watch.kernel_cursor(),'old')
            self.assertIn('--output-fields=PRIORITY',command.call_args.args[0])
            self.assertRaises(watch.Stop,watch.unchanged,'earlier')
            for code,data,err in [(0,b'',b''),(1,b'{}',b''),(0,b'{}',b'notice')]:
                command.return_value=SimpleNamespace(returncode=code,stdout=data,stderr=err)
                self.assertRaises(watch.Stop,watch.kernel_cursor)

    def test_sandbox_arguments(self):
        args = watch.sandbox(Path('/private/check'),Path('/dev/dri/renderD209'))
        self.assertEqual(args.count('--dev-bind'),1)
        self.assertEqual(args[args.index('--dev-bind')+1],'/dev/dri/renderD209')
        for key in ('--unshare-all','--die-with-parent','--new-session','--clearenv','--cap-drop'):
            self.assertIn(key,args)
        self.assertNotIn('--bind',args)
        self.assertNotIn(str(b.HOME),args)
        self.assertNotIn(str(b.ROOT),args)
        env = {args[i+1]:args[i+2] for i,flag in enumerate(args) if flag == '--setenv'}
        self.assertEqual(env['VK_DRIVER_FILES'],str(b.PRIVATE/'asahi.json'))
        self.assertFalse(any(k.startswith(('HK_', 'BRL_', 'LD_')) for k in env))
        self.assertEqual(args[-2:],['--','/lab/check'])

    def test_args(self):
        args = ['run','--until','12:02:00','--s2','index']
        self.assertEqual(trial.parse(args),dict(zip(args[1::2],args[2::2])))
        for invalid in [[],['run'],args+['--force'],args+['--s2','elsewhere'],
                        args+['--release','79'],args+['--unsafe','1']]:
            self.assertRaises(b.Mismatch,trial.parse,invalid)
        plan = trial.main(['plan'])
        self.assertFalse(plan['attempted'] or plan['authorized'] or plan['hardware_tested'])
        self.assertEqual(plan['max_wall_s'],45)
        self.assertEqual(plan['trial79']['stop_before_s'],450)


class Process(unittest.TestCase):
    def setUp(self):
        self.ok = dict(check.GOOD,engine='d14')
        self.clock = 0.
        self.meter = Mock()
        self.child = Mock()
        self.child.stdin = io.BytesIO()
        self.child.stdout = io.BytesIO(json.dumps(self.ok).encode())
        self.child.stderr = io.BytesIO()
        self.child.pid = 0
        self.child.poll.return_value = 0
        self.child.returncode = 0
        self.popen = self.enterContext(patch.object(watch.subprocess,'Popen',return_value=self.child))
        self.kill = self.enterContext(patch.object(watch.os,'killpg'))
        self.cursor = self.enterContext(patch.object(watch,'kernel_cursor',return_value='same'))
        def advance(step):
            self.clock += step
        self.enterContext(patch.object(watch.time,'sleep',advance))
        self.enterContext(patch.object(watch,'boot_time',lambda:self.clock))

    def call(self):
        args=watch.sandbox(Path('/private/check'),Path('/dev/dri/renderD209'))
        return watch.execute(args,self.meter,'same')

    def test_run(self):
        self.child.poll.side_effect=[None,None,0,0]
        self.assertEqual(self.call(),self.ok)
        self.assertGreaterEqual(self.clock,1)
        self.assertEqual(self.cursor.call_count,2)
        self.assertGreaterEqual(self.meter.sample.call_count,12)
        self.assertTrue(self.popen.call_args.kwargs['start_new_session'])
        self.assertEqual(self.popen.call_args.kwargs['env'],watch.limits.MANAGER_ENV)
        cmd=self.popen.call_args.args[0]
        self.assertEqual(cmd[0],'/usr/bin/systemd-run')
        self.assertIn('OOMPolicy=kill',cmd)
        self.assertIn('--collect',cmd)
        self.assertIn('--scope',cmd)
        self.kill.assert_not_called()

    def test_failure(self):
        self.child.stderr=io.BytesIO(b'warning')
        self.assertRaises(watch.Stop,self.call)

    def test_silent_corruption(self):
        self.child.stdout=io.BytesIO(json.dumps({**self.ok,'hash':'0'*16}).encode())
        self.assertRaises(b.Mismatch,self.call)

    def test_wrong_device(self):
        self.child.stdout=io.BytesIO(json.dumps({**self.ok,'engine':'lavapipe'}).encode())
        self.assertRaises(b.Mismatch,self.call)

    def test_active_kernel_line(self):
        self.child.poll.return_value=None
        self.cursor.return_value='new'
        self.assertRaises(watch.Stop,self.call)
        self.kill.assert_called_once()
        self.child.wait.assert_called_once()
        self.assertLess(self.clock,1)

    def test_timeout(self):
        self.child.poll.return_value=None
        self.assertRaises(watch.Stop,self.call)
        self.kill.assert_called_once()
        self.assertLess(self.clock,10.1)

    def test_delayed_kernel_line(self):
        self.cursor.side_effect=['same','later']
        self.assertRaises(watch.Stop,self.call)
        self.kill.assert_not_called()


if __name__ == '__main__':
    unittest.main()
