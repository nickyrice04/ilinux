"""Admission equivalence for the staged launcher candidates. Runs inside the candidates sandbox,
next to the candidate runtime.py, player.py and bridge_gate.py. No devices, no subprocesses."""
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / 'playback')]
import bridge_gate as g  # noqa: E402
import runtime as rt  # noqa: E402

R58, R79 = '7.3.0-1-58-ARCH', '7.3.0-1-79-ARCH'
J716C = b'apple,j716c\0apple,t6050\0apple,arm-platform\0'
MODULE = Path('/usr/lib/modules') / R79 / g.FEATURES['prores-encode']['module']


def world(release, compat=J716C, unlock=b'0\n'):
    files = {'/proc/device-tree/compatible': compat, g.UNLOCK: unlock}

    def read(root, path):
        return files.get(path)
    return patch.multiple(g, _read=read, os=SimpleNamespace(**{**{k: getattr(os, k) for k in dir(os)
                                                                  if not k.startswith('__')},
                                                               'uname': lambda: SimpleNamespace(release=release)}))


def original_pin(release, compat):
    return release == R58 and b'apple,j716c' in compat.split(b'\0')


def encode_checks():
    return [dict(name=name, ok=True, delta=12, count=12) for name in g.REQUIRED['prores-encode']]


class Candidates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.records = Path(tmp.name) / 'qualified'
        patcher = patch.object(g, 'RECORDS', self.records)
        patcher.start()
        self.addCleanup(patcher.stop)

    def hardware(self, release, compat=J716C, unlock=b'0\n'):
        with world(release, compat, unlock), patch.object(rt, 'regular', return_value=False):
            return rt.hardware()

    def test_no_pin_left(self):
        for name in ('runtime.py', 'playback/player.py'):
            self.assertNotIn('58-ARCH', (HERE / name).read_text())

    def test_58_matches_original_pin(self):
        combos = [(R58, J716C), (R79, J716C), ('7.3.0-1-51-ARCH', J716C), (R58, b'apple,j714c\0apple,t6050\0'),
                  (R58, b''), (R58, b'apple,j716cx\0')]
        for release, compat in combos:
            ready, note = self.hardware(release, compat)
            passed_gate = note != 'Apple engines have not been qualified on this board and kernel.'
            self.assertEqual(passed_gate, original_pin(release, compat), (release, compat, note))

    def test_module_without_safety_field(self):
        with world(R58,unlock=None):
            self.assertTrue(g.speakers_locked(self.records.parent))
            (self.records.parent/'sys/module/snd_soc_macaudio').mkdir(parents=True)
            self.assertFalse(g.speakers_locked(self.records.parent))

    def test_unlocked_speakers_refuse_even_on_58(self):
        ready, note = self.hardware(R58, unlock=b'1\n')
        self.assertEqual((ready, note), ({}, 'Apple engines have not been qualified on this board and kernel.'))

    @unittest.skipUnless(MODULE.is_file(), 'needs the staged 79 module tree')
    def test_79_needs_matching_record(self):
        self.assertEqual(self.hardware(R79)[0], {})
        checks = encode_checks()
        with world(R79):
            g.write_record('prores-encode', R79, rt.APR_HASH, checks, 'test-slot', records=self.records)
        with world(R79), patch.object(rt, 'regular', return_value=True), \
                patch.object(rt.os, 'access', return_value=True), \
                patch.object(rt, 'devices', return_value={rt.ENC: Path('/dev/null-enc'), rt.DEC: Path('/dev/null-dec')}), \
                patch.object(rt.sp, 'run', return_value=SimpleNamespace(returncode=1, stderr=b'')) as run:
            ready, note = rt.hardware()
        # Only the qualified encoder is offered; the decoder record is missing.
        self.assertEqual(ready, {rt.ENC: '/dev/null-enc'})
        self.assertEqual([c.args[0][-1] for c in run.call_args_list], [Path('/dev/null-enc')])

    @unittest.skipUnless(MODULE.is_file(), 'needs the staged 79 module tree')
    def test_79_record_tampering(self):
        checks = encode_checks()
        with world(R79):
            path = g.write_record('prores-encode', R79, rt.APR_HASH, checks, 'test-slot', records=self.records)
        rec = json.loads(path.read_text())
        cases = {'tool_sha256': '0' * 64, 'module_sha256': '1' * 64, 'release': R58, 'result': 'fail',
                 'slot': '', 'checks': [{'name': 'x', 'ok': False}], 'schema': 'other'}
        for key, value in cases.items():
            bad = dict(rec, **{key: value})
            path.chmod(0o600)
            path.write_text(json.dumps(bad))
            with world(R79):
                self.assertFalse(g.admit('prores-encode', rt.APR_HASH, records=self.records,
                                         require_engine=False), key)
        path.write_text(json.dumps(rec))
        with world(R79):
            self.assertTrue(g.admit('prores-encode', rt.APR_HASH, records=self.records, require_engine=False))
        path.chmod(0o664)
        with world(R79):
            self.assertFalse(g.admit('prores-encode', rt.APR_HASH, records=self.records, require_engine=False))
        path.chmod(0o600)
        link = self.records / 'prores-decode-7.3.0-1-79-ARCH.json'
        link.symlink_to(path)
        with world(R79):
            self.assertFalse(g.admit('prores-decode', rt.APR_HASH, records=self.records, require_engine=False))

    def test_record_refuses_failures(self):
        with world(R79), self.assertRaises(ValueError):
            g.write_record('prores-encode', R79, rt.APR_HASH, [{'name': 'x', 'ok': False}], 'slot',
                           records=self.records)
        with world(R79), self.assertRaises(ValueError):
            g.write_record('prores-encode', R79, rt.APR_HASH, [], 'slot', records=self.records)

    def test_player_gate(self):
        import player as p
        with world(R58), patch.object(p, 'regular', return_value=True), \
                patch.object(p.Path, 'resolve', lambda self, strict=False: Path('/usr/lib/x')):
            p.abi()  # passes the kernel gate and the (patched) package checks
        with world(R79), self.assertRaisesRegex(rt.Error, 'Unqualified board or kernel'):
            p.abi()


if __name__ == '__main__':
    unittest.main(verbosity=1)
