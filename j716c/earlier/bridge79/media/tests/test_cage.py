"""Tiny local fixtures. Never start a scope, child process, device, player or real probe."""
import contextlib
import io
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_offline as control
from live import cage, guard, run as live

DENIED = []
def no_live(event, args):
    if event in ('open','os.listdir','os.scandir'):
        if not args or not isinstance(args[0],(str,bytes)):
            return
        if not (os.fsdecode(args[0])+'/').startswith(('/dev/','/proc/','/run/','/sys/')):
            return
    elif not (event.startswith(('socket.','subprocess.','os.fork','os.spawn','os.exec','os.posix_spawn'))
              or event in ('os.system','os.kill','os.killpg')):
        return
    DENIED.append(event)
    raise AssertionError('live operation in offline check')


class Files(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=HERE)))
        self.proc,self.cg = self.root/'proc',self.root/'cg'
        self.group = cage.lab_slice(self.cg)/('eyelinux-media-'+'f'*16+'.scope')
        for d in (self.group, self.proc/'self', self.proc/'1'):
            d.mkdir(parents=True)
        self.write = lambda p, val: p.write_text(str(val)+'\n')
        self.write(self.proc/'meminfo', 'MemAvailable: 8388608 kB')
        self.write(self.proc/'self/cgroup', '0::/'+str(self.group.relative_to(self.cg)))
        self.write(self.proc/'1/comm','bwrap')
        self.write(self.proc/'self/mountinfo', '\n'.join('1 1 0:99 / '+x+' rw - tmpfs tmpfs rw'
                                                         for x in ('/tmp','/dev/shm')))
        self.events = 'low 0\nhigh 1\nmax 0\noom 0\noom_kill 0\noom_group_kill 0'
        for k,v in {'memory.high':768*cage.M,'memory.max':1024*cage.M, 'pids.max':96, 'memory.swap.max':0,
                    'memory.oom.group':1,'memory.events':self.events,'pids.events':'max 0'}.items():
            self.write(self.group/k,v)
        self.limits = {resource.RLIMIT_AS:3072*cage.M,resource.RLIMIT_FSIZE:64*cage.M,
                       resource.RLIMIT_NOFILE:512,resource.RLIMIT_CORE:0}

    def validate(self):
        original = os.stat
        def stat(p,*a,**kw):
            if p in ('/tmp','/dev/shm'):
                return NS(st_dev=1 if p=='/tmp' else 2)
            return original(p,*a,**kw)
        with patch.object(os,'stat',stat), patch.object(os,'statvfs',lambda p:NS(f_frsize=16384,f_blocks=64)), \
             patch.object(resource,'getrlimit',lambda k:(self.limits[k],)*2):
            return cage.verify(private_pid=True,proc=self.proc,cgroups=self.cg)

    def test_kernel_limits(self):
        self.assertEqual(self.validate()['work'],cage.M)
        for f,value in [('memory.max','max'),('memory.max',0),('memory.high',0),('memory.swap.max',1),
                        ('pids.max',97), ('memory.oom.group',0), ('pids.events','max 1'),
                        ('memory.events','oom 0'), ('memory.events',self.events+'\nmax 0'),
                        ('memory.events','max -1'), ('pids.events','max 0.0')]:
            with self.subTest(f=f,value=value):
                old = (self.group/f).read_text()
                self.write(self.group/f,value)
                with self.assertRaises(cage.Refusal):
                    self.validate()
                (self.group/f).write_text(old)

    def test_past_pressure(self):
        for kind in ('max','oom','oom_kill','oom_group_kill'):
            self.write(self.group/'memory.events',self.events.replace('\n'+kind+' 0','\n'+kind+' 1'))
            with self.assertRaisesRegex(cage.Refusal,kind):
                self.validate()

    def test_population(self):
        path = self.group.parent
        self.write(path.parent/'cgroup.events','populated 1\nfrozen 0')
        self.write(path/'cgroup.events','populated 1\nfrozen 0')
        self.assertFalse(cage.slice_empty(self.cg))
        self.write(path/'cgroup.events','frozen 0\npopulated 0')
        self.assertTrue(cage.slice_empty(self.cg))
        for raw in ('', 'frozen 0','populated', 'populated 0 1','populated -1','populated 1.0',
                    'populated 00','populated 0\npopulated 0','populated 0\npopulated 1',
                    'populated 0\nbad', 'populated 0\nx '+'1'*4096):
            self.write(path/'cgroup.events',raw)
            with self.subTest(raw=raw[:32]),self.assertRaises(cage.Refusal):
                cage.slice_empty(self.cg)

    def test_missing_slice_vs_missing_events(self):
        path = self.group.parent
        with self.assertRaises(cage.Refusal):
            cage.slice_empty(self.cg)  # no manager evidence
        self.write(path.parent/'cgroup.events','populated 1')
        with self.assertRaises(cage.Refusal):
            cage.slice_empty(self.cg)  # slice present without its events
        with patch.object(cage,'kernel_text',side_effect=PermissionError()),self.assertRaises(cage.Refusal):
            cage.slice_empty(self.cg)
        path.rename(path.with_name('other.slice'))
        self.assertTrue(cage.slice_empty(self.cg))
        self.write(path.parent/'cgroup.events','populated 0')
        with self.assertRaises(cage.Refusal):
            cage.slice_empty(self.cg)
        self.write(path.parent/'cgroup.events','populated 1')
        path.symlink_to('other.slice',target_is_directory=True)
        with self.assertRaises(cage.Refusal):
            cage.slice_empty(self.cg)

    def test_task_census(self):
        pid = os.getpid()
        name = self.group.name
        self.write(self.group/'cgroup.procs',pid)
        self.write(self.group/'pids.current','3')
        self.assertEqual(cage.members(self.proc,self.cg),(name,frozenset({pid}),3))
        for pids,count in ((str(pid),'0'),(str(pid),'97'),(str(pid),'-3'),
                           (str(pid),'3.1'),('2\n3','3'),('','1'),(f'{pid}\n0','3'),
                           (f'{pid}\n{pid+1}','1'),('2'*4500,'2')):
            self.write(self.group/'cgroup.procs',pids)
            self.write(self.group/'pids.current',count)
            with self.subTest(pids=pids[:28],count=count),self.assertRaises(cage.Refusal):
                cage.members(self.proc,self.cg)

    def test_drain_job(self):
        base = ('own',frozenset({30,47}),3)
        for after in [('other',base[1],3),('own',frozenset({30,45}),3),('own',base[1],4)]:
            with patch.object(cage,'members',return_value=after), patch.object(cage.time,'sleep') as wait:
                with self.assertRaises(cage.Refusal):
                    cage.confirm_members(base)
                self.assertEqual(wait.call_count,20*cage.STOP_S)
            with patch.object(cage,'members',side_effect=[base,after,base]),patch.object(cage.time,'sleep') as wait:
                with cage.job():
                    pass
                wait.assert_called_once_with(.05)

    def test_invalid_controls(self):
        for f,value in [('self/cgroup','0:://a.slice/'+self.group.name),
                        ('self/cgroup','0::/a.slice/'+self.group.name),
                        ('self/cgroup','0::/a/../a.slice/'+self.group.name), ('self/cgroup','0::/outside.scope'),
                        ('1/comm','systemd'),('self/mountinfo',''),('meminfo','MemAvailable: 8388607 kB'),
                        ('meminfo','MemAvailable: 8388608 MB'),('meminfo','MemAvailable: 9e10 kB'),
                        ('meminfo','MemAvailable: 99999999 kB\nMemAvailable: 99999999 kB')]:
            old=(self.proc/f).read_text()
            self.write(self.proc/f,value)
            with self.assertRaises(cage.Refusal):
                self.validate()
            (self.proc/f).write_text(old)
        for lim in self.limits:
            with patch.dict(self.limits,{lim:-1}),self.assertRaises(cage.Refusal):
                self.validate()

    def test_roots_and_deadline(self):
        a = cage.command(['noop'],limits=cage.TINY)
        self.assertIn('TimeoutStopSec=2s',a)
        self.assertIn('--slice=eyelinuxmedia.slice',a)
        self.assertIn('OOMPolicy=kill',a)
        self.assertIn('--unshare-pid',a)
        self.assertNotIn('--bind',a)
        self.assertNotIn('--dev-bind',a)
        self.assertNotIn('--unshare-pid',cage.command(['noop'],private_pid=False))
        with self.assertRaises(cage.Refusal):
            cage.command(['noop'],writable=[live.EVIDENCE])

    def test_lock_serializes_preflight_and_launch(self):
        # Exercise flock only on this test's disposable directory.
        with patch.object(cage,'HERE',self.root):
            with self.assertRaisesRegex(ValueError,'interrupt'):
                with cage.exclusive():
                    with self.assertRaisesRegex(cage.Refusal,'busy'),cage.exclusive():
                        self.fail('overlapping launch')
                    raise ValueError('interrupt')
            with cage.exclusive():
                pass

    def test_identity_on_reply(self):
        with patch.object(cage,'own_group',return_value=self.group), \
             contextlib.redirect_stdout(io.StringIO()) as receipt:
            cage.emit({'exit':0})
        self.assertEqual(json.loads(receipt.getvalue()),
                         {'unit':self.group.name,'slice':cage.SLICE,'report':{'exit':0}})

    def test_job_completion(self):
        # Direct wait crosses a deadline without an intermediate sample.
        work = Path(self.enterContext(tempfile.TemporaryDirectory(dir='/tmp')))
        for last,after,exc in ((0.1,{},None),(1.0,{},guard.Deadline),(0.1,{'memory.max':1},guard.GuardError)):
            p=Mock(returncode=0)
            p.poll.return_value=0
            monitor=Mock()
            with patch.object(cage,'verify',side_effect=[{},after]),patch.object(guard.sp,'Popen',return_value=p), \
                 patch.object(cage,'members',return_value=('fixture',frozenset({1}),3)), \
                 patch.object(guard.time,'monotonic',side_effect=[0,last]):
                with self.assertRaises(exc) if exc else contextlib.nullcontext():
                    guard.run(['fake'],monitor,cwd=work,timeout=1)
                self.assertEqual(monitor.sample.call_count,1 if exc is guard.Deadline else 2)


