#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests for tools/eyepm.py: fake /proc and /sys, QEMU fixtures, no root.

Run: python3 -I -B tests/pmtools/test_eyepm.py   (from summit/sleep)
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(TOP, 'tools'))
import eyepm  # noqa: E402

RUN = os.path.join(TOP, 'results', 'qemu', 'run-0207')
GOOD = ('console=tty0 panic=0 reserve_mem=2M:16K:eyepmwd reserve_mem=1M:16K:eyeoops '
        'reserve_mem=4M:16K:eyetrace trace_instance=eyepm^traceoff@eyetrace '
        'trace_instance=eyeprev=eyepm apple_sleep.s2idle_wdt_secs=60 no_console_suspend')


class Fake:
    def __init__(self, cmdline, patched=True, eyepmwd=True):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.put('/proc/cmdline', cmdline)
        self.put('/proc/sys/kernel/osrelease', '7.3.0-test')
        self.put('/sys/power/pm_test', '[none] core processors platform devices freezer')
        self.put('/sys/power/mem_sleep', 's2idle [deep]')
        self.put('/sys/module/printk/parameters/console_suspend', 'N')
        self.put('/sys/module/pstore/parameters/backend', 'ramoops')
        if patched:
            self.put('/sys/module/apple_sleep/parameters/s2idle_wdt_secs', '60')
        if eyepmwd:
            os.makedirs(self.p('/sys/module/eyepmwd'))
        os.makedirs(self.p('/sys/kernel/tracing/instances/eyeprev'))

    def p(self, path):
        return os.path.join(self.root, path.lstrip('/'))

    def put(self, path, text, binary=False):
        os.makedirs(os.path.dirname(self.p(path)), exist_ok=True)
        with open(self.p(path), 'wb' if binary else 'w') as f:
            f.write(text)

    def close(self):
        self.tmp.cleanup()


def rows_dict(rows):
    return {item: (val, ok) for item, val, ok in rows}


