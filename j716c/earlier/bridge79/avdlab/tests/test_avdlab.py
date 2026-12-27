"""Offline tests for the AVD userspace candidate. Opens no device, needs no root, writes only to small
temporary directories.

Run:  cd summit/bridge79/avdlab && nice -n 19 taskset -c 17 prlimit --as=2147483648 \
          python3 -IB -m unittest discover -s tests

By default no media tool runs: the process caps are tested with tiny Python children, the planners and
evaluators with fakes. The tests that start real tools (bubblewrap + FFmpeg decodes, gpgv) run only with
AVDLAB_REAL_TOOLS=1, inside a granted slot.
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess as sp
import sys
import tarfile
import tempfile
import time
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from lab import elf, frames, limits, pins as pinmod, players, routes, trial, vectors  # noqa: E402
import avd  # noqa: E402

REAL_TOOLS = os.environ.get('AVDLAB_REAL_TOOLS') == '1'


def tmpdir(test):
    path = tempfile.mkdtemp(prefix='b79avd-test-')
    os.chmod(path, 0o700)

    def cleanup():
        for p in sorted(Path(path).rglob('*'), reverse=True):
            if not p.is_symlink():
                os.chmod(p, 0o700)
        shutil.rmtree(path)
    test.addCleanup(cleanup)
    return Path(path)


def make_elf(needed=('libva.so.2', 'libdrm.so.2'), soname='v4l2_request_drv_video.so', runpath=None,
             funcs=('__vaDriverInit_1_24',), undefined=('vaMessage',)):
    """A minimal little-endian ELF64 aarch64 shared object with .dynamic, .dynstr and .dynsym."""
    strs = bytearray(b'\0')

    def s(text):
        off = len(strs)
        strs.extend(text.encode() + b'\0')
        return off
    dyn = [(1, s(n)) for n in needed] + ([(14, s(soname))] if soname else []) + \
          ([(29, s(runpath))] if runpath else []) + [(0, 0)]
    syms = [(0, 0, 0)] + [(s(f), 0x12, 9) for f in funcs] + [(s(u), 0x12, 0) for u in undefined]
    dynsym = b''.join(struct.pack('<IBBHQQ', n, info, 0, shndx, 0, 0) for n, info, shndx in syms)
    dynamic = b''.join(struct.pack('<qQ', t, v) for t, v in dyn)
    shstr = b'\0.dynstr\0.dynsym\0.dynamic\0.shstrtab\0'
    body = bytes(strs) + dynsym + dynamic + shstr
    o_str = 64
    o_sym = o_str + len(strs)
    o_dyn = o_sym + len(dynsym)
    o_shs = o_dyn + len(dynamic)
    shoff = 64 + len(body)
    sh = [struct.pack('<IIQQQQIIQQ', 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
          struct.pack('<IIQQQQIIQQ', 1, 3, 0, 0, o_str, len(strs), 0, 0, 1, 0),
          struct.pack('<IIQQQQIIQQ', 9, 11, 0, 0, o_sym, len(dynsym), 1, 1, 8, 24),
          struct.pack('<IIQQQQIIQQ', 17, 6, 0, 0, o_dyn, len(dynamic), 1, 0, 8, 16),
          struct.pack('<IIQQQQIIQQ', 26, 3, 0, 0, o_shs, len(shstr), 0, 0, 1, 0)]
    head = b'\x7fELF' + bytes([2, 1, 1, 0]) + bytes(8) + struct.pack(
        '<HHIQQQIHHHHHH', 3, 183, 1, 0, 0, shoff, 0, 64, 56, 0, 64, len(sh), 4)
    return head + body + b''.join(sh)


class Elf(unittest.TestCase):
    def test_synthetic_driver(self):
        facts = elf.info(make_elf(runpath='/opt/x', funcs=('__vaDriverInit_1_24', 'helper')))
        self.assertEqual(facts['machine'], 'aarch64')
        self.assertEqual(facts['type'], 'shared')
        self.assertEqual(facts['needed'], ['libva.so.2', 'libdrm.so.2'])
        self.assertEqual(facts['soname'], 'v4l2_request_drv_video.so')
        self.assertEqual(facts['runpath'], '/opt/x')
        self.assertEqual(facts['exports'], ['__vaDriverInit_1_24', 'helper'])   # undefined vaMessage excluded

    def test_va_versions_and_compatibility(self):
        self.assertEqual(elf.va_init_versions(['__vaDriverInit_1_24', '__vaDriverInit_1_x', 'other']), [(1, 24)])
        blob = make_elf()
        self.assertTrue(pinmod.driver_facts(blob, 24)['libva_compatible'])
        self.assertFalse(pinmod.driver_facts(blob, 22)['libva_compatible'])
        self.assertFalse(pinmod.driver_facts(make_elf(funcs=('x',)), 24)['libva_compatible'])

    def test_rejects_non_elf(self):
        for blob in (b'not an elf' * 10, b'\x7fELF\x01\x01' + bytes(80)):
            with self.assertRaises(ValueError):
                elf.info(blob)

    def test_real_library_parses_without_loading(self):
        lib = next(iter(sorted(Path('/usr/lib').glob('libva.so.2*'))), None)
        if lib is None:
            self.skipTest('libva not present')
        facts = elf.info(lib.read_bytes())
        self.assertIn('vaInitialize', facts['exports'])
        self.assertEqual(pinmod.installed_va_minor() is None, not Path('/usr/include/va/va_version.h').exists())


GOOD_FPR = 'A33623FB30665BEFAA0FFB6DE35EC749219B20F7'


class FakeGpgv:
    def __init__(self, fpr=GOOD_FPR, rc=0):
        self.fpr, self.rc, self.calls = fpr, rc, []

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        out = f'[GNUPG:] GOODSIG X\n[GNUPG:] VALIDSIG {self.fpr} 2026-12-21 0 4 0 1 10 00 {self.fpr}\n'
        return sp.CompletedProcess(argv, self.rc, out if self.rc == 0 else '', '')


class Pins(unittest.TestCase):
    def setUp(self):
        self.dir = tmpdir(self)
        self.driver = make_elf()
        self.pkg = self.dir / 'pkg.tar.xz'
        with tarfile.open(self.pkg, 'w:xz') as t:
            for name, data in (('.PKGINFO', b'pkgname = libva-v4l2-request-avd\n'),
                               (pinmod.DRIVER_MEMBER, self.driver),
                               ('etc/profile.d/aurora-vaapi.sh', b'export GST_VA_ALL_DRIVERS=1\n')):
                info = tarfile.TarInfo(name)
                info.size, info.mode = len(data), 0o755
                t.addfile(info, io.BytesIO(data))
            link = tarfile.TarInfo('usr/lib/dri/aurora_drv_video.so')
            link.type, link.linkname = tarfile.SYMTYPE, 'v4l2_request_drv_video.so'
            t.addfile(link)
        self.sig = self.dir / 'pkg.tar.xz.sig'
        self.sig.write_bytes(b'sig')
        self.keyring = self.dir / 'key.gpg'
        self.keyring.write_bytes(b'keyring')
        self.pins = {'package': {'sha256': pinmod.sha256_file(self.pkg), 'size': self.pkg.stat().st_size},
                     'keyring': {'sha256': pinmod.sha256_file(self.keyring), 'fingerprint': GOOD_FPR},
                     'driver': {'sha256': hashlib.sha256(self.driver).hexdigest()}}
        self.base = self.dir / 'private'

    def rows(self, runner=None, pkg=None):
        return {r['check']: r['ok'] for r in pinmod.verify_package(self.pins, pkg or self.pkg, self.sig, self.keyring,
                                                                   runner or FakeGpgv())}

    def test_verify_all_good(self):
        runner = FakeGpgv()
        self.assertTrue(all(self.rows(runner).values()))
        argv, kw = runner.calls[0]
        self.assertEqual(argv[:3], ['/usr/bin/gpgv', '--status-fd', '1'])
        self.assertEqual(kw['env']['GNUPGHOME'], '/nonexistent')

    def test_tampered_package(self):
        bad = self.dir / 'bad.tar.xz'
        data = bytearray(self.pkg.read_bytes())
        data[-1] ^= 1
        bad.write_bytes(bytes(data))
        rows = self.rows(pkg=bad)
        self.assertFalse(rows['package-sha256'])
        self.assertFalse(rows['driver-sha256'])

    def test_signature_failures(self):
        self.assertFalse(self.rows(FakeGpgv(fpr='0' * 40))['signature'])
        self.assertFalse(self.rows(FakeGpgv(rc=1))['signature'])
        self.keyring.write_bytes(b'other keyring')
        self.assertFalse(self.rows()['keyring-sha256'])

    def test_driver_pin_mismatch(self):
        self.pins['driver']['sha256'] = '0' * 64
        self.assertFalse(self.rows()['driver-sha256'])

    def test_stage_private_and_idempotent(self):
        target = pinmod.stage(self.pins, self.pkg, self.sig, self.keyring, base=self.base, runner=FakeGpgv())
        self.assertEqual(target.name, 'v4l2_request_drv_video.so')
        self.assertEqual(sorted(p.name for p in target.parent.iterdir()), [target.name])   # aliases not staged
        st = os.lstat(target)
        self.assertEqual(stat.S_IMODE(st.st_mode), 0o500)
        self.assertEqual(st.st_nlink, 1)
        for d in (self.base, target.parent, target.parent.parent):
            self.assertEqual(stat.S_IMODE(os.lstat(d).st_mode), 0o700)
        self.assertEqual(pinmod.check_staged(self.pins, self.base), (True, str(target)))
        self.assertEqual(pinmod.stage(self.pins, self.pkg, self.sig, self.keyring, base=self.base,
                                      runner=FakeGpgv()), target)

    def test_stage_refuses_unverified(self):
        with self.assertRaises(pinmod.PinError):
            pinmod.stage(self.pins, self.pkg, self.sig, self.keyring, base=self.base, runner=FakeGpgv(rc=2))
        self.assertFalse(self.base.exists())

    def test_check_staged_detects_tampering(self):
        target = pinmod.stage(self.pins, self.pkg, self.sig, self.keyring, base=self.base, runner=FakeGpgv())
        os.chmod(target, 0o700)
        self.assertFalse(pinmod.check_staged(self.pins, self.base)[0])        # writable copy
        target.write_bytes(b'evil')
        os.chmod(target, 0o500)
        self.assertFalse(pinmod.check_staged(self.pins, self.base)[0])        # digest
        with self.assertRaises(pinmod.PinError):
            pinmod.stage(self.pins, self.pkg, self.sig, self.keyring, base=self.base, runner=FakeGpgv())

    def test_check_staged_refuses_shared_dir_and_links(self):
        target = pinmod.stage(self.pins, self.pkg, self.sig, self.keyring, base=self.base, runner=FakeGpgv())
        os.chmod(target.parent, 0o750)
        self.assertFalse(pinmod.check_staged(self.pins, self.base)[0])
        os.chmod(target.parent, 0o700)
        os.link(target, self.dir / 'second-name')
        self.assertFalse(pinmod.check_staged(self.pins, self.base)[0])        # nlink 2
        self.assertEqual(pinmod.check_staged(self.pins, self.dir / 'none'), (False, 'driver not staged'))

    def test_summary_lists_what_is_not_staged(self):
        files, meta = pinmod.summary(self.pkg)
        self.assertIn('etc/profile.d/aurora-vaapi.sh', files)
        self.assertEqual(files['usr/lib/dri/aurora_drv_video.so']['type'], 'symlink')
        self.assertEqual(list(meta), ['.PKGINFO'])
        self.assertIn('libva-v4l2-request-avd', pinmod.text_member(self.pkg, '.PKGINFO'))

    def test_draft_pins_needs_both_facts(self):
        digest = pinmod.sha256_file(self.pkg)
        pins = avd.draft_pins(self.pkg, self.sig, self.keyring, digest, GOOD_FPR, FakeGpgv())
        self.assertEqual(pins['driver']['sha256'], self.pins['driver']['sha256'])
        self.assertEqual(pins['package']['name'], 'libva-v4l2-request-avd')
        self.assertIn('etc/profile.d/aurora-vaapi.sh', pins['not_staged'])
        self.assertTrue(all(r['ok'] for r in pinmod.verify_package(pins, self.pkg, self.sig, self.keyring,
                                                                   FakeGpgv())))
        with self.assertRaises(pinmod.PinError):
            avd.draft_pins(self.pkg, self.sig, self.keyring, '0' * 64, GOOD_FPR, FakeGpgv())
        with self.assertRaises(pinmod.PinError):
            avd.draft_pins(self.pkg, self.sig, self.keyring, digest, GOOD_FPR, FakeGpgv(fpr='1' * 40))

    def test_real_gpgv_rejects_garbage(self):
        if not (REAL_TOOLS and os.access('/usr/bin/gpgv', os.X_OK)):
            self.skipTest('real tools only with AVDLAB_REAL_TOOLS=1')
        self.assertIsNone(pinmod.gpgv(self.pkg, self.sig, self.keyring))


class Frames(unittest.TestCase):
    TEXT = ('#format: frame checksums\n#version: 2\n#tb 0: 1/30\n#stream#, dts, pts, duration, size, hash\n'
            '0,          0,          0,        1,    55296, aaa\n'
            '1,          0,          0,        1,     4096, zzz\n'
            '0,          1,          1,        1,    55296, bbb\n')

    def test_framemd5(self):
        self.assertEqual(frames.framemd5(self.TEXT), ['aaa', 'bbb'])
        self.assertEqual(frames.framemd5(''), [])

    def test_raw(self):
        size = frames.frame_bytes(256, 144)
        self.assertEqual(size, 55296)
        self.assertEqual(frames.frame_bytes(256, 144, 10), 110592)
        self.assertEqual(frames.frame_bytes(3, 3), 9 + 2 * 4)
        blob = bytes(size) + bytes([1]) * size
        self.assertEqual(frames.raw_md5(blob, size), [hashlib.md5(bytes(size)).hexdigest(),
                                                      hashlib.md5(bytes([1]) * size).hexdigest()])
        with self.assertRaises(ValueError):
            frames.raw_md5(blob[:-1], size)

    @staticmethod
    def draw(index):
        rgb = bytearray(frames.W * frames.H * 3)

        def put(x, y, c):
            o = (y * frames.W + x) * 3
            rgb[o:o + 3] = bytes(c)
        for k in range(8):
            put(32 * k + 16, 32, (0, 255, 0) if index >> k & 1 else (0, 0, 0))
        for i, x in enumerate((32, 96, 160, 224)):
            put(x, 112, frames.PATCHES[i])
        return bytes(rgb)

    def test_pattern(self):
        self.assertEqual(frames.pattern(self.draw(37)), (37, 0))
        good = frames.pattern_ok([self.draw(i) for i in range(4)])
        self.assertTrue(good['ok'])
        bad = frames.pattern_ok([self.draw(i) for i in (0, 2, 2)])
        self.assertEqual(bad['index_mismatches'], 1)      # frame 1 shows index 2
        self.assertFalse(bad['ok'])
        self.assertFalse(frames.pattern_ok([])['ok'])

    def test_compare(self):
        self.assertEqual(frames.compare(['a', 'b'], ['a', 'b'])['equal'], True)
        self.assertEqual(frames.compare(['a', 'x'], ['a', 'b'])['first_mismatch'], 1)
        self.assertEqual(frames.compare(['a'], ['a', 'b'])['first_mismatch'], 1)
        self.assertEqual(frames.compare([], ['a'])['first_mismatch'], 0)

    def test_classify(self):
        eq, ne = {'equal': True}, {'equal': False}
        self.assertEqual(frames.classify(eq, ran=True, hardware=True), 'hardware_pass')
        self.assertEqual(frames.classify(ne, ran=True, hardware=True), 'wrong_output')
        self.assertEqual(frames.classify(eq, ran=True, hardware=None), 'software_fallback')
        self.assertEqual(frames.classify(eq, ran=True, hardware=False), 'software_fallback')
        self.assertEqual(frames.classify(None, ran=False, hardware=True), 'untested')
        self.assertEqual(frames.classify(None, ran=False, hardware=False, rejected=True), 'expected_rejection')
        self.assertTrue(set(frames.OUTCOMES) >= {'hardware_pass', 'untested'})


def synthetic_root(test, *, board=b'apple,j716c\0apple,t6050\0apple,arm-platform\0', unlock=b'0\n', bound=True,
                   videos=(('video3', b'avd\n', 'media2'), ('video0', b'Apple Camera\n', 'media0'))):
    root = tmpdir(test)
    (root / 'proc/device-tree').mkdir(parents=True)
    (root / 'proc/device-tree/compatible').write_bytes(board)
    (root / 'sys/module/snd_soc_macaudio/parameters').mkdir(parents=True)
    (root / routes.UNLOCK.lstrip('/')).write_bytes(unlock)
    for video, name, media in videos:
        d = root / 'sys/class/video4linux' / video
        (d / 'device' / media).mkdir(parents=True)
        (d / 'name').write_bytes(name)
    dev = root / routes.AVD_DEVICE.lstrip('/')
    dev.mkdir(parents=True)
    if bound:
        (dev / 'driver').symlink_to('/nonexistent/apple-avd')
    return root


class Routes(unittest.TestCase):
    def test_eligible(self):
        cases = {('vp8', 8, '420', False, None, None): False, ('mpeg2', 8, '420', False, None, None): False,
                 ('hevc', 8, '422', False, None, None): False, ('hevc', 12, '420', False, None, None): False,
                 ('h264', 8, '420', True, None, None): False, ('vp9', 8, '420', False, 32, 32): False,
                 ('av1', 8, '420', False, 8, 8): False, ('av1', 8, '420', False, 16, 16): True,
                 ('av1', 10, '420', False, 3840, 2160): True, ('h264', 8, '420', False, None, None): True}
        for args, want in cases.items():
            self.assertEqual(routes.eligible(*args)[0], want, args)

    def test_driver_env_confines_scans(self):
        env = routes.driver_env('/x/dri', '/dev/media2')
        self.assertEqual(env['LIBVA_V4L2_REQUEST_MEDIA_PATH'], '/dev/media2')
        self.assertEqual((env['V4L2R_NO_ENCODE'], env['V4L2R_NO_CONVERT']), ('1', '1'))
        self.assertEqual((env['LIBVA_DRIVERS_PATH'], env['LIBVA_DRIVER_NAME']), ('/x/dri', 'v4l2_request'))

    def test_avd_nodes_by_name(self):
        root = synthetic_root(self)
        self.assertEqual(routes.avd_nodes(root), {'video': '/dev/video3', 'media': '/dev/media2', 'bound': True,
                                                  'ambiguous': False})
        two = synthetic_root(self, videos=(('video3', b'avd\n', 'media2'), ('video4', b'avd\n', 'media3')))
        self.assertIsNone(routes.avd_nodes(two)['video'])
        self.assertTrue(routes.avd_nodes(two)['ambiguous'])
        none = synthetic_root(self, bound=False, videos=())
        self.assertEqual(routes.avd_nodes(none)['video'], None)
        self.assertFalse(routes.avd_nodes(none)['bound'])

    def test_gate_refusals(self):
        pins = {'driver': {'sha256': 'ab' * 32}}
        other = synthetic_root(self, board=b'apple,j414s\0')
        self.assertEqual(routes.gate('vaapi', 'av1', root=other, release='7.3.0-1-79-ARCH', pins=pins)[1],
                         ['not a J716c on build 58 or 79'])
        self.assertFalse(routes.gate('vaapi', 'av1', root=synthetic_root(self), release='7.3.0-1-80-ARCH',
                                     pins=pins)[0])
        unlocked = synthetic_root(self, unlock=b'1\n')
        self.assertIn('speaker', routes.gate('vaapi', 'av1', root=unlocked, release='7.3.0-1-79-ARCH',
                                             pins=pins)[1][0])
        today = synthetic_root(self, bound=False, videos=())
        ok, why = routes.gate('vaapi', 'av1', root=today, release='7.3.0-1-58-ARCH', pins=pins,
                              private=tmpdir(self))
        self.assertFalse(ok)
        self.assertTrue(any('not bound' in w for w in why) and any('firmware' in w for w in why)
                        and any('driver' in w for w in why))


class RoutesQualified(unittest.TestCase):
    """A synthetic system where everything but the record holds, then records of each kind."""
    RELEASE = '7.3.0-1-79-ARCH'

    def setUp(self):
        self.root = synthetic_root(self)
        fw = self.root / 'usr/lib/firmware' / routes.FIRMWARE
        fw.parent.mkdir(parents=True)
        fw.write_bytes(b'firmware')
        mod = self.root / 'usr/lib/modules' / self.RELEASE / routes.AVD_MODULE
        mod.parent.mkdir(parents=True)
        mod.write_bytes(b'module')
        patcher = mock.patch.object(routes, 'FIRMWARE_SHA256', pinmod.sha256_file(fw))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.private = tmpdir(self) / 'private'
        self.driver = b'driver'
        self.pins = {'driver': {'sha256': hashlib.sha256(self.driver).hexdigest()}}
        d = pinmod.staged_dir(self.pins, self.private)
        d.mkdir(parents=True, mode=0o700)
        for p in (self.private, d.parent, d):
            os.chmod(p, 0o700)
        (d / 'v4l2_request_drv_video.so').write_bytes(self.driver)
        os.chmod(d / 'v4l2_request_drv_video.so', 0o500)
        self.records = tmpdir(self) / 'records'
        self.records.mkdir(mode=0o700)

    def gate(self, route='vaapi', codec='av1'):
        return routes.gate(route, codec, root=self.root, release=self.RELEASE, records=self.records,
                           pins=self.pins, private=self.private)

    def record(self, mode=0o600, **change):
        rec = {'schema': routes.SCHEMA, 'route': 'vaapi', 'codec': 'av1', 'release': self.RELEASE,
               'firmware_sha256': routes.FIRMWARE_SHA256,
               'module_sha256': routes.module_digest(self.RELEASE, self.root),
               'driver_sha256': self.pins['driver']['sha256'], 'clips': {'clip-av1.ivf': 'hardware_pass'},
               'slot': 'slot-20261222', 'depths': [8]}
        rec.update(change)
        path = routes.record_path('vaapi', 'av1', self.RELEASE, self.records)
        if path.exists():
            path.unlink()
        path.write_text(json.dumps(rec))
        os.chmod(path, mode)

    def test_needs_record(self):
        ok, why = self.gate()
        self.assertFalse(ok)
        self.assertEqual(why, [f'no qualification record for vaapi/av1 on {self.RELEASE}'])

    def test_admitted_with_record_and_plan(self):
        self.record()
        self.assertEqual(self.gate(), (True, ['vaapi admitted for av1']))
        ok, why = routes.gate('vaapi', 'av1', root=self.root, release=self.RELEASE, records=self.records,
                              pins=self.pins, private=self.private, bit_depth=10)
        self.assertEqual((ok, why), (False, ['record does not cover 10-bit av1']))   # no 10-bit clip in it
        out = routes.plan('ffmpeg', '/fix/clip-av1.ivf', 'av1', root=self.root, release=self.RELEASE,
                          records=self.records, pins=self.pins, private=self.private)
        self.assertEqual(out['route'], 'vaapi')
        self.assertIn('hwdownload,format=nv12,format=yuv420p', out['argv'])
        self.assertEqual(out['argv'][out['argv'].index('-hwaccel_output_format') + 1], 'vaapi')
        self.assertEqual(out['env']['LIBVA_V4L2_REQUEST_MEDIA_PATH'], '/dev/media2')
        self.assertEqual(out['devices'], ['/dev/video3', '/dev/media2', routes.RENDER])
        mpv = routes.plan('mpv', '/x.mkv', 'av1', root=self.root, release=self.RELEASE, records=self.records,
                          pins=self.pins, private=self.private)
        self.assertIn('--gpu-api=opengl', mpv['argv'])
        gst = routes.plan('gstreamer', '/x.ivf', 'av1', root=self.root, release=self.RELEASE,
                          records=self.records, pins=self.pins, private=self.private)
        self.assertEqual(gst['route'], 'software')       # no v4l2codecs record
        self.assertIsNone(gst['argv'])

    def test_bad_records(self):
        for change, mode in (({}, 0o644), ({'clips': {'clip-av1.ivf': 'wrong_output'}}, 0o600),
                             ({'clips': {}}, 0o600), ({'slot': ''}, 0o600), ({'driver_sha256': '0' * 64}, 0o600),
                             ({'module_sha256': None}, 0o600), ({'release': '7.3.0-1-58-ARCH'}, 0o600),
                             ({'depths': []}, 0o600), ({'depths': None}, 0o600)):
            self.record(mode, **change)
            self.assertFalse(self.gate()[0], change or mode)

    def test_unstaged_driver_blocks_vaapi_only(self):
        self.record()
        os.chmod(pinmod.staged_dir(self.pins, self.private), 0o755)
        ok, why = self.gate()
        self.assertFalse(ok)
        self.assertIn('private VA-API driver', why[0])

    def test_firmware_from_the_trial_word(self):
        self.record()
        moved = self.root / 'var/lib/eyelinux-avdlab/fw' / routes.FIRMWARE
        moved.parent.mkdir(parents=True)
        (self.root / 'usr/lib/firmware' / routes.FIRMWARE).rename(moved)
        self.assertIn('firmware', self.gate()[1][0])                       # not on the default search path
        (self.root / 'proc/cmdline').write_text('root=x firmware_class.path=/var/lib/eyelinux-avdlab/fw\n')
        self.assertTrue(self.gate()[0])
        paths = routes.firmware_paths(self.root, self.RELEASE)
        self.assertEqual(paths[0], moved)
        self.assertEqual(len(paths), 5)

    def test_software_fallback_for_formats_avd_lacks(self):
        self.record()
        out = routes.plan('mpv', '/x.mkv', 'vp8', root=self.root, release=self.RELEASE, records=self.records,
                          pins=self.pins, private=self.private)
        self.assertEqual(out['route'], 'software')
        self.assertIn('--hwdec=no', out['argv'])
        self.assertEqual(out['devices'], [])


class Commands(unittest.TestCase):
    SIZE = {'width': 256, 'height': 144, 'frames': 60}

    def test_mpv_and_ffmpeg_forms(self):
        a = routes.mpv_args('f.mkv', 'vaapi', display=False, frames=61)
        self.assertIn('--frames=61', a)
        self.assertIn('--hwdec=vaapi-copy', a)
        self.assertIn('--vaapi-device=' + routes.RENDER, a)
        self.assertEqual(a[-2:], ['--', 'f.mkv'])
        ten = routes.ffmpeg_decode_args('f.ivf', 'vaapi', 10)
        self.assertIn('hwdownload,format=p010le,format=yuv420p10le', ten)
        sw = routes.ffmpeg_decode_args('f.ivf', 'software', 10)
        self.assertEqual(sw[sw.index('-pix_fmt') + 1], 'yuv420p10le')
        self.assertNotIn('-hwaccel', sw)
        capped = routes.ffmpeg_decode_args('f.ivf', 'software', 8, max_frames=61)
        self.assertEqual(capped[capped.index('-frames:v') + 1], '61')
        g = routes.gst_decode_args('f.ivf', 'av1', '/work/o.yuv', 10, max_frames=61)
        self.assertIn('eos-after=61', g)
        self.assertIn('v4l2slav1dec', g)
        self.assertIn('dither=none', g)
        self.assertIn('video/x-raw,format=I420_10LE', g)

    def test_bwrap_exposes_only_named_nodes(self):
        for bad in ('/dev/dri/card0', '/dev/mem', '/dev/video', '/dev/video0/../sda', 'video0', '/dev/snd/pcmC0D0p'):
            with self.assertRaises(ValueError):
                routes.bwrap(['true'], [bad], '/tmp')
        cmd = routes.bwrap(['ffmpeg'], ['/dev/video3', '/dev/media2', '/dev/dri/renderD128'], '/w',
                           routes.driver_env('/p/dri', '/dev/media2'), ro=[('/fx', '/fix')])
        self.assertEqual(cmd[-2:], ['--', 'ffmpeg'])
        for flag in ('--unshare-all', '--clearenv', '--die-with-parent', '--new-session'):
            self.assertIn(flag, cmd)
        self.assertEqual(cmd[cmd.index('--tmpfs') - 2:cmd.index('--tmpfs') + 2],
                         ['--size', str(routes.SANDBOX_TMP_BYTES), '--tmpfs', '/tmp'])      # bounded sandbox /tmp
        binds = [cmd[i + 1] for i, x in enumerate(cmd) if x == '--dev-bind']
        self.assertEqual(binds, ['/dev/video3', '/dev/media2', '/dev/dri/renderD128'])
        ro = [(cmd[i + 1], cmd[i + 2]) for i, x in enumerate(cmd) if x == '--ro-bind']
        self.assertIn(('/p/dri', '/p/dri'), ro)
        self.assertIn(('/fx', '/fix'), ro)
        self.assertNotIn('/sys', [s for s, _ in ro])

    def test_slot_jobs_are_confined(self):
        nodes = {'video': '/dev/video3', 'media': '/dev/media2', 'bound': True}
        pins = {'driver': {'sha256': 'cd' * 32}}
        with mock.patch.object(avd, 'fixtures', return_value={
                'clip-av1.ivf': {'codec': 'av1', 'bit_depth': 8, 'gst': True, 'avd': True, **self.SIZE},
                'clip-h264.mp4': {'codec': 'h264', 'bit_depth': 8, 'gst': False, 'avd': True, **self.SIZE},
                'clip-vp8.ivf': {'codec': 'vp8', 'bit_depth': 8, 'gst': False, 'avd': False, **self.SIZE}}):
            jobs = avd.slot_jobs(nodes, pins)
        self.assertEqual([j['name'] for j in jobs], ['vaapi-clip-av1.ivf', 'mpv-clip-av1.ivf',
                                                     'v4l2codecs-clip-av1.ivf', 'vaapi-clip-h264.mp4',
                                                     'mpv-clip-h264.mp4'])
        mpv = jobs[1]['argv']
        self.assertEqual(mpv[:3], [routes.MPV, '--no-config', '--no-load-scripts'])
        self.assertIn('--hwdec=vaapi-copy', mpv)
        self.assertEqual(mpv[-2:], ['--', '/fix/clip-av1.ivf'])
        for j in jobs:
            routes.bwrap(j['argv'], j['devices'], '/w', j['env'], sysfs=j['sysfs'])   # validates devices
            self.assertEqual(j['frame_cap'], 61)
            self.assertTrue(0 < j['file_cap'] <= 64 << 20)
            argv = ' '.join(j['argv'])
            self.assertTrue('-frames:v 61' in argv or '--frames=61' in argv or 'eos-after=61' in argv, j['name'])
            if j['route'] == 'vaapi':
                self.assertEqual(j['env']['LIBVA_V4L2_REQUEST_MEDIA_PATH'], '/dev/media2')
                self.assertNotIn('/sys', j['devices'])
                self.assertFalse(j['sysfs'])


class Qualify(unittest.TestCase):
    REF = {'codec': 'av1', 'bit_depth': 8, 'framemd5': ['a', 'b']}

    def test_clip_outcomes(self):
        q = avd.qualify_clip
        self.assertEqual(q({'rc': 0, 'irq_before': 5, 'irq_after': 90}, ['a', 'b'], self.REF)['outcome'],
                         'hardware_pass')
        self.assertEqual(q({'rc': 0, 'irq_before': 5, 'irq_after': 5}, ['a', 'b'], self.REF)['outcome'],
                         'software_fallback')
        self.assertEqual(q({'rc': 0, 'irq_before': None, 'irq_after': None}, ['a', 'b'], self.REF)['outcome'],
                         'software_fallback')
        self.assertEqual(q({'rc': 0, 'irq_before': 5, 'irq_after': 9}, ['a', 'x'], self.REF)['outcome'],
                         'wrong_output')
        self.assertEqual(q({'rc': 0, 'irq_before': 5, 'irq_after': 9}, ['a'], self.REF)['first_mismatch'], 1)
        self.assertEqual(q({'rc': 1, 'irq_before': 5, 'irq_after': 9}, None, self.REF)['outcome'], 'untested')
        self.assertEqual(q({'rc': -9}, None, self.REF, expect_reject=True)['outcome'], 'expected_rejection')
        self.assertEqual(q({'rc': None}, None, self.REF)['outcome'], 'untested')

    def test_mpv_evidence(self):
        line = '[vd] Using hardware decoding (vaapi-copy).'
        self.assertTrue(avd.mpv_used_hardware({'rc': 0, 'irq_before': 1, 'irq_after': 9}, line)['used_hardware'])
        self.assertFalse(avd.mpv_used_hardware({'rc': 0, 'irq_before': 1, 'irq_after': 1}, line)['used_hardware'])
        self.assertFalse(avd.mpv_used_hardware({'rc': 0, 'irq_before': 1, 'irq_after': 9}, '')['used_hardware'])
        self.assertFalse(avd.mpv_used_hardware({'rc': 2, 'irq_before': 1, 'irq_after': 9}, line)['used_hardware'])

    def test_run_directory(self):
        run = tmpdir(self)
        refs = {'clips': {'clip-av1.ivf': self.REF, 'clip-vp9.ivf': {**self.REF, 'codec': 'vp9'}}}
        (run / 'vaapi-clip-av1.ivf.json').write_text(json.dumps({'rc': 0, 'irq_before': 1, 'irq_after': 61}))
        (run / 'vaapi-clip-av1.ivf.framemd5').write_text('0, 0, 0, 1, 55296, a\n0, 1, 1, 1, 55296, b\n')
        raw = bytes(frames.frame_bytes(frames.W, frames.H))
        (run / 'v4l2codecs-clip-av1.ivf.json').write_text(json.dumps({'rc': 0, 'irq_before': 1, 'irq_after': 3}))
        (run / 'v4l2codecs-clip-av1.ivf.yuv').write_bytes(raw * 2)
        res = avd.qualify_run(run, refs)
        self.assertEqual(res['vaapi']['av1']['clip-av1.ivf']['outcome'], 'hardware_pass')
        self.assertEqual(res['v4l2codecs']['av1']['clip-av1.ivf']['outcome'], 'wrong_output')
        self.assertNotIn('vp9', res.get('vaapi', {}))       # never ran: not reported as passing


class Trial(unittest.TestCase):
    LOADER = trial.KTRIAL / 'bundles/eye79/loaders/guarded.bin'

    def setUp(self):
        if not self.LOADER.exists():
            self.skipTest('eye79 bundle not present')

    def test_render_proves_the_loader(self):
        bc = trial.bootchain()
        before = (dict(bc.POLICIES), tuple(bc._SINGLE))
        out = trial.render(self.LOADER)
        self.assertEqual((dict(bc.POLICIES), tuple(bc._SINGLE)), before)      # patch stayed in the block
        self.assertNotIn(trial.POLICY, bc.POLICIES)
        checks = {c['check']: c['ok'] for c in out['checks']}
        self.assertTrue(all(checks.values()), out['checks'])
        self.assertIn('stock-ktrial-refuses', checks)
        self.assertEqual(out['bootargs'].count(trial.WORD), 1)
        self.assertEqual(out['bootargs'][-1], trial.WORD)
        for kept in ('panic=10', 'watchdog.open_timeout=900', 'systemd.crash_action=reboot',
                     'module_blacklist=apple_sep'):
            self.assertIn(kept, out['bootargs'])
        self.assertFalse(any(trial.PARTUUID.search(w) for w in out['bootargs']))
        self.assertEqual(json.loads(json.dumps(out)), out)

    def test_wrong_loader_refused(self):
        bc = trial.bootchain()
        plain = self.LOADER.with_name('plain.bin')
        if not plain.exists():
            self.skipTest('plain loader not present')
        with self.assertRaises(bc.Refused):
            trial.render(plain)


class Initramfs(unittest.TestCase):
    @staticmethod
    def newc(names):
        out = b''
        for name in [*names, 'TRAILER!!!']:
            data = b'x' * 5 if name != 'TRAILER!!!' else b''
            n = name.encode() + b'\0'
            head = b'070701' + b''.join(b'%08X' % v for v in (1, 0o100644, 0, 0, 1, 0, len(data), 0, 0, 0, 0,
                                                              len(n), 0))
            out += head + n
            out += bytes(-len(out) % 4) + data
            out += bytes(-len(out) % 4)
        return out

    def test_scan(self):
        import gzip
        d = tmpdir(self)
        clean = self.newc(['init', 'usr/lib/modules/7.3.0-1-79-ARCH/kernel/drivers/gpu/x.ko.zst'])
        dirty = self.newc(['usr/lib/modules/r/kernel/drivers/media/platform/apple/avd/apple-avd.ko.zst'])
        (d / 'a.gz').write_bytes(gzip.compress(clean))
        (d / 'b.cpio').write_bytes(self.newc(['kernel/x86/microcode/AuthenticAMD.bin']) + gzip.decompress(
            gzip.compress(dirty)))
        self.assertEqual(trial.cpio_names(clean), ['init', 'usr/lib/modules/7.3.0-1-79-ARCH/kernel/drivers/gpu/x.ko.zst'])
        self.assertTrue(trial.initramfs_avd(d / 'a.gz')['probe_needs_real_root'])
        out = trial.initramfs_avd(d / 'b.cpio')
        self.assertFalse(out['probe_needs_real_root'])
        self.assertEqual(out['members'], 2)


class VerifyBoot(unittest.TestCase):
    def root(self, cmdline, flag=True, fw=b'fw', bound=True):
        root = tmpdir(self)
        (root / 'proc/device-tree/chosen').mkdir(parents=True)
        (root / 'proc/cmdline').write_text(' '.join(cmdline) + '\n')
        if flag:
            (root / 'proc/device-tree/chosen/aurora,trial').write_bytes(b'aurora/eye79\0')
        if fw is not None:
            p = root / trial.FW_DIR.lstrip('/') / trial.FIRMWARE
            p.parent.mkdir(parents=True)
            p.write_bytes(fw)
        dev = root / 'sys/bus/platform/devices/2309080000.avd'
        dev.mkdir(parents=True)
        if bound:
            (dev / 'driver').symlink_to('/nonexistent')
        return root

    def run_as_root_owned(self, root, fw=b'fw'):
        real = os.lstat

        def lstat(p, *a, **k):
            st = real(p, *a, **k)
            return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, 0, 0, st.st_size,
                                   int(st.st_atime), int(st.st_mtime), int(st.st_ctime)))
        with mock.patch.object(trial.os, 'lstat', lstat), \
                mock.patch.object(trial, 'FIRMWARE_SHA256', hashlib.sha256(fw).hexdigest()):
            return trial.verify_boot(root)

    def test_states(self):
        good = ['root=PARTUUID=x', 'panic=10', trial.WORD]
        self.assertEqual(trial.verify_boot(self.root(['root=x', 'panic=0']))['state'], 'not-a-firmware-trial')
        self.assertEqual(self.run_as_root_owned(self.root(good))['state'], 'bound')
        self.assertEqual(self.run_as_root_owned(self.root(good, bound=False))['state'], 'firmware-trial-unbound')
        self.assertEqual(trial.verify_boot(self.root(good))['state'], 'setup-mismatch')     # not root-owned
        for bad in (self.root(good, flag=False), self.root(good, fw=b'other'), self.root(good, fw=None),
                    self.root(good + [trial.WORD]), self.root(good + ['firmware_class.path=/tmp'])):
            self.assertEqual(self.run_as_root_owned(bad)['state'], 'setup-mismatch')
        self.assertEqual(self.run_as_root_owned(self.root(['firmware_class.path=/tmp']))['state'], 'setup-mismatch')


def have(*tools):
    return all(os.access(t, os.X_OK) for t in tools)


@unittest.skipUnless(REAL_TOOLS and have('/usr/bin/bwrap', '/usr/bin/ffmpeg')
                     and (HERE / 'fixtures/FIXTURES.json').exists(),
                     'real decodes only with AVDLAB_REAL_TOOLS=1 (and bwrap, ffmpeg, fixtures)')
class SandboxDecode(unittest.TestCase):
    """Real decodes of the fixtures in bubblewrap with no devices at all."""

    def test_strict_vaapi_cannot_fall_back(self):
        work = tmpdir(self)
        empty = tmpdir(self) / 'dri'
        empty.mkdir(mode=0o700)
        argv = routes.ffmpeg_decode_args('/fix/clip-av1.ivf', 'vaapi')
        cmd = routes.bwrap(argv, [], work, routes.driver_env(str(empty), '/dev/media-none'), ro=[(avd.FIX, '/fix')])
        r = limits.run(cmd, limits.TINY)
        self.assertNotEqual(r.rc, 0)
        got = frames.framemd5(r.stdout.decode())
        self.assertEqual(got, [])
        meta = {'rc': r.rc, 'irq_before': None, 'irq_after': None}
        ref = json.loads(avd.REFS.read_text())['clips']['clip-av1.ivf'] if avd.REFS.exists() else self.REF
        self.assertNotEqual(avd.qualify_clip(meta, got or None, ref)['outcome'], 'hardware_pass')

    REF = {'codec': 'av1', 'bit_depth': 8, 'framemd5': ['x']}

    @unittest.skipUnless(avd.REFS.exists(), 'refs not built')
    def test_software_route_matches_refs(self):
        refs = json.loads(avd.REFS.read_text())['clips']
        work = tmpdir(self)
        for name in ('clip-av1.ivf', 'clip-hevc.hevc'):
            if name not in refs:
                continue
            spec = avd.fixtures()[name]
            argv = routes.ffmpeg_decode_args(f'/fix/{name}', 'software', spec['bit_depth'],
                                             max_frames=avd.frame_cap(spec))
            r = avd.sandboxed(argv, work, avd.md5_text_cap(avd.frame_cap(spec)))
            self.assertTrue(r.ok, r.stderr[-300:])
            self.assertTrue(frames.compare(frames.framemd5(r.stdout.decode()), refs[name]['framemd5'])['equal'])


class Fixtures(unittest.TestCase):
    @unittest.skipUnless((HERE / 'fixtures/FIXTURES.json').exists(), 'fixtures not copied')
    def test_digests(self):
        for name, spec in avd.fixtures().items():
            self.assertEqual(pinmod.sha256_file(HERE / 'fixtures' / name), spec['sha256'], name)
        sums = dict(line.split()[::-1] for line in (HERE / 'fixtures/SHA256SUMS').read_text().splitlines())
        web = HERE.parents[1] / 'webapps/fixtures/SHA256SUMS'
        if web.exists():
            for line in web.read_text().splitlines():
                digest, name = line.split()
                if name in sums:
                    self.assertEqual(sums[name], digest, f'{name} differs from webapps')

    @unittest.skipUnless(avd.REFS.exists(), 'refs not built')
    def test_refs_complete(self):
        refs = json.loads(avd.REFS.read_text())
        self.assertEqual(set(refs['clips']), set(avd.fixtures()))
        for name, row in refs['clips'].items():
            self.assertTrue(row['ok'], name)
            self.assertEqual(len(row['framemd5']), avd.fixtures()[name]['frames'])


# ---------------------------------------------------------------- caps (tiny Python children only)
PY = sys.executable
FAKE = limits.TINY.scaled(memory=512 << 20, cpu=5, wall=15.0, min_available=0)
CHILD_ENV = {'PATH': '/usr/bin', 'LC_ALL': 'C', 'MALLOC_ARENA_MAX': '2'}


def child(code, *args, lim=FAKE, **kw):
    """A tiny Python program under the caps: the only kind of process these tests start."""
    return limits.run([PY, '-IBS', '-c', code, *args], lim, env=CHILD_ENV, **kw)


def gone(pid, wait=3.0):
    end = time.monotonic() + wait
    while time.monotonic() < end:
        try:
            state = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[0]
        except (FileNotFoundError, ProcessLookupError):
            return True
        if state in ('Z', 'X'):
            return True
        time.sleep(0.05)
    return False


def fake_proc(test, available_kib=8 << 20):
    proc = tmpdir(test)
    (proc / 'meminfo').write_text(f'MemTotal: 999 kB\nMemAvailable: {available_kib} kB\n')
    return proc


class LimitsPlan(unittest.TestCase):
    def test_profiles_are_low_and_explicit(self):
        for name, lim in limits.PROFILES.items():
            self.assertLessEqual(lim.memory, 1536 << 20, name)
            self.assertLessEqual(lim.wall, 60, name)
            self.assertLessEqual(lim.cpu, 30, name)
            self.assertLessEqual(lim.new_tasks, 32, name)
            self.assertLessEqual(lim.stdout_bytes, 16 << 20, name)
            self.assertLessEqual(lim.file_bytes, 64 << 20, name)
            self.assertGreaterEqual(lim.min_available, 4 << 30, name)

    def test_rlimits(self):
        got = {res: (soft, hard) for res, soft, hard in limits.rlimits(limits.TINY, 1000)}
        self.assertEqual(got[limits.resource.RLIMIT_AS], (768 << 20, 768 << 20))
        self.assertEqual(got[limits.resource.RLIMIT_NPROC], (1024, 1024))
        self.assertEqual(got[limits.resource.RLIMIT_CORE], (0, 0))
        self.assertEqual(got[limits.resource.RLIMIT_FSIZE], (64 << 20, 64 << 20))

    def test_user_tasks_and_meminfo_from_a_fake_proc(self):
        proc = fake_proc(self, 1 << 20)
        for pid, tasks in (('12', 3), ('40', 1)):
            for t in range(tasks):
                (proc / pid / 'task' / str(t)).mkdir(parents=True)
        (proc / 'self').mkdir()
        self.assertEqual(limits.user_tasks(proc=proc), 4)
        self.assertEqual(limits.user_tasks(uid=os.getuid() + 1, proc=proc), 0)
        self.assertEqual(limits.mem_available(proc), 1 << 30)
        (proc / 'meminfo').write_text('MemTotal: 1 kB\n')
        with self.assertRaises(limits.CapError):
            limits.mem_available(proc)

    def test_low_host_memory_refuses_before_starting(self):
        proc = fake_proc(self, 1 << 20)                      # 1 GiB available, profiles need 4 GiB
        with self.assertRaises(limits.CapError):
            limits.run(['/nonexistent/never-started'], limits.TINY, proc=proc)

    def test_stdout_path_must_be_new(self):
        d = tmpdir(self)
        (d / 'exists').write_bytes(b'')
        (d / 'link').symlink_to(d / 'elsewhere')
        for name in ('exists', 'link'):
            with self.assertRaises(FileExistsError):
                limits.run(['/nonexistent/never-started'], FAKE, stdout_path=d / name)
        self.assertFalse((d / 'elsewhere').exists())


class LimitsRun(unittest.TestCase):
    def test_ok_and_capture(self):
        r = child('import sys; print("hi"); print("warn", file=sys.stderr)')
        self.assertTrue(r.ok, r)
        self.assertEqual(r.stdout, b'hi\n')
        self.assertIn('warn', r.stderr)

    def test_stdout_cap_kills(self):
        r = child('import sys\nfor _ in range(64): sys.stdout.buffer.write(bytes(65536))',
                  lim=FAKE.scaled(stdout_bytes=128 << 10))
        self.assertEqual(r.stopped, 'stdout-cap')
        self.assertFalse(r.ok)
        self.assertLessEqual(len(r.stdout), 128 << 10)

    def test_stderr_keeps_only_the_tail(self):
        r = child('import sys; sys.stderr.write("x" * 200000 + "END")')
        self.assertTrue(r.ok)
        self.assertLessEqual(len(r.stderr), FAKE.stderr_bytes)
        self.assertTrue(r.stderr.endswith('END'))

    def test_file_size_cap(self):
        d = tmpdir(self)
        code = ('import signal, sys\n'
                'if sys.argv[1] == "default": signal.signal(signal.SIGXFSZ, signal.SIG_DFL)\n'
                'with open(sys.argv[1], "wb") as f:\n'
                '    for _ in range(64): f.write(bytes(65536)); f.flush()\n')
        lim = FAKE.scaled(file_bytes=256 << 10)
        killed = child(code, 'default', lim=lim, cwd=d)          # what a C decoder sees: SIGXFSZ
        self.assertEqual(killed.stopped, 'file-size-cap')
        refused = child(code, 'ignored', lim=lim, cwd=d)         # Python ignores SIGXFSZ: EFBIG
        self.assertNotEqual(refused.rc, 0)
        for name in ('default', 'ignored'):
            self.assertLessEqual((d / name).stat().st_size, 256 << 10)

    def test_stdout_file_is_capped_too(self):
        d = tmpdir(self)
        r = child('import sys\nfor _ in range(32): sys.stdout.buffer.write(bytes(65536))',
                  lim=FAKE.scaled(file_bytes=256 << 10), stdout_path=d / 'out')
        self.assertFalse(r.ok)
        self.assertLessEqual((d / 'out').stat().st_size, 256 << 10)
        self.assertEqual(stat.S_IMODE((d / 'out').stat().st_mode), 0o600)

    def test_memory_cap_refuses_the_allocation(self):
        # 512 MiB asked under a 256 MiB address-space cap: refused, never touched.
        r = child('try:\n    b = bytearray(512 << 20)\nexcept MemoryError:\n    raise SystemExit(3)\n',
                  lim=FAKE.scaled(memory=256 << 20))
        self.assertEqual(r.rc, 3)

    def test_wall_deadline(self):
        r = child('import time; time.sleep(30)', lim=FAKE.scaled(wall=0.5))
        self.assertEqual(r.stopped, 'deadline')
        self.assertLess(r.seconds, 5)

    def test_cpu_cap(self):
        r = child('while True: pass', lim=FAKE.scaled(cpu=1, wall=20.0))
        if r.stopped == 'deadline':                     # nice 19 on a busy core: one CPU second took too long
            self.skipTest('CPU-starved: the wall deadline came before one CPU second')
        self.assertEqual(r.stopped, 'cpu-cap')

    def test_task_cap(self):
        code = ('import sys, threading\nthreading.stack_size(256 << 10)\nev = threading.Event()\nn = 0\n'
                'try:\n    for _ in range(64):\n        threading.Thread(target=ev.wait).start()\n        n += 1\n'
                'except RuntimeError:\n    pass\nev.set()\nprint(n)\n')
        capped = child(code, lim=FAKE.scaled(new_tasks=4))
        roomy = child(code, lim=FAKE.scaled(new_tasks=400))
        self.assertTrue(capped.ok and roomy.ok, (capped, roomy))
        self.assertEqual(int(roomy.stdout), 64)
        self.assertLess(int(capped.stdout), 64)

    def test_guard_stops_and_kills(self):
        d = tmpdir(self)
        calls = []

        def tick():
            calls.append(1)
            if len(calls) > 3:
                raise RuntimeError('thermal guard')
        with self.assertRaises(RuntimeError):
            child('import os, time\nopen("pid", "w").write(str(os.getpid()))\ntime.sleep(30)', cwd=d, tick=tick)
        if (d / 'pid').exists():
            self.assertTrue(gone(int((d / 'pid').read_text())))

    def test_host_memory_drop_stops_the_job(self):
        proc = fake_proc(self, 8 << 20)

        def tick():
            (proc / 'meminfo').write_text('MemAvailable: 1048576 kB\n')
        r = child('import time; time.sleep(30)', tick=tick, proc=proc, lim=FAKE.scaled(min_available=4 << 30))
        self.assertEqual(r.stopped, 'host-memory')
        self.assertLess(r.seconds, 5)

    def test_leftover_helpers_are_killed(self):
        d = tmpdir(self)
        code = ('import subprocess, sys\n'
                'p = subprocess.Popen([sys.executable, "-IS", "-c", "import time; time.sleep(30)"],'
                ' stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n'
                'open("pid", "w").write(str(p.pid))\n')
        r = child(code, cwd=d)
        self.assertTrue(r.ok, r)
        self.assertTrue(gone(int((d / 'pid').read_text())))

    def test_cap_self_lowers_only_soft_limits(self):
        code = ('import resource, sys\nsys.path.insert(0, sys.argv[1])\nfrom lab import limits\n'
                'before = resource.getrlimit(resource.RLIMIT_AS)[1]\nlimits.cap_self(memory=128 << 20)\n'
                'soft, hard = resource.getrlimit(resource.RLIMIT_AS)\nprint(soft, hard, before)\n')
        r = child(code, str(HERE))
        self.assertTrue(r.ok, r)
        soft, hard, before = map(int, r.stdout.split())
        self.assertEqual((soft, hard), (128 << 20, before))


class BoundedReads(unittest.TestCase):
    def test_read_capped(self):
        d = tmpdir(self)
        (d / 'f').write_bytes(b'x' * 100)
        self.assertEqual(limits.read_capped(d / 'f', 100), b'x' * 100)
        with self.assertRaises(limits.CapError):
            limits.read_capped(d / 'f', 99)
        (d / 'link').symlink_to(d / 'f')
        with self.assertRaises(OSError):
            limits.read_capped(d / 'link', 100)
        (d / 'dir').mkdir()
        with self.assertRaises(limits.CapError):
            limits.read_capped(d / 'dir', 100)
        os.mkfifo(d / 'fifo')
        with self.assertRaises(limits.CapError):             # refused, never blocks waiting for a writer
            limits.read_capped(d / 'fifo', 100)

    def test_iter_frames(self):
        d = tmpdir(self)
        (d / 'raw').write_bytes(b'aaaabbbbcccc')
        self.assertEqual(list(limits.iter_frames(d / 'raw', 4, 3)), [b'aaaa', b'bbbb', b'cccc'])
        for size, cap in ((4, 2), (5, 9), (0, 9)):
            with self.assertRaises(limits.CapError):
                list(limits.iter_frames(d / 'raw', size, cap))
        (d / 'link').symlink_to(d / 'raw')
        with self.assertRaises(OSError):
            list(limits.iter_frames(d / 'link', 4, 3))

    def test_gunzip_capped(self):
        import gzip
        two = gzip.compress(b'abc') + b'\0\0' + gzip.compress(b'def')
        self.assertEqual(trial.gunzip_capped(two, 6), b'abcdef')
        with self.assertRaises(limits.CapError):
            trial.gunzip_capped(gzip.compress(bytes(2 << 20)), 1 << 20)      # a small bomb
        with self.assertRaises(limits.CapError):
            trial.gunzip_capped(gzip.compress(b'abc' * 100)[:-12], 1 << 20)  # truncated

    def test_package_member_caps(self):
        d = tmpdir(self)
        pkg = d / 'many.tar.xz'
        with tarfile.open(pkg, 'w:xz') as t:
            for i in range(pinmod.MAX_MEMBERS + 1):
                info = tarfile.TarInfo(f'f{i}')
                info.size = 1
                t.addfile(info, io.BytesIO(b'x'))
        with self.assertRaises(pinmod.PinError):
            pinmod.members(pkg)
        with self.assertRaises(pinmod.PinError):
            pinmod.read_member(pkg, 'missing')

    def test_tools_run_through_the_caps(self):
        self.assertIs(pinmod.gpgv.__defaults__[0], pinmod.capped_run)
        self.assertIs(avd.draft_pins.__defaults__[0], pinmod.capped_run)
        seen = []

        def fake(argv, lim, env=None, **kw):
            seen.append(lim)
            return limits.Result(0, b'out', 'err', 0.1, None)
        with mock.patch.object(limits, 'run', fake):
            r = pinmod.capped_run(['/usr/bin/gpgv'], timeout=7, env={'A': '1'})
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, 'out', 'err'))
        self.assertEqual(seen[0].memory, limits.PROFILES['tool'].memory)
        self.assertEqual(seen[0].wall, 7.0)
        with mock.patch.object(limits, 'run', lambda *a, **k: limits.Result(-9, b'', '', 9, 'deadline')):
            self.assertEqual(pinmod.capped_run(['/usr/bin/gpgv']).returncode, -1)


# ---------------------------------------------------------------- vectors (synthetic bitstreams)
class BitWriter:
    def __init__(self):
        self.bits = []

    def u(self, n, v):
        self.bits += [(v >> (n - 1 - i)) & 1 for i in range(n)]

    def ue(self, v):
        v += 1
        n = v.bit_length()
        self.u(n - 1, 0)
        self.u(n, v)

    def bytes(self):
        bits = self.bits + [1] + [0] * (-(len(self.bits) + 1) % 8)        # rbsp stop bit
        raw = bytes(int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))
        out, zeros = bytearray(), 0
        for b in raw:                                                     # emulation prevention
            if zeros >= 2 and b <= 3:
                out.append(3)
                zeros = 0
            out.append(b)
            zeros = zeros + 1 if b == 0 else 0
        return bytes(out)


def hevc_sps_nal(width=176, height=144, window=(0, 0, 0, 0), depth=10, chroma=1, profile=2):
    w = BitWriter()
    w.u(4, 0)
    w.u(3, 0)                       # max_sub_layers_minus1
    w.u(1, 1)
    w.u(2, 0)
    w.u(1, 0)
    w.u(5, profile)
    w.u(32, 1 << (31 - profile))
    w.u(4, 0b1000)
    w.u(43, 0)
    w.u(1, 0)
    w.u(8, 60)
    w.ue(0)
    w.ue(chroma)
    w.ue(width)
    w.ue(height)
    w.u(1, int(any(window)))
    if any(window):
        for v in window:
            w.ue(v)
    w.ue(depth - 8)
    w.ue(depth - 8)
    return bytes([33 << 1, 1]) + w.bytes()


class Vectors(unittest.TestCase):
    def test_ivf(self):
        frames_ = [b'\x12\x00' * 3, b'\x34' * 7, b'']
        body = b''.join(struct.pack('<IQ', len(f), i) + f for i, f in enumerate(frames_))
        head = b'DKIF' + struct.pack('<HH4sHHIII', 0, 32, b'AV01', 352, 288, 30, 1, 3) + bytes(4)
        self.assertEqual(vectors.ivf_header(head + body), {'fourcc': 'AV01', 'width': 352, 'height': 288,
                                                           'frames_declared': 3, 'frames': 3})
        with self.assertRaises(ValueError):
            vectors.ivf_header(head + body[:-1] + b'')                    # ends inside a frame
        with self.assertRaises(ValueError):
            vectors.ivf_header(b'RIFF' + head[4:])

    def test_hevc_sps_and_pictures(self):
        sps = vectors.hevc_sps(hevc_sps_nal(window=(0, 1, 0, 1)))
        self.assertEqual((sps['profile_idc'], sps['chroma_format_idc']), (2, 1))
        self.assertEqual((sps['coded'], sps['display']), ((176, 144), (174, 142)))     # a cropped Main 10
        self.assertEqual((sps['bit_depth_luma'], sps['bit_depth_chroma']), (10, 10))
        eight = vectors.hevc_sps(hevc_sps_nal(depth=8, profile=1, width=256, height=144))
        self.assertEqual((eight['profile_idc'], eight['bit_depth_luma'], eight['display']), (1, 8, (256, 144)))
        slices = [bytes([1 << 1, 1, 0x80, 0x55]), bytes([1 << 1, 1, 0x00, 0x55]), bytes([19 << 1, 1, 0x80, 0])]
        blob = b''.join(b'\0\0\0\1' + n for n in [hevc_sps_nal(), *slices, slices[0]])
        self.assertEqual(vectors.hevc_summary(blob)['pictures'], 3)       # the second slice is not a picture
        with self.assertRaises(ValueError):
            vectors.hevc_summary(b'\0\0\1' + slices[0])

    def test_md5_files(self):
        text = '\n'.join(f'{i:032x}  vp92-2-20-10bit-yuv420.webm-160x90-{i + 1:04d}.i420' for i in range(3)) + '\n'
        self.assertEqual(vectors.parse_md5_file(text), [(f'{i:032x}', 160, 90) for i in range(3)])
        for bad in (text.replace('-0002', '-0003'), 'garbage\n', text.replace('i420', 'rgb')):
            with self.assertRaises(ValueError):
                vectors.parse_md5_file(bad)

    def test_every_vector_has_two_pins_or_an_archive_pin(self):
        for name, spec in vectors.VECTORS.items():
            self.assertTrue(spec['whole_md5'], name)
            self.assertTrue(spec['source'].startswith('https://'), name)
            self.assertIn('local use only', spec['licence'], name)
            if spec['md5_file']:
                self.assertTrue(spec['source_md5'] and len(spec['upstream_sha1']) == 2, name)
            else:
                self.assertTrue(spec['zip_md5'], name)

    @unittest.skipUnless(avd.VECTORS_JSON.exists(), 'vectors not fetched')
    def test_manifest_matches_the_files(self):
        built = vectors.manifest(avd.VECTORS)
        self.assertEqual(json.loads(avd.VECTORS_JSON.read_text()), json.loads(json.dumps(built)))
        for name, row in built['vectors'].items():
            self.assertLessEqual(row['bytes'], vectors.VECTOR_MAX, name)
            self.assertIsNot(row.get('source_md5_ok'), False, name)
            self.assertIsNot(row.get('upstream_sha1_ok'), False, name)
            self.assertLessEqual(row['frames'], 16, name)
        dblk = built['vectors']['DBLK_A_MAIN10_VIXS_4.bit']['structure']
        self.assertEqual((dblk['profile_idc'], dblk['bit_depth_luma'], dblk['bit_depth_chroma']), (2, 10, 10))


# ---------------------------------------------------------------- player checks (plans and fakes)
def md5s(tag, n):
    return [hashlib.md5(f'{tag}{i}'.encode()).hexdigest() for i in range(n)]


def framemd5_text(hashes):
    return ''.join(f'0, {i}, {i}, 1, 100, {h}\n' for i, h in enumerate(hashes)).encode()


def res(rc=0, stdout=b'', stderr='', stopped=None):
    return limits.Result(rc, stdout, stderr, 0.1, stopped)


CLIPS = {
    'a.ivf': {'codec': 'av1', 'bit_depth': 8, 'width': 64, 'height': 36, 'frames': 60, 'path': '/fix/a.ivf',
              'framemd5': md5s('a', 60), 'gst_parse': True},
    'p2.ivf': {'codec': 'vp9', 'bit_depth': 10, 'width': 64, 'height': 36, 'frames': 10, 'path': '/fix/p2.ivf',
               'framemd5': md5s('p', 10), 'gst_parse': True},
    'm10.ivf': {'codec': 'av1', 'bit_depth': 10, 'width': 32, 'height': 18, 'frames': 10, 'path': '/vec/m10.ivf',
                'framemd5': md5s('m', 10), 'output_format': 'gray10le', 'gst_parse': True},
    'v.bit': {'codec': 'hevc', 'bit_depth': 10, 'width': 176, 'height': 144, 'frames': 8, 'path': '/vec/v.bit',
              'framemd5': None, 'whole_md5': 'c' * 32, 'output_format': 'yuv420p10le', 'gst_parse': True},
    'w.webm': {'codec': 'vp9', 'bit_depth': 8, 'width': 64, 'height': 36, 'frames': 10, 'path': '/vec/w.webm',
               'framemd5': md5s('w', 10), 'output_format': 'yuv444p', 'gst_parse': False},
    'hdr.webm': {'codec': 'vp9', 'bit_depth': 10, 'width': 250, 'height': 142, 'frames': 10, 'path': '/fix/hdr.webm',
                 'framemd5': md5s('h', 10), 'gst_parse': False,
                 'tags': {'color_primaries': 'bt2020', 'color_transfer': 'smpte2084', 'width': 250, 'height': 142}},
}


class PlayerPlans(unittest.TestCase):
    def setUp(self):
        self.checks = players.plan(CLIPS, seek_clips=[('a.ivf', 45, 5)])
        self.by_id = {c['id']: c for c in self.checks}

    def test_every_check_is_capped_and_device_free(self):
        self.assertEqual(len(self.by_id), len(self.checks))
        for c in self.checks:
            argv = c['argv'] + (c['then'] or [])
            self.assertIn(c['profile'], limits.PROFILES, c['id'])
            self.assertTrue(0 < c['out_cap'] <= 16 << 20 and 0 < c['file_cap'] <= 64 << 20, c['id'])
            self.assertEqual(c['env']['MALLOC_ARENA_MAX'], '2')
            self.assertFalse(any(str(a).startswith(('/home', '~', '/dev/video', '/dev/media')) for a in argv), c['id'])
            routes.bwrap(c['argv'], [], '/w', c['env'], ro=[('/f', '/fix')])             # no device is bound
            lim = players.run_limits(c)
            self.assertEqual((lim.stdout_bytes, lim.file_bytes), (c['out_cap'], c['file_cap']))
            if c['kind'] == 'inventory':
                continue
            n = str(c['frame_cap'])
            if c['player'] == 'ffmpeg':
                self.assertEqual(c['argv'][c['argv'].index('-frames:v') + 1], n, c['id'])
                self.assertEqual(c['argv'][c['argv'].index('-threads') + 1], '1')
            elif c['player'] == 'ffprobe':
                self.assertEqual(c['argv'][c['argv'].index('-read_intervals') + 1], f'%+#{n}')
            elif c['player'] == 'mpv':
                self.assertEqual(c['argv'][:3], [players.MPV, '--no-config', '--no-load-scripts'])
                self.assertIn(f'--frames={n}', c['argv'])
                self.assertIn('--no-audio', c['argv'])
                self.assertTrue(any(a.startswith('--o=/work/') for a in c['argv']), c['id'])   # encode mode
                self.assertIn('-frames:v', c['then'])
            else:
                self.assertIn(f'eos-after={n}', c['argv'])

    def test_coverage(self):
        ids = set(self.by_id)
        for want in ('ffmpeg-decode-a.ivf', 'mpv-decode-a.ivf', 'ffmpeg-decode-m10.ivf', 'ffmpeg-whole-v.bit',
                     'gst-parse-v.bit', 'gst-parse-a.ivf', 'ffmpeg-seek-a.ivf-45', 'mpv-seek-a.ivf-45',
                     'neg-ffmpeg-8bit-squeeze-p2.ivf', 'neg-mpv-8bit-squeeze-p2.ivf', 'neg-ffmpeg-drop-a.ivf',
                     'neg-ffmpeg-dup-a.ivf', 'neg-ffmpeg-vaapi-unbound-a.ivf', 'neg-mpv-vaapi-silent-fallback-a.ivf',
                     'gst-inventory', 'ffprobe-tags-hdr.webm', 'ffmpeg-decode-hdr.webm'):
            self.assertIn(want, ids)
        self.assertNotIn('gst-parse-w.webm', ids)                 # no matroska demuxer installed
        self.assertNotIn('mpv-decode-v.bit', ids)                 # whole-output reference only
        self.assertEqual(self.by_id['ffmpeg-decode-m10.ivf']['argv'][-4], 'gray10le')
        self.assertIn('yuv444p', self.by_id['ffmpeg-decode-w.webm']['argv'])

    def test_seeks_take_exactly_the_reference_slice(self):
        for cid in ('ffmpeg-seek-a.ivf-45', 'mpv-seek-a.ivf-45'):
            c = self.by_id[cid]
            self.assertEqual(c['ref'], CLIPS['a.ivf']['framemd5'][45:50])
            self.assertEqual(c['frame_cap'], 5)
        ff = self.by_id['ffmpeg-seek-a.ivf-45']['argv']
        self.assertLess(ff.index('-ss'), ff.index('-i'))
        self.assertEqual(ff[ff.index('-ss') + 1], '1.500000')
        self.assertIn('--hr-seek=yes', self.by_id['mpv-seek-a.ivf-45']['argv'])

    def test_negative_controls_plant_the_named_fault(self):
        squeeze = self.by_id['neg-ffmpeg-8bit-squeeze-p2.ivf']
        self.assertIn('format=yuv420p,format=yuv420p10le', squeeze['argv'])
        self.assertIn('--vf=format=yuv420p', self.by_id['neg-mpv-8bit-squeeze-p2.ivf']['argv'])
        self.assertIn(r'select=not(eq(n\,7))', self.by_id['neg-ffmpeg-drop-a.ivf']['argv'])
        strict = self.by_id['neg-ffmpeg-vaapi-unbound-a.ivf']['argv']
        self.assertEqual(strict[strict.index('-hwaccel_output_format') + 1], 'vaapi')   # no software fallback
        self.assertIn('--hwdec=vaapi-copy', self.by_id['neg-mpv-vaapi-silent-fallback-a.ivf']['argv'])
        for c in self.checks:
            self.assertEqual(c['id'].startswith('neg-'), c['defect'] is not None, c['id'])


class PlayerEvaluate(unittest.TestCase):
    def setUp(self):
        self.by_id = {c['id']: c for c in players.plan(CLIPS, seek_clips=[('a.ivf', 45, 5)])}
        self.ref = CLIPS['a.ivf']['framemd5']

    def ev(self, cid, result, second=None, log=''):
        return players.evaluate(self.by_id[cid], result, second, log)

    def test_positive(self):
        c = 'ffmpeg-decode-a.ivf'
        self.assertTrue(self.ev(c, res(stdout=framemd5_text(self.ref)))['ok'])
        self.assertFalse(self.ev(c, res(stdout=framemd5_text(self.ref[:-1])))['ok'])     # a lost frame
        self.assertFalse(self.ev(c, res(stdout=framemd5_text(self.ref + self.ref[-1:])))['ok'])
        self.assertFalse(self.ev(c, res(rc=1))['ok'])
        self.assertFalse(self.ev(c, res(stdout=framemd5_text(self.ref), stopped='deadline'))['ok'])
        over = self.ev(c, res(stdout=framemd5_text(self.ref * 2)))
        self.assertFalse(over['ok'])
        self.assertIn('over the cap', over['observed'])
        m = 'mpv-decode-a.ivf'
        self.assertTrue(self.ev(m, res(), res(stdout=framemd5_text(self.ref)))['ok'])
        self.assertFalse(self.ev(m, res(), res(rc=1))['ok'])
        self.assertFalse(self.ev(m, res(rc=2), res(stdout=framemd5_text(self.ref)))['ok'])
        seek = 'ffmpeg-seek-a.ivf-45'
        self.assertTrue(self.ev(seek, res(stdout=framemd5_text(self.ref[45:50])))['ok'])
        self.assertFalse(self.ev(seek, res(stdout=framemd5_text(self.ref[44:49])))['ok'])  # landed one early

    def test_whole_count_inventory(self):
        self.assertTrue(self.ev('ffmpeg-whole-v.bit', res(stdout=b'MD5=' + b'c' * 32 + b'\n'))['ok'])
        self.assertFalse(self.ev('ffmpeg-whole-v.bit', res(stdout=b'MD5=' + b'd' * 32 + b'\n'))['ok'])
        line = '/GstPipeline:pipeline0/GstIdentity:identity0: last-message = chain   ******* (identity0:sink)\n'
        self.assertTrue(self.ev('gst-parse-v.bit', res(stdout=(line * 8).encode()))['ok'])
        self.assertFalse(self.ev('gst-parse-v.bit', res(stdout=(line * 7).encode()))['ok'])
        listing = ''.join(f'{p}:  {e}: x\n' for p, e in (('ivfparse', 'ivfparse'), ('videoparsersbad', 'av1parse'),
                                                          ('videoparsersbad', 'vp9parse'),
                                                          ('videoparsersbad', 'h264parse'),
                                                          ('videoparsersbad', 'h265parse')))
        listing += '\nTotal count: 2 plugins, 5 features\n'
        good = self.ev('gst-inventory', res(stdout=listing.encode()))
        self.assertTrue(good['ok'])
        self.assertEqual(good['observed']['software'], [])
        hw = listing + 'v4l2codecs:  v4l2slav1dec: V4L2 Stateless AV1 Video Decoder\n'
        self.assertFalse(self.ev('gst-inventory', res(stdout=hw.encode()))['ok'])          # AVD cannot be there
        self.assertFalse(self.ev('gst-inventory', res(stdout=listing.replace('h265parse', 'x').encode()))['ok'])

    def test_tags(self):
        want = CLIPS['hdr.webm']['tags']
        frame = {'pix_fmt': 'yuv420p10le', 'color_range': 'tv', **want}

        def probe(*rows):
            return res(stdout=json.dumps({'frames': list(rows)}).encode())
        self.assertTrue(self.ev('ffprobe-tags-hdr.webm', probe(frame, frame))['ok'])
        self.assertFalse(self.ev('ffprobe-tags-hdr.webm', probe(frame, {**frame, 'color_transfer': 'bt709'}))['ok'])
        self.assertFalse(self.ev('ffprobe-tags-hdr.webm', probe({**frame, 'width': 256}))['ok'])    # crop lost
        self.assertFalse(self.ev('ffprobe-tags-hdr.webm', probe())['ok'])
        self.assertFalse(self.ev('ffprobe-tags-hdr.webm', probe(frame, frame, frame))['ok'])          # over cap
        self.assertFalse(self.ev('ffprobe-tags-hdr.webm', res(stdout=b'not json'))['ok'])

    def test_negative_controls_need_the_exact_fault(self):
        p2 = CLIPS['p2.ivf']['framemd5']
        sq = 'neg-ffmpeg-8bit-squeeze-p2.ivf'
        self.assertTrue(self.ev(sq, res(stdout=framemd5_text(md5s('8bit', 10))))['ok'])
        self.assertFalse(self.ev(sq, res(stdout=framemd5_text(p2)))['ok'])              # blind to precision
        self.assertFalse(self.ev(sq, res(stdout=b''))['ok'])                            # no output is no proof
        self.assertFalse(self.ev(sq, res(rc=1))['ok'])
        self.assertTrue(self.ev('neg-mpv-8bit-squeeze-p2.ivf', res(), res(stdout=framemd5_text(md5s('8', 10))))['ok'])
        drop = 'neg-ffmpeg-drop-a.ivf'
        self.assertTrue(self.ev(drop, res(stdout=framemd5_text(self.ref[:7] + self.ref[8:])))['ok'])
        self.assertFalse(self.ev(drop, res(stdout=framemd5_text(self.ref[:3] + self.ref[4:])))['ok'])
        self.assertFalse(self.ev(drop, res(stdout=framemd5_text(self.ref[:-1])))['ok'])
        self.assertFalse(self.ev(drop, res(stdout=framemd5_text(self.ref)))['ok'])
        dup = 'neg-ffmpeg-dup-a.ivf'
        self.assertTrue(self.ev(dup, res(stdout=framemd5_text(self.ref + self.ref[-1:])))['ok'])
        self.assertFalse(self.ev(dup, res(stdout=framemd5_text(self.ref + self.ref[:1])))['ok'])
        self.assertFalse(self.ev(dup, res(stdout=framemd5_text(self.ref)))['ok'])

    def test_vaapi_controls(self):
        strict = 'neg-ffmpeg-vaapi-unbound-a.ivf'
        said = '[AVHWDeviceContext @ 0x1] No VA display found for device /dev/dri/renderD128.\n' \
               'Device creation failed: -22.\n'
        self.assertTrue(self.ev(strict, res(rc=187, stderr=said))['ok'])
        self.assertFalse(self.ev(strict, res(rc=0, stdout=framemd5_text(self.ref)))['ok'])   # decoded anyway
        self.assertFalse(self.ev(strict, res(rc=127, stderr='bwrap: execvp ffmpeg: No such file'))['ok'])
        self.assertFalse(self.ev(strict, res(rc=-9, stderr=said, stopped='deadline'))['ok'])
        self.assertFalse(self.ev(strict, res(rc=1, stderr='Invalid data found when processing input'))['ok'])
        fb = 'neg-mpv-vaapi-silent-fallback-a.ivf'
        good = framemd5_text(self.ref)
        self.assertTrue(self.ev(fb, res(), res(stdout=good), '[vd] Using software decoding.')['ok'])
        self.assertFalse(self.ev(fb, res(), res(stdout=good), '[vd] Using hardware decoding (vaapi-copy).')['ok'])
        self.assertFalse(self.ev(fb, res(), res(stdout=framemd5_text(self.ref[:-1])), '')['ok'])

    def test_suite_verdict(self):
        rows = [{'expect': 'match', 'ok': True}, {'expect': 'mismatch', 'ok': True}, {'expect': 'fail', 'ok': True}]
        self.assertTrue(players.suite_verdict(rows)['ok'])
        rows[1]['ok'] = False
        v = players.suite_verdict(rows)
        self.assertEqual((v['ok'], v['positives_ok'], v['negatives_caught']), (False, True, False))
        self.assertFalse(players.suite_verdict([])['ok'])


class RunSwitch(unittest.TestCase):
    """Commands that would start decoders print their capped plan and start nothing without --run."""

    def quiet(self, fn, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = fn(*args)
        return code, json.loads(buf.getvalue())

    def test_refs_and_players_refuse(self):
        boom = mock.Mock(side_effect=AssertionError('a process was started'))
        with mock.patch.object(limits, 'run', boom), mock.patch.object(avd, 'build_refs', boom), \
                mock.patch.object(avd, 'fixtures', return_value={
                    'a.ivf': {'codec': 'av1', 'bit_depth': 8, 'width': 64, 'height': 36, 'frames': 60}}), \
                mock.patch.object(avd, 'player_clips', return_value=CLIPS):
            code, out = self.quiet(avd.cmd_refs, argparse.Namespace(action='build', run=False))
            self.assertEqual((code, out['ran']), (2, False))
            self.assertEqual(out['plan']['jobs'][0]['frame_cap'], 61)
            code, out = self.quiet(avd.cmd_players, argparse.Namespace(action='run', run=False, verbose=False))
            self.assertEqual((code, out['ran']), (2, False))
            code, out = self.quiet(avd.cmd_players, argparse.Namespace(action='plan', run=False, verbose=True))
            self.assertEqual(code, 0)
            self.assertEqual(out['checks'], len(out['plan']))
        boom.assert_not_called()

    def test_real_plan_is_small(self):
        if not (avd.REFS.exists() and avd.VECTORS_JSON.exists()):
            self.skipTest('refs or vectors missing')
        clips = avd.player_clips()
        checks = players.plan(clips, seek_clips=[s for s in avd.SEEKS if s[0] in clips])
        self.assertTrue(all(c['frame_cap'] <= 61 for c in checks))
        self.assertTrue(all(c['out_cap'] <= 16 << 20 for c in checks))
        self.assertEqual({c['clip'] for c in checks if c['player'] == 'ffmpeg' and c['kind'] in ('decode', 'whole')},
                         set(clips))


class SourceSafety(unittest.TestCase):
    """The lab never escalates, installs, touches boot files or opens device nodes itself."""
    FORBIDDEN = ('sudo', 'pkexec', 'pacman ', "'pacman'", 'efibootmgr', 'nvram', '/boot/', 'O_RDWR',
                 "open('/dev", 'open("/dev', 'ioctl', 'mknod', 'modprobe', 'insmod', '/sys/module/firmware_class')

    STARTS = re.compile(r'\bsp\.run\(|subprocess\.run\(|Popen\(|check_output\(|check_call\(|os\.system\(|'
                        r'os\.exec\w*\(|os\.spawn\w*\(|os\.popen\(')

    def test_sources(self):
        for path in [HERE / 'avd.py', *sorted((HERE / 'lab').glob('*.py'))]:
            text = path.read_text()
            for word in self.FORBIDDEN:
                self.assertNotIn(word, text, f'{path.name}: {word}')
            if path.name != 'limits.py':                  # every process starts through the caps
                self.assertIsNone(self.STARTS.search(text), path.name)


if __name__ == '__main__':
    unittest.main()