class Parent(unittest.TestCase):
    def setUp(self):
        self.cmd = cage.command(['fake'],limits=cage.TINY)
        self.unit = next(v[7:] for v in self.cmd if v.startswith('--unit='))
        self.mark = {'unit':self.unit,'slice':cage.SLICE,'report':{'ok':True}}
        self.enterContext(patch.object(cage,'exclusive',contextlib.nullcontext))
        self.empty = self.enterContext(patch.object(cage,'slice_empty',return_value=True))
        self.sleep = self.enterContext(patch.object(cage.time,'sleep'))
        self.enterContext(patch.object(cage,'available'))

    def pipe(self, raw, hanging):
        # An anonymous in-process pipe tests EOF and byte limits. Nothing is spawned.
        rd,wr = os.pipe()
        self.assertLess(len(raw),2048)
        os.write(wr,raw)
        if hanging:
            self.addCleanup(os.close,wr)
        else:
            os.close(wr)
        return os.fdopen(rd,'rb',buffering=0)

    def job(self, raw, rc=0, over=False, hanging=False, diagnostics=b'', err_hanging=False):
        self.child = p = Mock()
        p.stdout = self.pipe(raw,hanging)
        p.stderr = self.pipe(diagnostics,err_hanging)
        p.wait.return_value = rc
        p.poll.return_value = None if hanging or err_hanging else rc
        ticks = [0] + ([1,1] if err_hanging else []) + [19 if over or err_hanging else 1]*15
        with patch.object(cage.subprocess,'Popen',return_value=p) as launch, \
             patch.object(cage.time,'monotonic',side_effect=ticks):
            try:
                return cage.collect(self.cmd)
            finally:
                launch.assert_called_once_with(self.cmd, stdin=subprocess.DEVNULL,
                                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.assertTrue(p.stdout.closed and p.stderr.closed)

    def test_complete(self):
        self.assertEqual(self.job(json.dumps(self.mark).encode()),(0,{'ok':True}))
        self.assertTrue(self.child.stdout.closed)
        self.child.kill.assert_not_called()
        self.assertEqual(self.empty.call_count,2)

    def test_separate_output_limits(self):
        raw = json.dumps(self.mark).encode()
        with patch.object(cage,'MAX_REPORT',len(raw)), patch.object(cage,'MAX_DIAGNOSTICS',8):
            self.assertEqual(self.job(raw,diagnostics=b'\xffprivate'), (0,{'ok':True}))
            with self.assertRaisesRegex(cage.Refusal,'^oversized scope diagnostics$'):
                self.job(raw,diagnostics=b'\xffprivate!')
            with self.assertRaisesRegex(cage.Refusal,'^oversized scope response$'):
                self.job(raw+b' ',diagnostics=b'')
        self.assertEqual(self.empty.call_count,6)

    def test_no_report_on_stderr(self):
        with self.assertRaisesRegex(cage.Refusal,'^incomplete scope response$'):
            self.job(b'',diagnostics=json.dumps(self.mark).encode())

    def test_diagnostics_must_also_close(self):
        with self.assertRaisesRegex(cage.Refusal,'output deadline'):
            self.job(json.dumps(self.mark).encode(),err_hanging=True)
        self.child.kill.assert_called_once()
        self.assertEqual(self.empty.call_count,2)

    def test_already_busy(self):
        with patch.object(cage.subprocess,'Popen',side_effect=AssertionError) as launch:
            for argv in (self.cmd, [x for x in self.cmd if not x.startswith('--slice=')],
                         [self.cmd[0],'--slice=app.slice',*self.cmd[1:]]):
                self.empty.return_value=False
                with self.assertRaises(cage.Refusal):
                    cage.collect(argv)
            self.assertEqual(self.empty.call_count,1)
            launch.assert_not_called()

    def test_finish_requires_empty_slice(self):
        raw = json.dumps(self.mark).encode()
        self.empty.side_effect = [True,False,False,True]
        self.assertEqual(self.job(raw),(0,{'ok':True}))
        self.assertEqual(self.sleep.call_count,2)
        for reason in [False, cage.Refusal('events unreadable')]:
            self.empty.side_effect = [True]+[reason]*50
            with self.assertRaises(cage.Refusal):
                self.job(raw)
            self.child.kill.assert_not_called()
        self.empty.side_effect = [True]+[False]*50
        with self.assertRaisesRegex(cage.Refusal,self.unit):
            self.job(b'{',rc=2)

    def test_wrong_reply_slice(self):
        for value in ('app.slice',None,True):
            with self.assertRaises(cage.Refusal):
                self.job(json.dumps({**self.mark,'slice':value}).encode())

    def test_check_after_creation_error(self):
        self.empty.side_effect=[True,False,True]
        with patch.object(cage.subprocess,'Popen',side_effect=FileNotFoundError), \
                self.assertRaises(FileNotFoundError):
            cage.collect(self.cmd)
        self.assertEqual(self.empty.call_count,3)

    def test_no_credit_at_cleanup_deadline(self):
        self.empty.side_effect = [True,False,True]
        with patch.object(cage,'_launch',return_value=(0,{'ok':True})), \
                patch.object(cage.time,'monotonic',side_effect=[300,300+cage.TINY['seconds']]), \
                self.assertRaisesRegex(cage.Refusal,'cleanup reached the deadline'):
            cage.collect(self.cmd)
        self.assertEqual(self.empty.call_count,3)

    def test_no_credit_after_termination(self):
        doc=json.dumps(self.mark).encode()
        for result in (-9,-15,137,255):
            with self.assertRaises(cage.Refusal):
                self.job(doc,rc=result)
        with self.assertRaises(cage.Refusal):
            self.job(doc,over=True,hanging=True)
        self.assertTrue(self.child.stdout.closed)
        self.child.kill.assert_called_once()

    def test_partial_foreign_or_repeated(self):
        doc=json.dumps(self.mark)
        for raw in ('',doc[:-1],doc+doc,'{}',doc.replace(self.unit,'other'),
                    doc.replace('"ok": true','"ok":true,"ok":false'),doc.replace('true','Infinity')):
            with self.assertRaises(cage.Refusal):
                self.job(raw.encode())
        with patch.object(cage,'MAX_REPORT',32),self.assertRaises(cage.Refusal):
            self.job(doc.encode())

    def test_summary_rejections(self):
        base = dict(tests=1,control='software-play',hardware_credit=False)
        for changes in ({'tests':True},{'tests':0},{'control':'contained'},{'hardware_credit':True}):
            with patch.object(cage,'collect',return_value=(0,{**base,**changes})),self.assertRaises(cage.Refusal):
                cage.run([],control='software-play',count=1)
        with patch.object(cage,'collect',return_value=(0,base)),self.assertRaises(cage.Refusal):
            cage.run([])
        with patch.object(cage,'collect',return_value=(0,base)),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cage.run([],control='software-play',count=1),0)

    def test_untested_or_skipped(self):
        for choice,expected in (('--contained',6),('--software-play',1)):
            for count,skips in ((expected,[]),(0,[]),(expected,['skipped'])):
                result = Mock(testsRun=count,skipped=skips,unexpectedSuccesses=[],expectedFailures=[])
                result.wasSuccessful.return_value=True
                runner=Mock()
                runner.run.return_value=result
                monitor=Mock(samples=3,peak=44)
                monitor.sample.return_value=45
                with patch.object(cage,'verify',return_value={}),patch.object(cage,'emit') as emit, \
                     patch.object(guard,'lease',return_value=contextlib.nullcontext()), \
                     patch.object(guard,'Thermal',return_value=monitor), \
                     patch.object(unittest,'TextTestRunner',return_value=runner):
                    ok = count==expected and not skips
                    with contextlib.nullcontext() if ok else self.assertRaises(guard.GuardError):
                        control.verified_control(choice)
                    self.assertEqual(emit.called,ok)
                    self.assertIsNone(control.CONTROL_MONITOR)