class Check(unittest.TestCase):
    def test_ready(self):
        f = Fake(GOOD)
        try:
            rows, ready = eyepm.check(f.root)
            self.assertTrue(ready)
            d = rows_dict(rows)
            self.assertEqual(d['reserve_mem eyepmwd'], ('2M:16K:eyepmwd', True))
            self.assertEqual(d['apple_sleep.s2idle_wdt_secs (cmdline)'], ('60', True))
            self.assertEqual(d['no_console_suspend'], ('present', True))
            self.assertEqual(d['panic'][0], '0')
        finally:
            f.close()

    def test_stock_build_not_ready(self):
        f = Fake('console=tty0 panic=0', patched=False, eyepmwd=False)
        try:
            rows, ready = eyepm.check(f.root)
            self.assertFalse(ready)
            d = rows_dict(rows)
            self.assertEqual(d['opt-in WD2 patch in this kernel'][1], False)
            self.assertEqual(d['apple_sleep.s2idle_wdt_secs (cmdline)'], ('0', False))
            self.assertEqual(d['reserve_mem eyepmwd'][1], False)
        finally:
            f.close()

    def test_zero_secs_is_not_armed(self):
        f = Fake(GOOD.replace('s2idle_wdt_secs=60', 's2idle_wdt_secs=0'))
        try:
            _, ready = eyepm.check(f.root)
            self.assertFalse(ready)
        finally:
            f.close()

    def test_main_check_prints_and_returns_zero(self):
        f = Fake(GOOD)
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = eyepm.main(['eyepm.py', '--root', f.root, 'check'])
            self.assertEqual(rc, 0)
            self.assertIn('ready for the instrumented run', out.getvalue())
        finally:
            f.close()

    def test_main_check_not_ready_returns_one(self):
        f = Fake('console=tty0 panic=0', patched=False, eyepmwd=False)
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = eyepm.main(['eyepm.py', '--root', f.root, 'check'])
            self.assertEqual(rc, 1)
            self.assertIn('not ready', out.getvalue())
        finally:
            f.close()

    def test_main_usage_errors_return_two(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(eyepm.main(['eyepm.py', 'check', '--root']), 2)
            self.assertEqual(eyepm.main(['eyepm.py', 'bogus']), 2)
            self.assertEqual(eyepm.main(['eyepm.py', 'collect']), 2)


class Plan(unittest.TestCase):
    def test_plan_names_every_prerequisite(self):
        text = eyepm.plan()
        for needle in ('reserve_mem=2M:16K:eyepmwd', 'trace_instance=eyeprev=eyepm',
                       'apple_sleep.s2idle_wdt_secs=60', 'no_console_suspend',
                       'echo devices > /sys/power/pm_test', 'echo none > /sys/power/pm_test',
                       'power/device_pm_callback_start'):
            self.assertIn(needle, text)
        # The readiness gate comes after the setup and before the test itself.
        gate = text.index('`eyepm.py check`: go on only if it exits 0')
        self.assertLess(text.index('tracing_on=1'), gate)
        self.assertLess(gate, text.index('echo devices > /sys/power/pm_test'))


@unittest.skipUnless(os.path.isdir(RUN), 'QEMU fixtures not present')
class CollectAndReport(unittest.TestCase):
    def setUp(self):
        self.f = Fake(GOOD)
        case = os.path.join(RUN, 'hang-suspend-panic')
        with open(os.path.join(case, 'boot2.recorder.bin'), 'rb') as src:
            self.f.put('/sys/kernel/debug/eyepmwd/previous', src.read(), binary=True)
        with open(os.path.join(case, 'boot2.trace.txt')) as src:
            self.f.put('/sys/kernel/tracing/instances/eyeprev/trace', src.read())
        self.f.put('/sys/fs/pstore/dmesg-ramoops-0', 'Kernel panic - not syncing: eyepmwd')
        self.out = os.path.join(self.f.root, 'collected')

    def tearDown(self):
        self.f.close()

    def test_collect_then_report(self):
        with contextlib.redirect_stdout(io.StringIO()):
            rc = eyepm.collect(self.out, self.f.root)
        self.assertEqual(rc, 0)
        self.assertEqual(os.stat(self.out).st_mode & 0o777, 0o700)
        for name in ('recorder.bin', 'trace.txt', 'meta.json', 'pstore/dmesg-ramoops-0'):
            self.assertTrue(os.path.exists(os.path.join(self.out, name)), name)
        with open(os.path.join(self.out, 'meta.json')) as f:
            meta = json.load(f)
        self.assertIn('No such file', meta['files']['eyepmwd-status.txt'])
        rep = eyepm.report(self.out)
        self.assertEqual(rep['recorder']['classification'], 'record')
        self.assertEqual(rep['verdict'], ['pmhang.1 dpm_suspend suspend: started, never returned'])
        self.assertEqual(rep['pstore'], ['dmesg-ramoops-0'])

    def test_collect_refuses_existing_dir(self):
        os.makedirs(self.out)
        with self.assertRaises(FileExistsError):
            eyepm.collect(self.out, self.f.root)

    def test_report_clean_baseline(self):
        d = os.path.join(self.f.root, 'base')
        os.makedirs(d)
        shutil.copyfile(os.path.join(RUN, 'baseline', 'boot2.recorder.bin'),
                        os.path.join(d, 'recorder.bin'))
        shutil.copyfile(os.path.join(RUN, 'baseline', 'boot2.trace.txt'),
                        os.path.join(d, 'trace.txt'))
        rep = eyepm.report(d)
        self.assertEqual(rep['verdict'], ['no callback left open in what survived'])

    def test_report_empty_dir(self):
        d = os.path.join(self.f.root, 'empty')
        os.makedirs(d)
        rep = eyepm.report(d)
        self.assertEqual(rep['pstore'], [])
        self.assertNotIn('recorder', rep)


if __name__ == '__main__':
    unittest.main(verbosity=1)
