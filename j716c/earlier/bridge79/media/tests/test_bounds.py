"""No media commands. No device access. Only tiny ordinary files and fakes."""
import contextlib
import io
from pathlib import Path
import sys
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from live import bounded as b, cage, guard, run as live


class Bounds(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory(dir='/tmp')))
        self.a = self.work/'hwplay.yuv'
        self.b = self.work/'swplay.yuv'
        for p in self.a, self.b:
            p.write_bytes(b'z' * 48)

    def test_no_whole_file_reads(self):
        with patch.object(Path, 'read_bytes', side_effect=AssertionError('whole-file read')), \
             patch.object(b, 'CHUNK', 2):
            self.assertEqual(b.compare(self.a, self.b, 4, 12), (True, None))
            with self.b.open('rb+') as f:
                f.seek(27)
                f.write(b'X')
            self.assertEqual(b.compare(self.a, self.b, 4, 12), (False, 6))

    def test_zero_short_surplus_and_oversize(self):
        for which in self.a, self.b:
            for n in [0, 44, 47, 49, 52, 201]:
                which.write_bytes(b'z' * n)
                self.assertEqual(live._exact(self.work,self.a.name,self.b.name,4,12), (False, -1))
            which.write_bytes(b'z' * 48)
        with patch.object(b, 'FILE', 47):
            with self.assertRaises(b.Invalid):
                b.compare(self.a, self.b, 4, 12)

    def test_reported_huge_file_rejected_before_open(self):
        # No allocation or sparse file. Substitute just the returned stat size.
        st=list(self.a.lstat())
        st[6] = 65_548_320_768
        with patch.object(Path,'lstat',return_value=os.stat_result(st)), \
             patch.object(os, 'open', side_effect=AssertionError('opened oversized producer output')):
            with self.assertRaises(b.Invalid):
                b.compare(self.a, self.b, 1280*720*4, 12)
            with self.assertRaises(b.Invalid):
                b.text(self.a)

    def test_bad_frame_dimensions(self):
        for length, n in ((0, 12), (4, 0), (-4, -12), (True, 12), (4, 25), (4, 12.0)):
            with self.assertRaises(b.Invalid): b.compare(self.a, self.b, length, n)

    def test_nonregular_inputs_refused(self):
        for make in (lambda: self.a.symlink_to(self.b), lambda: self.a.hardlink_to(self.b),
                     lambda: os.mkfifo(self.a), lambda: self.a.mkdir()):
            self.a.unlink()
            make()
            with self.assertRaises(b.Invalid): b.text(self.a)

    def test_same_file(self):
        with self.assertRaises(b.Invalid): b.compare(self.a,self.a,4,12)

    def test_change_during_read(self):
        with self.assertRaises(b.Invalid):
            with b.regular(self.a, 64):
                self.a.write_bytes(b'x')
        with self.assertRaises(b.Invalid):
            with b.regular(self.a, 64):
                self.b.replace(self.a)

    def test_text_limit(self):
        self.assertEqual(len(b.text(self.a, 48)), 48)
        with self.assertRaises(b.Invalid): b.text(self.a, 47)

    def test_bounded_stderr(self):
        class Reader(io.BytesIO):
            def read(self, n=-1):
                if not 0 <= n <= 8192: raise AssertionError(n)
                return super().read(n)
        log=Reader(b'first'+b'Z'*20000+b'last')
        result=guard._diagnostics(log, 1)
        self.assertTrue(result.startswith('first') and result.endswith('last'))
        self.assertLess(len(result), 8500)
        self.assertEqual(len(guard._diagnostics(log, 0)), 8192)

    def test_cannot_bypass_missing_isolation(self):
        with patch.object(cage, 'verify', side_effect=cage.Refusal('no cage')), \
             patch.object(guard.sp, 'Popen', side_effect=AssertionError('ran child')):
            with self.assertRaises(cage.Refusal):
                guard.run(['/no/such/job'], Mock(), cwd=self.work)
            with self.assertRaises(cage.Refusal), guard.workdir():
                self.fail('unguarded work area')

    def test_all_raw_outputs_have_sizes_and_limits(self):
        jobs = [j for f in live.SUITES.values() for j in f().jobs]
        self.assertNotIn('raw-apple',[j.name for j in jobs])
        self.assertEqual(sum(bool(j.raw) for j in jobs), 10)
        for job in jobs:
            args = ' '.join(map(str, job.argv))
            self.assertNotIn('.nut',args)
            if not job.raw: continue
            name, size = job.raw
            self.assertIn(name,args)
            self.assertIn(size,(1280*720*4*12,1280*720*3//2*24))
            self.assertLess(size,b.FILE)
            if job.name == 'play-apple':
                self.assertIn('--of=rawvideo',job.argv)
                self.assertIn('--frames=13',job.argv)
            elif job.argv[0] == live.GST:
                self.assertIn('eos-after=26',job.argv)
            else:
                self.assertIn('-fps_mode passthrough',args)
                want = '25' if size == 24*live.FRAME420 else '13'
                self.assertIn('-frames:v '+want,args)

    def test_raw_gate(self):
        job = live.Job('raw', ['/fake'], raw=(self.a.name, 48))
        for rc in (None, False, 255, -9):
            with self.assertRaises(guard.GuardError): live.finished(job,self.work,{'rc':rc})
        live.finished(job,self.work,{'rc':0})
        self.a.write_bytes(b'x'*49)
        with self.assertRaises(guard.GuardError): live.finished(job,self.work,{'rc':0})

    def test_failure_stops_before_quality_and_evaluation(self):
        for case, rc in (('encoder',234), ('too much output',0), ('timeout',None)):
            with self.subTest(case=case):
                first = live.Job('raw', ['/fake'], raw=(self.a.name, 47))
                second = live.Job('quality', ['/fake'], needs=('raw',))
                suite = live.Suite(('fake',), {}, {}, [first, second], Mock(side_effect=AssertionError('evaluated')))
                data = [], [], {'nodes':{},'build':'58','release':'fake'}
                thermal = Mock(peak=49)
                thermal.sample.return_value=49
                with patch.dict(live.SUITES, fake=lambda:suite), \
                     patch.object(live, 'preconditions',return_value=data), \
                     patch.object(cage,'verify',return_value={}), \
                     patch.object(guard,'Thermal',return_value=thermal), \
                     patch.object(guard,'lease',return_value=contextlib.nullcontext()), \
                     patch.object(guard,'workdir',return_value=contextlib.nullcontext(self.work)), \
                     patch.object(guard,'run',return_value=(rc,'',0.01)) as sub, \
                     patch.object(live.admission,'write_record',side_effect=AssertionError('wrote record')):
                    with self.assertRaises(guard.GuardError):
                        live.execute('fake','dry-run',True)
                    sub.assert_not_called()
                    report = live.execute('fake','dry-run',False)
                    self.assertEqual(report['verdict'],'aborted')
                    self.assertEqual(sub.call_count,1)
                    self.assertEqual(sub.call_args.kwargs['file_limit'], 48)
                    self.assertNotIn('quality',report['jobs'])

    def test_scope_limits(self):
        rows = {'memory.max':256*b.MiB, 'memory.high':128*b.MiB, 'memory.swap.max':0,'pids.max':64}
        for key, val in rows.items(): (self.work/key).write_text(str(val))
        self.assertEqual(cage.task_limits(self.work,cage.DEFAULT),rows)
        for key in rows:
            for invalid in ('max','-1','9999999999999','1.25',''):
                (self.work/key).write_text(invalid)
                with self.assertRaises(cage.Refusal): cage.task_limits(self.work,cage.DEFAULT)
            (self.work/key).write_text(str(rows[key]))

    def test_scope_plan_has_no_timer_or_device(self):
        args=cage.command(['fake'],limits=cage.TINY)
        self.assertIn('--scope', args)
        self.assertIn('--collect', args)
        self.assertNotIn('--dev-bind', args)
        self.assertNotIn('--bind', args)
        self.assertFalse(any(x.startswith('--on-') for x in args))
        self.assertEqual(args.count('--tmpfs'),2)
        self.assertIn('MemorySwapMax=0',args)
        for path in ('/dev/video0', '/dev/zero', '/dev/sda'):
            with self.assertRaises(cage.Refusal): cage.command(['fake'],devices=[path],limits=cage.TINY)
        with self.assertRaises(cage.Refusal): cage.command(['fake'],writable=[Path('/tmp')])

    def test_reports_need_correct_version_build_pair(self):
        row = dict(schema=live.SCHEMA, mode='run', suite='prores',build='58',verdict='pass')
        self.assertEqual(live.compare(row,row)[1],2)
        self.assertEqual(live.compare(row,dict(row,build='79',schema='bridge79-media-live/1'))[1],2)


if __name__ == '__main__':
    unittest.main()
