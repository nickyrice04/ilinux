#!/usr/bin/python3 -IB
"""Unit tests for the glfix tools (standard library only; no build, no device, no network).

Each check that could pass vacuously has a paired negative case that must fail: routing with the installed
libgallium, the soname-mixed case, a second differing library, an RPATH, an untagged libgallium, an identical
libgallium, a GPU launch without a slot, a shim launch that would see a device node.
    python3 -IB tests/test_glfix.py
"""
import json
import os
import signal
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import common as C  # noqa: E402
import inventory as I  # noqa: E402
import launch as L  # noqa: E402
import route as R  # noqa: E402
import runner as RU  # noqa: E402

GAL = 'usr/lib/libgallium-26.3.0-devel.so'
FILES = {GAL: dict(sha256='a' * 64, size=1, exec=True, elf=dict(soname=['libgallium-26.3.0-devel.so'], needed=[],
                                                                  rpath=[], runpath=[], build_id='1', comment=['GCC'],
                                                                  tag=True)),
         'usr/lib/libEGL_mesa.so.0': dict(link='libEGL_mesa.so.0.0.0'),
         'usr/lib/libEGL_mesa.so.0.0.0': dict(sha256='b' * 64, size=1, exec=True,
                                              elf=dict(soname=['libEGL_mesa.so.0'], needed=['libgallium-26.3.0-devel.so'],
                                                       rpath=[], runpath=[], build_id='2', comment=['GCC'], tag=False)),
         'usr/lib/libgbm.so.1': dict(link='libgbm.so.1.0.0'),
         'usr/lib/libgbm.so.1.0.0': dict(sha256='c' * 64, size=1, exec=True),
         'usr/lib/libasahi_noop_drm_shim.so': dict(sha256='d' * 64, size=1, exec=True)}


def inv(variant, files=None):
    return dict(variant=variant, files=json.loads(json.dumps(files or FILES)))


def private(v):
    return [f'/opt/glfix/{v}/usr/lib/libEGL_mesa.so.0', f'/opt/glfix/{v}/usr/lib/libgallium-26.3.0-devel.so',
            f'/opt/glfix/{v}/usr/lib/libgbm.so.1', '/usr/lib/libEGL.so.1', '/usr/lib/libGLdispatch.so.0']


class Routing(unittest.TestCase):
    def test_private_ok(self):
        self.assertEqual(R.check_process(private('cand'), 'cand', inv('cand'), True, False), [])

    def test_installed_gallium_rejected(self):
        paths = ['/usr/lib/libEGL_mesa.so.0', '/usr/lib/libgallium-26.3.0-devel.so', '/usr/lib/libEGL.so.1']
        pr = R.check_process(paths, 'cand', inv('cand'), True, False)
        self.assertTrue(any('outside /opt/glfix/cand/' in p for p in pr), pr)

    def test_mixed_soname_rejected(self):
        paths = ['/opt/glfix/cand/usr/lib/libEGL_mesa.so.0', '/usr/lib/libgallium-26.3.0-devel.so']
        pr = R.check_process(paths, 'cand', inv('cand'), True, False)
        self.assertTrue(any('/usr/lib/libgallium' in p for p in pr), pr)
        self.assertTrue(any('libgallium not loaded from' in p for p in pr), pr)

    def test_other_variant_rejected(self):
        pr = R.check_process(private('stock'), 'cand', inv('cand'), True, False)
        self.assertTrue(pr)

    def test_not_in_inventory_rejected(self):
        paths = private('cand') + ['/opt/glfix/cand/usr/lib/dri/extra_dri.so']
        self.assertTrue(R.check_process(paths, 'cand', inv('cand'), True, False))

    def test_shim_required(self):
        self.assertTrue(R.check_process(private('cand'), 'cand', inv('cand'), True, True))
        ok = private('cand') + ['/opt/glfix/cand/usr/lib/libasahi_noop_drm_shim.so']
        self.assertEqual(R.check_process(ok, 'cand', inv('cand'), True, True), [])

    def test_parse_ld_and_check_run(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / 'ld').mkdir()
            text = ''.join(f'     42:\tcalling init: {p}\n' for p in private('cand'))
            text += '     42:\t  trying file=/usr/lib/libgallium-26.3.0-devel.so\n'   # tried, not loaded
            (Path(t) / 'ld/ld.42').write_text(text)
            (Path(t) / 'ld/ld.7').write_text('      7:\tcalling init: /usr/lib/libc.so.6\n')
            rep = R.check_run(t, 'cand', inv('cand'))
            self.assertTrue(rep['ok'], rep)
            (Path(t) / 'ld/ld.43').write_text('     43:\tcalling init: /usr/lib/libgallium-26.3.0-devel.so\n')
            self.assertFalse(R.check_run(t, 'cand', inv('cand'))['ok'])

    def test_empty_run_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / 'ld').mkdir()
            self.assertFalse(R.check_run(t, 'cand', inv('cand'))['ok'])

    def test_maps(self):
        maps = ('ffff0000-ffff1000 r-xp 00000000 00:2a 123 /opt/glfix/cand/usr/lib/libgallium-26.3.0-devel.so\n'
                'ffff2000-ffff3000 r-xp 00000000 00:2a 124 /usr/lib/libgallium-26.3.0-devel.so\n')
        self.assertEqual(len(R.mesa_objects(R.parse_maps(maps))), 2)


