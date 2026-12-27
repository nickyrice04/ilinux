"""Exercise the single-file checker and the staged Overview code with tiny fake readings."""
import contextlib
import io
import json
import os
from pathlib import Path
import stat
import sys
from types import SimpleNamespace, ModuleType
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import embed
import test_headroom as samples
from ui import test_ui as ui


class Kernel:
    def __init__(self, read, space):
        self.reading, self.space = read, space
        self.names, self.opened = {}, []
        self.samples = 0
        for k in dir(os):
            if k.startswith('O_'):
                setattr(self,k,getattr(os,k))

    def open(self, name, flags):
        key = {v:k for k,v in samples.H.FILES.items()}[name]
        self.opened.append(key)
        if not flags & os.O_NOFOLLOW or flags & os.O_ACCMODE != os.O_RDONLY:
            raise AssertionError('wrong flags')
        if self.names:
            raise AssertionError('fd leak')
        self.names[7] = io.BytesIO(self.reading(key))
        return 7

    def read(self, fd, count):
        return self.names[fd].read(min(count,31))

    def close(self, fd):
        self.names.pop(fd).close()

    def lstat(self, path):
        return SimpleNamespace(st_mode=stat.S_IFDIR, st_dev={'/dev/shm':10,'/dev':9}[str(path)])

    def statvfs(self, path):
        if str(path) != '/dev/shm':
            raise AssertionError('wrong mount')
        self.samples += 1
        if isinstance(self.space,Exception):
            raise self.space
        return self.space

    def umask(self, mode):
        if mode != 0o077:
            raise AssertionError('wrong umask')


def candidate():
    module = ModuleType('health_staged')
    exec(compile(embed.generate()[0],'health.py','exec'),module.__dict__)
    return module


class Embedded(unittest.TestCase):
    def setUp(self):
        self.health = candidate()

    def execute(self, read, fs, *, full=False, failure=False, pretty=False):
        kernel = Kernel(read,fs)
        action = ['--snapshot'] if not full else []
        action += [] if pretty else ['--json']
        base = {**samples.Health.BASE, 'full':full, 'failures':['failure'] if failure else []}
        result = io.StringIO()
        with patch.multiple(self.health, os=kernel,snapshot=lambda:dict(base),report=lambda:dict(base),run=samples.live), \
             patch.object(self.health.sp,'run',side_effect=samples.live), \
             patch.object(sys,'argv',['eyelinux-health', *action]), contextlib.redirect_stdout(result):
            rc = self.health.main()
        self.assertEqual(rc, int(failure))
        self.assertFalse(kernel.names)
        self.assertEqual(kernel.opened, [] if full else ['meminfo','pressure','vmstat'])
        self.assertEqual(kernel.samples, int(not full))
        if pretty:
            return result.getvalue()
        doc = json.loads(result.getvalue())
        data = doc.pop('headroom',None)
        self.assertEqual(doc, base)
        return data

    def test_patch(self):
        self.assertEqual(embed.generate()[1],(HERE/'embedded-health.patch').read_text())
        with patch.object(embed,'SAMPLE','f'*64), self.assertRaises(ValueError):
            embed.generate()
        with patch.object(embed,'SOURCE','f'*64), self.assertRaises(ValueError):
            embed.generate()

    def test_end_to_end(self):
        for name,args in samples.SAMPLES.items():
            for failed in (False, True):
                r = self.execute(*args,failure=failed)
                self.assertEqual(r,samples.take(name))
                text = self.execute(*args,pretty=True,failure=failed)
                self.assertEqual(text.count('Note '),len(r['attention']))
                for lang in ('en','da'):
                    notice = ui.notice(ui.arrive(r, '16:18:00'),lang)
                    self.assertEqual(bool(notice),bool(r['attention']))

    def test_no_probe_during_verification(self):
        self.assertIsNone(self.execute(samples.live,AssertionError(),full=True))

    def test_missing_measurement_does_not_clear_incident(self):
        low = self.execute(*samples.SAMPLES['incident-like, after the kill'])
        prior = ui.arrive(low,'16:09:00')
        for args in ((samples.readings(),OSError()),(samples.readings(pressure=b''), samples.space()),
                     (samples.readings(meminfo=OSError()),samples.space())):
            partial=self.execute(*args)
            self.assertIsNone(partial)
            older=ui.arrive(partial,'16:10:00',prior)
            self.assertIn('16:09:00',ui.notice(older))
            self.assertIn('no newer',ui.notice(older))
        fresh=self.execute(*samples.SAMPLES['healthy'])
        self.assertEqual(ui.notice(ui.arrive(fresh,'16:11:00',prior)),'')

    def test_new_warning_while_other_reading_missing(self):
        r=self.execute(samples.readings(meminfo=b'x'*70000),samples.space(free=0))
        self.assertIn('ram',r['unknown'])
        self.assertIn('shared-space-low',r['attention'])
        self.assertIn('0 MiB',ui.notice(ui.arrive(r,'16:09:00')))

    def test_no_private_diagnostic_text(self):
        r=self.execute(samples.readings(vmstat=OSError('PRIVATE'),some='25.00'),OSError('PRIVATE'))
        self.assertIn('memory-stalls',r['attention'])
        self.assertNotIn('PRIVATE',json.dumps(r))


if __name__=='__main__':
    unittest.main()
