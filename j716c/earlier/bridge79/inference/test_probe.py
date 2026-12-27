"""Offline failures and controls. No launchers, model data, kernel changes or simulated uname."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bindings as b
import candidate
import probe
from shape import proof


def example(build):
    trial = build == 79
    return dict(schema='bridge79.inference.probe/1', authorized=False, verdict='pass',
                stack=b.STACK, exit=0, kernel=dict(build=build, uptime_s=250),
                checks={'boot': 'guarded_trial' if trial else 'default', 'gpu': 'g17c_aurora',
                        'drivers': 'pass', 'telemetry': 'pass', 'handoff': 'metadata_only',
                        'mlx': {'sources': 55, 'extensions': b.ACTIVE['extensions'], 'runtime': 13},
                        'gguf': {'receipts': 3, 'pins': 33, 'binaries': 11}},
                snapshot=dict(dict.fromkeys(candidate.FLAG_KEYS, True), die_c=45),
                holds=[], unavailable=[], regressions=[],
                workloads=dict.fromkeys(probe.TASKS, 'blocked_by_release' if trial else 'static_match_only'),
                blockers=['build79_workloads_unqualified'] + (['private_vulkan_release_pin_is_58'] if trial else []))


def thermal_state():
    return dict(t=100., die_c=50., fans_rpm=[0, 0], events={}, fan_assist={'status': 'idle'},
                requested_khz=2100000, cap_khz=1992000)


class Identity(unittest.TestCase):
    def test_both_boot_contracts(self):
        # Reconstruct sysfs text from the real archived plan, never altering the host.
        for release in (b.PREVIOUS, b.TRIAL):
            trial = release == b.TRIAL
            plan = json.loads(b.PLAN.read_bytes())
            m = plan['expect' if trial else 'base']['measurements']
            words = plan['expect']['cmdline_words']
            if not trial:
                words = words[:10]
                words[6] = 'panic=0'
            meta = {'measurements': ''.join(f'0 1 {k} 2 {v}\n' for k, v in m.items()).encode(),
                    'cmdline': ' '.join(words+['idle=nop', 'arm64.nowfxt']).encode(),
                    'compatible': b'apple,j716c\0apple,t6050\0apple,arm-platform\0',
                    'panic': b'10' if trial else b'0', 'handle_boot_enabled': b'Y',
                    'open_timeout': b'900' if trial else b'0', 'aurora,trial': b'aurora/stage2-eye79.bin\0'}
            present = {'aurora,trial'} if trial else set()
            with patch.object(probe, 'read', lambda p: meta[Path(p).name]), \
                 patch.object(probe, 'exists', lambda p: Path(p).name in present):
                self.assertEqual(probe.boot(release), 'guarded_trial' if trial else 'default')
                for key, wrong in (('measurements', meta['measurements']*2),
                                   ('measurements', meta['measurements'].replace(b'esp-kernel', b'other')),
                                   ('cmdline', meta['cmdline'] + b' panic=0'),
                                   ('compatible', b'apple,j716s\0'), ('panic', b'31'),
                                   ('handle_boot_enabled', b'N'), ('open_timeout', b'42')):
                    with self.subTest(release=release, key=key), patch.dict(meta, {key: wrong}):
                        self.assertRaises(b.Mismatch, probe.boot, release)
                if trial:
                    with patch.dict(meta, {'aurora,trial': b'aurora/stage2-eye84.bin\0'}):
                        self.assertRaises(b.Mismatch, probe.boot, release)
                    for item in ('apple_sep', 'status'):
                        present.add(item)
                        self.assertRaises(b.Mismatch, probe.boot, release)
                        present.remove(item)
                present.symmetric_difference_update({'aurora,trial'})
                self.assertRaises(b.Mismatch, probe.boot, release)

    def test_module_match(self):
        for release, other in ((b.TRIAL, b.PREVIOUS), (b.PREVIOUS, b.TRIAL)):
            note = bytes.fromhex('040000001400000003000000474e5500' + b.AURORA[release][0])
            probe.check_gpu_note(release, note)
            self.assertRaises(b.Mismatch, probe.check_gpu_note, other, note)
            self.assertRaises(b.Mismatch, probe.check_gpu_note, release, note[:-1])

    def test_no_approval(self):
        self.assertEqual(candidate.REVIEWED, ())
        for client in probe.TASKS:
            self.assertEqual(candidate.reasons(client, example(79)), ['no_reviewed_79_receipt'])
            self.assertEqual(candidate.reasons(client, example(58)), ['use_unchanged_58_guard'])
        self.assertEqual(candidate.reasons('unknown', example(79)), ['unknown_client'])

    def test_immutable_path(self):
        with tempfile.TemporaryDirectory(dir=HERE) as d:
            root = Path(d)
            plain = root/'plain'
            plain.write_bytes(b'synthetic')
            plain.chmod(0o400)
            digest = hashlib.sha256(b'synthetic').hexdigest()
            def check(path):
                return b.pinned(path, digest, 'fixture', owner=os.getuid(), mode=0o400, data=True)
            self.assertEqual(check(plain), b'synthetic')
            link = root/'link'
            link.symlink_to(plain)
            self.assertRaises(b.Mismatch, check, link)
            pipe = root/'pipe'
            os.mkfifo(pipe)
            self.assertRaises(b.Mismatch, check, pipe)
            hidden = root/'extra'
            hidden.hardlink_to(plain)
            self.assertRaises(b.Mismatch, check, plain)
            hidden.unlink()
            plain.chmod(0o600)
            self.assertRaises(b.Mismatch, check, plain)
            plain.write_bytes(b'tampered!')
            plain.chmod(0o400)
            self.assertRaises(b.Mismatch, check, plain)

    def test_proof_cannot_replay(self):
        with tempfile.TemporaryDirectory(dir=HERE) as d:
            folder = Path(d)
            record = dict(client='reader', scope='supervised-test-only', stack=b.STACK,
                          private_driver=b.SO, plan=b.PLAN_SHA, release=b.TRIAL)
            for field, suffix, mode in [('private_compute', '.compute.json', 0o400),
                                        ('safety_review', '.review.json', 0o400),
                                        ('test_wrapper', '.py', 0o500)]:
                payload = ('# synthetic non-executable content '+field).encode()
                record[field] = hashlib.sha256(payload).hexdigest()
                path = folder/('reader'+suffix)
                path.write_bytes(payload)
                path.chmod(mode)
            receipt = folder/'reader.json'
            receipt.write_text(json.dumps(record))
            receipt.chmod(0o400)
            grant = ('reader', b.STACK, hashlib.sha256(receipt.read_bytes()).hexdigest())
            with patch.object(candidate, 'RECEIPTS', folder), patch.object(candidate, 'REVIEWED', (grant,)), \
                 patch.object(proof, 'recorded', return_value=({}, record['private_compute'])) as verified:
                self.assertFalse(candidate.reasons('reader', example(79)))
                verified.assert_called_once_with(79, current=True)
                verified.return_value = ({}, '0'*64)
                self.assertTrue(candidate.reasons('reader', example(79)))
                verified.return_value = ({}, record['private_compute'])
                self.assertTrue(candidate.reasons('fast_chat', example(79)))
                self.assertTrue(candidate.reasons('reader', example(58)))
                report = example(79)
                report['stack'] = 'unknown'
                self.assertTrue(candidate.reasons('reader', report))
                (folder/'reader.compute.json').unlink()
                self.assertTrue(candidate.reasons('reader', example(79)))

    def test_snapshot_denials(self):
        candidate.verify_snapshot(example(79), 79)
        cases = [('authorized', True), ('stack', 'garbage'), ('checks', {}), ('regressions', ['x']),
                 ('holds', ['stock_clocks']), ('blockers', []), ('workloads', {}), ('exit', False)]
        for k, v in cases:
            report = example(79)
            report[k] = v
            self.assertRaises(b.Mismatch, candidate.verify_snapshot, report, 79)
        for key in candidate.FLAG_KEYS:
            report = example(79)
            report['snapshot'][key] = False
            self.assertRaises(b.Mismatch, candidate.verify_snapshot, report, 79)
        for t in (0, 204, 720, 900):
            report = example(79)
            report['kernel']['uptime_s'] = t
            self.assertRaises(b.Mismatch, candidate.verify_snapshot, report, 79)


class Resources(unittest.TestCase):
    def test_thermal(self):
        good = thermal_state()
        probe.thermal(good, 100)
        for key, value in [('die_c', False), ('die_c', 0), ('die_c', 85), ('die_c', float('nan')),
                           ('t', 96), ('t', 101), ('t', float('inf')), ('fans_rpm', [0]),
                           ('fans_rpm', [0, True]), ('fans_rpm', [-1, 0]),
                           ('fan_assist', {'status': 'disabled'}), ('events', {'sensor-lost': 1}),
                           ('events', {'down': 1}), ('events', {'hard': 1})]:
            with self.subTest(key=key, value=value):
                self.assertRaises(b.Mismatch, probe.thermal, {**good, key: value}, 100)

    def test_group_ceiling(self):
        g = probe.GIB
        root = '/sys/fs/cgroup'
        render = Path('/sys/class/drm/renderD129')
        meta = {'/proc/meminfo': b'MemAvailable: 100663296 kB\n', '/proc/self/cgroup': b'0::/parent/client\n',
                str(render/'device/gpu_memory'): f'held_limit {60*g}\nuser_committed {4*g}\n'.encode(),
                root+'/parent/client/memory.max': b'max', root+'/parent/client/memory.high': b'max',
                root+'/parent/memory.max': str(80*g).encode(), root+'/parent/memory.high': str(70*g).encode(),
                root+'/parent/memory.current': str(10*g).encode()}
        with patch.object(probe, 'read', lambda p: meta[str(p)]), patch.object(probe, 'render', return_value=render):
            self.assertEqual(probe.memory(), (60*g, 56*g))
            with patch.dict(meta, {'/proc/self/cgroup': b'0::/a/../client\n'}):
                self.assertRaises(b.Mismatch, probe.memory)
            meta[str(render/'device/gpu_memory')] += b'held_limit 1024\n'
            self.assertRaises(b.Mismatch, probe.memory)

    def test_boundaries(self):
        g = probe.GIB
        def get(path):
            return {'thermal.json': json.dumps(thermal_state()).encode(), 'request': b'2100000',
                    'online': b'1', 'scaling_max_freq': b'1980000' if 'policy12' in path else b'1992000'
                    }[Path(path).name]
        with patch.object(probe, 'read', get), patch.object(probe.time, 'time', return_value=100):
            for ram, gpu, fit, ml, gg in [(64*g, 46*g, False, False, False), (64*g+1, 52*g, True, False, True),
                                           (70*g, 52*g+1, True, True, True)]:
                with patch.object(probe, 'memory', return_value=(ram, gpu)):
                    r = probe.snapshot()
                    self.assertTrue(r['stock_clocks'])
                    self.assertEqual((r['ram_gt_64g'], r['mlx_gpu_gt_52g'], r['gguf_gpu_gt_46g']), (fit, ml, gg))


if __name__ == '__main__':
    unittest.main()