class Publication(unittest.TestCase):
    def setUp(self):
        # The 128-byte frames in Live.setUp make this a pure metadata exercise.
        fixture = control.Live()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.assertEqual(live.FRAME422,128)
        self.row = fixture.run_doc('79',{'prores-encode':True,'prores-decode':True},{},['a','b'])
        self.pre = dict(ready=True,**{k:self.row[k] for k in ('nodes','release','suite','build')})
        self.enterContext(patch.object(live,'plan',return_value=self.pre))
        self.make = self.enterContext(patch.object(cage,'command',return_value=['fake']))
        self.collect = self.enterContext(patch.object(cage,'collect',return_value=(0,self.row)))
        self.save = self.enterContext(patch.object(live,'save',return_value=live.EVIDENCE/'test.json'))
        self.tools = self.enterContext(patch.object(live,'tool_hashes',return_value=self.row['tools']))
        self.write = self.enterContext(patch.object(live.admission,'write_record',return_value=Path('/synthetic')))
        self.enterContext(patch.object(guard,'lease',return_value=contextlib.nullcontext()))
        self.enterContext(patch.object(live.admission,'speakers_locked',return_value=True))
        self.enterContext(patch.object(os,'uname',return_value=NS(release=control.R79)))
        self.exists = self.enterContext(patch.object(os.path,'lexists',return_value=False))

    def test_real_hold_blocks_even_with_good_evidence(self):
        self.assertTrue(live.INCIDENT_HOLD)
        for callback,args in ((live.publish,[self.row]),(live.supervise,['prores','example',True])):
            with self.assertRaises(guard.GuardError):
                callback(*args)
        for opts in ([],['--inside'],['--inside','--record'],['--record']):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(live.main(['prores','--slot','example',*opts]),2)
        self.collect.assert_not_called()
        self.write.assert_not_called()
        self.save.assert_not_called()

    def test_exit_before_save_before_publish(self):
        order=[]
        self.collect.side_effect=lambda cmd: (order.append('exit') or (0,self.row))
        self.save.side_effect=lambda out: (order.append('save') or live.EVIDENCE/'fake')
        self.write.side_effect=lambda *args,**kw: (order.append('publish') or Path('/synthetic'))
        with patch.object(live,'INCIDENT_HOLD',''):
            doc,rc=live.supervise('prores','example',True)
        self.assertEqual((rc,len(doc['records'])),(0,2))
        self.assertEqual(order,['exit','save','publish','publish'])
        self.assertNotIn('--record',self.make.call_args.args[0])
        self.assertNotIn('writable',self.make.call_args.kwargs)

    def test_record_not_requested(self):
        with patch.object(live,'INCIDENT_HOLD',''):
            self.assertEqual(live.supervise('prores','example',False)[1],0)
        self.write.assert_not_called()
        self.save.assert_called_once()

    def test_bad_reply(self):
        weak = json.loads(json.dumps(self.row['measured']))
        weak['quality']['decode']['ssim_all'] = 0.01
        changes = [{'suite':'ave'},{'release':control.R58},{'build':'58'},{'mode':'plan'},{'exit':False},
                   {'measured':weak},
                   {'nodes':{}},{'tools':{}},{'checks':{}},{'containment':{}},{'slot':'another'},
                   {'records':{}},{'evidence':'file'},{'verdict':'other'},{'verdict':'aborted'},{'jobs':{}}]
        with patch.object(live,'INCIDENT_HOLD',''):
            for change in changes:
                self.collect.return_value=(0,{**self.row,**change})
                with self.subTest(change=change),self.assertRaises(guard.GuardError):
                    live.supervise('prores','example',True)
            self.collect.return_value=(1,self.row)
            with self.assertRaises(guard.GuardError):
                live.supervise('prores','example',True)
            self.collect.return_value=(0,self.row)
            self.tools.return_value={}
            with self.assertRaises(guard.GuardError):
                live.supervise('prores','example',True)
        self.save.assert_not_called()
        self.write.assert_not_called()

    def test_storage_or_process_failure(self):
        with patch.object(live,'INCIDENT_HOLD',''):
            self.save.side_effect=OSError('synthetic disk error')
            with self.assertRaises(OSError):
                live.supervise('prores','example',True)
            self.collect.side_effect=cage.Refusal('no EOF')
            with self.assertRaises(cage.Refusal):
                live.supervise('prores','example',True)
        self.write.assert_not_called()

    def test_preexisting_and_failed_publication(self):
        for exists in (True,False):
            self.exists.return_value=exists
            self.write.side_effect=OSError('cannot persist')
            self.collect.return_value=(0,self.row.copy())
            with patch.object(live,'INCIDENT_HOLD',''):
                doc,rc=live.supervise('prores','example',True)
                self.assertEqual(rc,2)
                self.assertIn('publication failed',doc['records'])
        self.assertEqual(self.write.call_count,1)


if __name__=='__main__':
    sys.addaudithook(no_live)
    result=unittest.main(exit=False).result
    raise SystemExit(bool(DENIED or not result.wasSuccessful() or result.skipped))
