#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Regression tests for tools/pmrec.py and tools/pmtrace.py.

Fixtures are the QEMU fault-injection results in results/qemu/run-0207
(recorder images and persistent-trace dumps from the boot after each
injected hang) plus small synthetic inputs made here. Each tool runs as a
subprocess under python3 -I, as an operator would run it.

Run: python3 -I -B tests/pmtools/test_pmtools.py   (from summit/sleep)
"""
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.normpath(os.path.join(HERE, '..', '..'))
PMREC = os.path.join(TOP, 'tools', 'pmrec.py')
PMTRACE = os.path.join(TOP, 'tools', 'pmtrace.py')
RUN = os.path.join(TOP, 'results', 'qemu', 'run-0207')

# case: (classification, state, open callbacks as (dev, phase, verb), last phase)
RECORDER = {
    'baseline': ('record', 'idle', [], 'thaw_processes done'),
    'retention-reboot': ('record', 'idle', [], None),
    'hang-cold': ('zero-filled', None, [], None),
    'hang-suspend-panic': ('record', 'panic', [('pmhang.1', 'dpm_suspend', 'suspend')],
                           'dpm_suspend start'),
    'hang-resume-warm': ('record', 'warned', [('pmhang.1', 'dpm_resume', 'resume')],
                         'dpm_resume start'),
    'oops-async-panic': ('record', 'panic', [('pmhang.1', 'dpm_suspend', 'suspend')],
                         'dpm_suspend start'),
    'spin-irqsoff-panic': ('record', 'panic', [('pmhang.1', 'dpm_suspend', 'suspend')],
                           'dpm_suspend start'),
    'stall-probe': ('record', 'panic', [], 'dpm_prepare start'),
}
# case: (open phases, open callbacks as (dev, phase, verb))
TRACE = {
    'baseline': ([], []),
    'hang-cold': ([], []),
    'hang-suspend-panic': (['dpm_suspend'], [('pmhang.1', 'dpm_suspend', 'suspend')]),
    'hang-resume-warm': (['dpm_resume'], [('pmhang.1', 'dpm_resume', 'resume')]),
    'oops-async-panic': (['dpm_suspend'], [('pmhang.1', 'dpm_suspend', 'suspend')]),
    'spin-irqsoff-panic': (['dpm_suspend'], [('pmhang.1', 'dpm_suspend', 'suspend')]),
    'stall-probe': (['dpm_prepare'], []),
}


def run(tool, *args):
    r = subprocess.run([sys.executable, '-I', tool, *args], capture_output=True, text=True,
                       check=False, timeout=60)
    return r.returncode, r.stdout, r.stderr


def run_json(tool, path):
    rc, out, err = run(tool, '--json', path)
    return rc, json.loads(out), err


@unittest.skipUnless(os.path.isdir(RUN), 'QEMU fixtures not present')
class RecorderFixtures(unittest.TestCase):
    def test_cases(self):
        for case, (cls, state, opened, last) in RECORDER.items():
            with self.subTest(case=case):
                path = os.path.join(RUN, case, 'boot2.recorder.bin')
                rc, d, _ = run_json(PMREC, path)
                self.assertEqual(d['classification'], cls)
                self.assertEqual(d['valid'], cls == 'record')
                self.assertEqual(rc, 0 if cls == 'record' else 2)
                if cls != 'record':
                    continue
                self.assertEqual(d['state'], state)
                self.assertEqual([(o['dev'], o['phase'], o['verb']) for o in d['open']], opened)
                self.assertEqual(d['last_phase'], last)
                self.assertEqual(d['bad'], 0)

    def test_hang_note_names_device(self):
        rc, d, _ = run_json(PMREC, os.path.join(RUN, 'hang-suspend-panic', 'boot2.recorder.bin'))
        self.assertEqual(rc, 0)
        self.assertIn('pmhang.1', d['note'])
        self.assertTrue(all(o['age_ms'] > 5000 for o in d['open']))

    def test_text_output_lists_open_callback(self):
        rc, out, _ = run(PMREC, os.path.join(RUN, 'hang-resume-warm', 'boot2.recorder.bin'))
        self.assertEqual(rc, 0)
        self.assertIn('pmhang.1', out)
        self.assertIn('dpm_resume', out)


@unittest.skipUnless(os.path.isdir(RUN), 'QEMU fixtures not present')
class TraceFixtures(unittest.TestCase):
    def test_cases(self):
        for case, (phases, opened) in TRACE.items():
            with self.subTest(case=case):
                rc, d, _ = run_json(PMTRACE, os.path.join(RUN, case, 'boot2.trace.txt'))
                self.assertEqual(rc, 0)
                self.assertEqual([p['action'] for p in d['open_phases']], phases)
                self.assertEqual([(o['dev'], o['phase'], o['verb']) for o in d['open_callbacks']],
                                 opened)

    def test_sleepgraph_copy_has_stamp(self):
        with tempfile.TemporaryDirectory() as t:
            out = os.path.join(t, 'sg.txt')
            rc, _, _ = run(PMTRACE, '--sleepgraph', out,
                           os.path.join(RUN, 'hang-suspend-panic', 'boot2.trace.txt'))
            self.assertEqual(rc, 0)
            with open(out) as f:
                text = f.read()
            self.assertIn('# ', text[:4096])
            self.assertIn('device_pm_callback_start', text)


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def path(self, name, data):
        p = os.path.join(self.tmp.name, name)
        with open(p, 'wb' if isinstance(data, bytes) else 'w') as f:
            f.write(data)
        return p

    def test_recorder_zero(self):
        rc, d, _ = run_json(PMREC, self.path('z.bin', bytes(65536)))
        self.assertEqual((rc, d['classification'], d['valid']), (2, 'zero-filled', False))

    def test_recorder_garbage(self):
        r = random.Random(7)
        rc, d, _ = run_json(PMREC, self.path('g.bin', bytes(r.getrandbits(8) for _ in range(65536))))
        self.assertEqual((rc, d['valid']), (2, False))
        self.assertNotEqual(d['classification'], 'record')

    def test_recorder_too_short(self):
        rc, d, _ = run_json(PMREC, self.path('s.bin', bytes(100)))
        self.assertEqual((rc, d['valid']), (2, False))

    def test_trace_empty(self):
        rc, d, _ = run_json(PMTRACE, self.path('e.txt', ''))
        self.assertEqual(rc, 0)
        self.assertEqual((d['open_phases'], d['open_callbacks']), ([], []))

    def trace(self, lines):
        hdr = '# tracer: nop\n#\n'
        return self.path('t.txt', hdr + ''.join(lines))

    def test_trace_unmatched_start_is_open(self):
        p = self.trace([
            '  sh-1   [000] .....   1.000000: suspend_resume: dpm_suspend[2] begin\n',
            '  sh-1   [000] .....   1.000100: device_pm_callback_start: mydrv mydev, '
            'parent: platform, bus [suspend]\n',
            '  sh-1   [000] .....   1.000200: device_pm_callback_start: other otherdev, '
            'parent: platform, bus [suspend]\n',
            '  sh-1   [000] .....   1.000300: device_pm_callback_end: other otherdev, err=0\n',
        ])
        rc, d, _ = run_json(PMTRACE, p)
        self.assertEqual(rc, 0)
        self.assertEqual([o['dev'] for o in d['open_callbacks']], ['mydev'])
        self.assertEqual([x['action'] for x in d['open_phases']], ['dpm_suspend'])

    def test_trace_matched_pairs_close(self):
        p = self.trace([
            '  sh-1   [000] .....   1.000000: suspend_resume: dpm_suspend[2] begin\n',
            '  sh-1   [000] .....   1.000100: device_pm_callback_start: mydrv mydev, '
            'parent: platform, bus [suspend]\n',
            '  sh-1   [000] .....   1.000300: device_pm_callback_end: mydrv mydev, err=0\n',
            '  sh-1   [000] .....   1.000400: suspend_resume: dpm_suspend[2] end\n',
        ])
        rc, d, _ = run_json(PMTRACE, p)
        self.assertEqual(rc, 0)
        self.assertEqual((d['open_phases'], d['open_callbacks']), ([], []))


if __name__ == '__main__':
    unittest.main(verbosity=1)