class Inventory(unittest.TestCase):
    def pair(self):
        a, b = inv('stock'), inv('cand')
        b['files'][GAL]['sha256'] = 'e' * 64
        b['files'][GAL]['elf']['build_id'] = '9'
        return a, b

    def test_identical_control_ok(self):
        ok, rep = I.diff(*self.pair())
        self.assertTrue(ok, rep)

    def test_identical_gallium_fails(self):
        ok, rep = I.diff(inv('stock'), inv('cand'))
        self.assertFalse(ok)

    def test_second_difference_fails(self):
        a, b = self.pair()
        b['files']['usr/lib/libgbm.so.1.0.0']['sha256'] = 'f' * 64
        self.assertFalse(I.diff(a, b)[0])

    def test_rpath_fails(self):
        a, b = self.pair()
        b['files'][GAL]['elf']['runpath'] = ['/usr/lib']
        self.assertFalse(I.diff(a, b)[0])

    def test_tag_required(self):
        a, b = self.pair()
        a['files'][GAL]['elf']['tag'] = False
        b['files'][GAL]['elf']['tag'] = False
        self.assertFalse(I.diff(a, b)[0])

    def test_file_list_differs(self):
        a, b = self.pair()
        b['files']['usr/lib/dri/x_dri.so'] = dict(sha256='0' * 64, size=1, exec=True)
        self.assertFalse(I.diff(a, b)[0])


class Windows(unittest.TestCase):
    def with_windows(self, w, now):
        import datetime as dt
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'w.json'
            p.write_text(json.dumps(w))
            with mock.patch.object(C, 'WINDOWS', p):
                n = dt.datetime.fromisoformat(now)
                return C.window_kind(n), C.blocked_now(n), C.light_ok(n), C.gpu_slot_now(n)

    W = {'blocked': [['2026-12-21T00:00:00', '2026-12-21T14:07:00', 'b']],
         'light': [['2026-12-21T14:07:00', '2026-12-21T14:22:00', 'l']],
         'slots': [['2026-12-21T14:22:00', '2026-12-21T14:58:00', 's']], 'gpu_slots': []}

    def test_kinds(self):
        k, b, l, g = self.with_windows(self.W, '2026-12-21T14:00:00')
        self.assertEqual((k[0], b[0], l[0], g[0]), ('blocked', True, False, False))
        k, b, l, g = self.with_windows(self.W, '2026-12-21T14:10:00')
        self.assertEqual((k[0], b[0], l[0], g[0]), ('light', True, True, False))
        k, b, l, g = self.with_windows(self.W, '2026-12-21T14:30:00')
        self.assertEqual((k[0], b[0], l[0], g[0]), ('slot', False, True, False))
        k, b, l, g = self.with_windows(self.W, '2026-12-21T15:00:00')
        self.assertEqual((k[0], b[0], l[0], g[0]), ('none', True, False, False))

    def test_missing_file_blocks(self):
        with mock.patch.object(C, 'WINDOWS', Path('/nonexistent/w.json')):
            self.assertTrue(C.blocked_now()[0])
            self.assertFalse(C.light_ok()[0])
            self.assertFalse(C.gpu_slot_now()[0])


class Guard(unittest.TestCase):
    def s(self, C_=50.0, ac=1, avail=60000):
        return {'t': time.monotonic(), 'C': C_, 'ac': ac, 'W': 10.0, 'avail_mib': avail}

    def test_pause_reasons(self):
        self.assertEqual(C.pause_reason(self.s(), '', 'build'), '')
        self.assertEqual(C.pause_reason(self.s(ac=0), '', 'build'), 'not on AC')
        self.assertEqual(C.pause_reason(self.s(C_=None), '', 'build'), 'die temperature unreadable')
        self.assertEqual(C.pause_reason(self.s(C_=80.0), '', 'build'), 'hot')
        self.assertEqual(C.pause_reason(self.s(C_=75.0), 'hot', 'build'), 'hot')       # hysteresis to 70 C
        self.assertEqual(C.pause_reason(self.s(C_=69.0), 'hot', 'build'), '')
        self.assertEqual(C.pause_reason(self.s(avail=100), '', 'build'), 'memory')
        self.assertEqual(C.pause_reason(self.s(C_=75.0), '', 'gpu'), 'hot')

    def test_guard_pauses_then_resumes(self):
        seq = iter([self.s()] * 2 + [self.s(C_=85.0)] * 4 + [self.s(C_=60.0)] * 1000)
        with tempfile.TemporaryDirectory() as t:
            rec = C.guarded(['/usr/bin/sleep', '0.3'], Path(t) / 'log', Path(t) / 'sens', 30,
                            sense_fn=lambda: next(seq), blocked_fn=lambda: (False, ''), sleep=0.1)
            self.assertEqual(rec['rc'], 0)
            self.assertGreater(rec['paused_s'], 0.2)
            rows = [json.loads(l) for l in (Path(t) / 'sens').read_text().splitlines()]
            self.assertTrue(any(r['paused'] for r in rows))

    def test_gpu_mode_stops(self):
        seq = iter([self.s()] * 2 + [self.s(C_=76.0)] * 1000)
        with tempfile.TemporaryDirectory() as t:
            rec = C.guarded(['/usr/bin/sleep', '30'], Path(t) / 'log', Path(t) / 'sens', 60, mode='gpu',
                            sense_fn=lambda: next(seq), blocked_fn=lambda: (False, ''), sleep=0.1)
            self.assertEqual(rec['stop'], 'hot')
            self.assertEqual(rec['rc'], -signal.SIGTERM)

    def test_blocked_window_never_starts(self):
        with tempfile.TemporaryDirectory() as t:
            rec = C.guarded(['/usr/bin/sleep', '5'], Path(t) / 'log', Path(t) / 'sens', 1,
                            sense_fn=lambda: self.s(), blocked_fn=lambda: (True, 'x'), sleep=0.1,
                            deadline=time.time() + 0.5)
            self.assertEqual((rec['rc'], rec['stop']), (None, 'not started: window: x'))


class Launch(unittest.TestCase):
    def cmd(self, variant, mode, mixed=False):
        with tempfile.TemporaryDirectory() as t:
            return L.command(variant, mode, Path(t), ['/x'], mixed=mixed)

    def env(self, cmd):
        out, i = {}, 0
        while i < len(cmd):
            if cmd[i] == '--setenv':
                out[cmd[i + 1]] = cmd[i + 2]
                i += 3
            else:
                i += 1
        return out

    def test_shim_has_no_device(self):
        c = self.cmd('cand', 'shim')
        self.assertNotIn('/dev/dri/renderD128', c)
        self.assertNotIn('--dev-bind', c)
        self.assertIn('--unshare-all', c)
        e = self.env(c)
        self.assertEqual(e['LD_PRELOAD'], '/opt/glfix/cand/usr/lib/libasahi_noop_drm_shim.so')
        self.assertEqual(e['LD_LIBRARY_PATH'], '/opt/glfix/cand/usr/lib')
        self.assertEqual(e['ASAHI_SHIM_CHIP'], 'g17s-kernel')

    def test_probe_variants(self):
        e = self.env(self.cmd('stock', 'probe'))
        self.assertNotIn('LD_PRELOAD', e)
        self.assertTrue(e['__EGL_VENDOR_LIBRARY_FILENAMES'].endswith('_stock.json'))
        e = self.env(self.cmd('system', 'probe'))
        self.assertNotIn('__EGL_VENDOR_LIBRARY_FILENAMES', e)
        self.assertNotIn('LD_LIBRARY_PATH', e)
        e = self.env(self.cmd('cand', 'probe', mixed=True))
        self.assertIn('__EGL_VENDOR_LIBRARY_FILENAMES', e)
        self.assertNotIn('LD_LIBRARY_PATH', e)

    def test_system_only_probe(self):
        with self.assertRaises(SystemExit):
            self.cmd('system', 'shim')

    def test_gpu_needs_slot(self):
        with mock.patch.object(C, 'gpu_slot_now', return_value=(False, 'none')):
            with self.assertRaises(SystemExit):
                L.gpu_gate()

    def test_gpu_command_binds_only_render_node(self):
        c = self.cmd('cand', 'gpu')
        i = c.index('--dev-bind')
        self.assertEqual(c[i + 1:i + 3], ['/dev/dri/renderD128', '/dev/dri/renderD128'])
        self.assertEqual(c.count('--dev-bind'), 1)

    def test_env_override_refused(self):
        with self.assertRaises(SystemExit):
            L.environment('cand', 'shim', extra={'LD_PRELOAD': '/evil.so'})

    def test_vendor_json(self):
        self.assertEqual(L.vendor_json('cand')['ICD']['library_path'], '/opt/glfix/cand/usr/lib/libEGL_mesa.so.0')


class Refusals(unittest.TestCase):
    """Outside a window nothing may start (refused before anything is written)."""

    def test_launch_refuses_before_starting(self):
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(C, 'light_ok', return_value=(False, 'blocked')), \
                mock.patch.object(C, 'guarded', side_effect=AssertionError('started')):
            for mode in ('probe', 'shim'):
                with self.assertRaises(SystemExit):
                    L.launch('system', mode, ['/bin/true'], run=Path(t) / mode)
                self.assertFalse((Path(t) / mode).exists())

    def test_gpu_launch_refuses_without_slot(self):
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(C, 'light_ok', return_value=(True, 'slot')), \
                mock.patch.object(C, 'gpu_slot_now', return_value=(False, 'none')), \
                mock.patch.object(C, 'guarded', side_effect=AssertionError('started')):
            with self.assertRaises(SystemExit):
                L.launch('cand', 'gpu', ['/bin/true'], run=Path(t) / 'g')

    def test_build_refuses_before_checks(self):
        import build as B
        with mock.patch.object(C, 'blocked_now', return_value=(True, 'blocked')), \
                mock.patch.object(B, 'check_env', side_effect=AssertionError('checked')), \
                mock.patch.object(C, 'light_ok', return_value=(False, 'blocked')):
            for cmd in ('all', 'tools', 'stock', 'cand', 'preflight'):
                with self.assertRaises(SystemExit):
                    B.main([cmd])

    def test_dump_is_durable_and_atomic(self):
        with tempfile.TemporaryDirectory() as t:
            C.dump(Path(t) / 'r.json', {'a': 1})
            self.assertEqual(json.loads((Path(t) / 'r.json').read_text()), {'a': 1})
            self.assertFalse((Path(t) / 'r.json.part').exists())


class Runner(unittest.TestCase):
    def rec(self, **kw):
        r = dict(run='r', mode='gpu', stop=None, kernel_new=[], routing={'ok': True, 'problems': {}},
                 inventory_after='verified')
        r.update(kw)
        return r

    def test_after_launch(self):
        self.assertTrue(RU.after_launch(self.rec()))
        for bad in (dict(kernel_new=['aurora 2302600000.gpu: fault']), dict(stop='hot'),
                    dict(routing={'ok': False, 'problems': {'x': ['y']}}), dict(inventory_after=['hash changed'])):
            with self.assertRaises(SystemExit):
                RU.after_launch(self.rec(**bad))
        self.assertTrue(RU.after_launch(self.rec(kernel_new=['usb 1-1: new device'])))

    def test_compare(self):
        a = {'copies': {'status': 'fail', 'sha256': '1', 'clear_buffer_bad_words': 128},
             'blend': {'status': 'pass', 'sha256': 'x'}, 'mrt': {'status': 'pass', 'sha256': 'y'}}
        b = {'copies': {'status': 'pass', 'sha256': '2', 'clear_buffer_bad_words': 0},
             'blend': {'status': 'pass', 'sha256': 'x'}, 'mrt': {'status': 'pass', 'sha256': 'z'}}
        rows, unexpected = RU.compare_glmatrix(a, b)
        self.assertEqual(unexpected, ['mrt'])
        self.assertEqual(rows['copies']['clear_buffer_bad_words'], [128, 0])
        rows, unexpected = RU.compare_glmatrix(a, b, noise={'mrt'})
        self.assertEqual(unexpected, [])

    def test_noise(self):
        self.assertEqual(RU.noise_scenes({'a': {'status': 'pass', 'sha256': '1'}},
                                         {'a': {'status': 'pass', 'sha256': '2'}}), {'a'})

    def test_diag_attribution(self):
        out = ('glmatrix: begin blend\nglmatrix: begin copies\n'
               'MESA: error: asahi: precompiled compute program has no proven native descriptor encoding on G17C\n'
               'MESA: error: asahi: dropping work: batch 1 used state with no proven native encoding on G17C\n')
        d = RU.per_scene_diag(out)
        self.assertEqual(d['copies']['no-proven-encoding'], 1)
        self.assertEqual(d['copies']['dropping-batch'], 1)
        self.assertNotIn('blend', d)

    def test_piglit_result(self):
        out = 'x\nPIGLIT: {"subtest": {"GL_R8" : "pass"}}\nPIGLIT: {"result": "fail" }\n'
        self.assertEqual(RU.piglit_result(out), ('fail', {'GL_R8': 'pass'}))
        self.assertEqual(RU.piglit_result('crashed\n'), (None, {}))


class Pins(unittest.TestCase):
    def test_patch_pins(self):
        import src as S
        for name, want in S.PINS.items():
            self.assertEqual(C.sha(C.PATCH_DIR / name), want)
        self.assertEqual(len(S.PATCHED), 2)

    def test_glmatrix_pin(self):
        self.assertEqual(C.sha(C.GLMATRIX), C.GLMATRIX_SHA)


if __name__ == '__main__':
    unittest.main(verbosity=1)
