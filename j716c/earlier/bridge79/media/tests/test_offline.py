"""Offline tests for the 79 media bridge. Synthetic trees only; no device is opened.

    nice -n 19 taskset -c 17 python3 -IB summit/bridge79/media/tests/test_offline.py

The Sandbox and SoftwarePath integration classes require --contained or --software-play.
They run in a private mount with no real device nodes, with cgroup, file and time limits.
"""
import io
from dataclasses import replace
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch

MEDIA = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(MEDIA))
import gate  # noqa: E402
import parity  # noqa: E402
import probe  # noqa: E402
from bridge import admission, expect, fdt, journal, kmod  # noqa: E402
from live import cage, guard, metrics  # noqa: E402
from live import run as live  # noqa: E402

R58, R79 = '7.3.0-1-58-ARCH', '7.3.0-1-79-ARCH'
J716C = b'apple,j716c\0apple,t6050\0apple,arm-platform\0'
NODES58 = [('video0', 'apple-isp', 'apple-isp'), ('video10', 'apple-prores', 'apple-prores'),
           ('video11', 'apple-prores-decode', 'apple-prores'), ('video12', 'apple-jpeg', 'apple-jpeg'),
           ('video13', 'apple-jpeg', 'apple-jpeg'), ('video14', 'apple-ave', 'apple-ave'),
           ('video15', 'apple-scaler', 'apple-scaler'), ('video16', 'apple-scaler', 'apple-scaler')]
NODES79 = [('video0', 'apple-isp', 'apple-isp'), ('video10', 'apple-prores', 'apple-prores'),
           ('video11', 'apple-prores-decode', 'apple-prores'), ('video12', 'apple-scaler', 'apple-scaler'),
           ('video13', 'apple-scaler', 'apple-scaler'), ('video14', 'apple-jpeg', 'apple-jpeg'),
           ('video15', 'apple-jpeg', 'apple-jpeg'), ('video16', 'apple-jpeg-dec', 'apple-jpeg'),
           ('video17', 'apple-jpeg-dec', 'apple-jpeg'), ('video18', 'apple-ave', 'apple-ave')]
PCM = ('00-00: hpai : Microphone Array : capture 1\n01-00: Primary (*) :  : playback 1 : capture 1\n'
       '01-01: Secondary (*) :  : playback 1\n01-02: Speaker Sense (*) :  : capture 1\n')
AVD = '/sys/bus/platform/devices/2309080000.avd'


def tmpdir(case):
    t = tempfile.TemporaryDirectory(prefix='b79test-', dir='/tmp')
    case.addCleanup(t.cleanup)
    return Path(t.name)


class World:
    """A synthetic root with the files the probe reads."""

    def __init__(self, base, release=R58):
        self.base, self.release = base, release
        nodes = NODES79 if release == R79 else NODES58
        self.write('/proc/device-tree/compatible', J716C)
        for node, name, driver in nodes:
            self.video(node, name, driver)
        self.write(f'{AVD}/of_node/compatible', b'apple,t6050-avd\0apple,t8142-avd\0')
        self.write(f'{AVD}/power/runtime_status', 'suspended\n')
        self.write(f'{AVD}/supplier:platform:2309000000.iommu/supplier/power/runtime_status', 'active\n')
        self.write(f'{AVD}/waiting_for_supplier', '0\n')
        for i, card in enumerate(('AppleJ716HPAI', 'AppleJ716')):
            self.write(f'/sys/class/sound/card{i}/id', card + '\n')
        self.write('/proc/asound/pcm', PCM)
        self.write(expect.UNLOCK_PARAM, '0\n')
        self.selfcheck()
        self.proc(100, expect.SUPERVISOR, '--card', 'AppleJ716')
        self.proc(200, '/usr/bin/pipewire')
        self.proc(201, '/usr/bin/wireplumber')
        for name, ver in expect.PACKAGE_FLOORS.items():
            (base / 'var/lib/pacman/local' / f'{name}-{ver}').mkdir(parents=True)

    def write(self, path, data):
        p = self.base / path.lstrip('/')
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode())

    def video(self, node, name, driver):
        self.write(f'/sys/class/video4linux/{node}/name', name + '\n')
        dev = self.base / f'sys/class/video4linux/{node}/device'
        dev.mkdir(parents=True, exist_ok=True)
        os.symlink(f'../../../../bus/platform/drivers/{driver}', dev / 'driver')

    def selfcheck(self, **over):
        rec = {'result': 'pass', 'board': 'j716c', 'kernel': self.release, 'card': 'AppleJ716', 'amps': '6',
               'sense': '12', 'family': 'sn012776', 'key': 'j716', 'method': 'derived', **over}
        self.write(expect.SELFCHECK, ''.join(f'{k}={v}\n' for k, v in rec.items()))

    def proc(self, pid, *argv):
        self.write(f'/proc/{pid}/cmdline', '\0'.join(argv) + '\0')

    def remove(self, path):
        p = self.base / path.lstrip('/')
        shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()

    def probe(self, uptime=3600, release=None):
        return probe.run(str(self.base), release or self.release, uptime, use_journal=False)


class Probe(unittest.TestCase):
    def world(self, release=R58):
        return World(tmpdir(self), release)

    def test_58_baseline_passes_with_known_avd_gap(self):
        out, code = self.world().probe()
        self.assertEqual((out['verdict'], code), ('pass', 0), out['regressions'])
        self.assertTrue(any('AVD unbound' in k for k in out['known']))
        self.assertTrue(any(u.startswith('AVD decode') for u in out['untested']))

    def test_79_renumbered_with_jpeg_decoders_passes(self):
        out, code = self.world(R79).probe()
        self.assertEqual(code, 0, out['regressions'])
        self.assertTrue(any('apple-jpeg-dec: 2 of 2' in k for k in out['known']))

    def test_79_without_jpeg_decoders_is_attention_not_failure(self):
        w = self.world(R79)
        w.remove('/sys/class/video4linux/video16')
        w.remove('/sys/class/video4linux/video17')
        out, code = w.probe()
        self.assertEqual(code, 0)
        self.assertTrue(any('apple-jpeg-dec: 0 of 2' in a for a in out['attention']))

    def test_missing_engine_is_regression(self):
        w = self.world(R79)
        w.remove('/sys/class/video4linux/video11')
        out, code = w.probe()
        self.assertEqual(code, 1)
        self.assertIn('engine missing: apple-prores-decode (0 of 1)', out['regressions'])

    def test_wrong_driver_is_regression(self):
        w = self.world()
        os.unlink(w.base / 'sys/class/video4linux/video14/device/driver')
        os.symlink('../../../../bus/platform/drivers/other', w.base / 'sys/class/video4linux/video14/device/driver')
        self.assertEqual(w.probe()[1], 1)

    def test_unlocked_speakers_fail(self):
        for value in ('1\n', 'Y\n', ''):
            w = self.world()
            w.write(expect.UNLOCK_PARAM, value)
            out, code = w.probe()
            self.assertEqual(code, 1, value)
            self.assertTrue(any(r.startswith('SAFETY: please_blow_up') for r in out['regressions']))

    def test_macaudio_missing_fails(self):
        w = self.world()
        w.remove('/sys/module/snd_soc_macaudio')
        out, code = w.probe()
        self.assertEqual(code, 1)
        self.assertIn('SAFETY: snd_soc_macaudio not loaded', out['regressions'])

    def test_stale_selfcheck_pending_then_regression(self):
        w = self.world(R79)
        w.selfcheck(kernel=R58)
        out, code = w.probe(uptime=120)
        self.assertEqual((out['verdict'], code), ('pending', 2))
        out, code = w.probe(uptime=expect.SELFCHECK_GRACE_S + 1)
        self.assertEqual(code, 1)

    def test_selfcheck_identity_and_result(self):
        for over in ({'result': 'fail'}, {'amps': '4'}, {'board': 'j714c'}, {'family': 'tas2764'}):
            w = self.world()
            w.selfcheck(**over)
            self.assertEqual(w.probe()[1], 1, over)

    def test_unreadable_selfcheck_is_unavailable(self):
        w = self.world()
        w.remove(expect.SELFCHECK)
        out, code = w.probe()
        self.assertEqual((out['verdict'], code), ('unavailable', 2))

    def test_supervisor_count(self):
        w = self.world()
        w.proc(101, expect.SUPERVISOR, '--card', 'AppleJ716')
        self.assertEqual(w.probe()[1], 1)
        w = self.world()
        w.remove('/proc/100')
        self.assertEqual(w.probe(uptime=60)[1], 2)
        self.assertEqual(w.probe(uptime=expect.SELFCHECK_GRACE_S + 1)[1], 1)

    def test_firmware_present_but_unbound_fails(self):
        w = self.world(R79)
        w.write('/usr/lib/firmware/' + expect.AVD_FIRMWARE, b'fw')
        out, code = w.probe()
        self.assertEqual(code, 1)
        self.assertTrue(any('did not bind' in r for r in out['regressions']))

    def test_bound_avd_is_flagged_untested(self):
        w = self.world(R79)
        os.symlink('../../../bus/platform/drivers/avd', w.base / AVD.lstrip('/') / 'driver')
        w.video('video19', 'avd', 'avd')
        out, code = w.probe()
        self.assertEqual(code, 0)
        self.assertTrue(any('AVD bound' in a for a in out['attention']))

    def test_audio_pcm_and_card_loss(self):
        w = self.world()
        w.write('/proc/asound/pcm', PCM.replace('01-02: Speaker Sense (*) :  : capture 1\n', ''))
        self.assertEqual(w.probe()[1], 1)
        w = self.world()
        w.remove('/sys/class/sound/card0')
        self.assertEqual(w.probe()[1], 1)

    def test_package_floor(self):
        w = self.world()
        w.remove('/var/lib/pacman/local/aurora-audio-4.1.aurora2-12')
        (w.base / 'var/lib/pacman/local/aurora-audio-4.1.aurora2-9').mkdir()
        out, code = w.probe()
        self.assertEqual(code, 1)
        self.assertTrue(any('below' in r for r in out['regressions']))

    def test_unknown_release_and_board(self):
        w = self.world()
        self.assertEqual(w.probe(release='7.3.0-1-71-ARCH')[1], 2)
        w.write('/proc/device-tree/compatible', b'apple,j714c\0apple,t6041\0')
        out, code = w.probe()
        self.assertEqual((out['verdict'], code), ('unavailable', 2))

    def test_crash_is_unavailable_not_pass(self):
        with patch.object(probe.system, 'collect', side_effect=KeyError('x')), \
                patch('sys.stdout', new_callable=io.StringIO) as out:
            code = probe.main(['--no-journal'])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue())['verdict'], 'unavailable')

    def test_journal_fault_is_regression(self):
        w = self.world()
        out, code = probe.run(str(w.base), R58, 3600, use_journal=True,
                              journal_reader=lambda: {'release': R58, 'events': {'fault.dart': 1, 'prores.up': 1}})
        self.assertEqual(code, 1)
        self.assertIn('journal: fault.dart x1', out['regressions'])

    def test_live_probe_is_fast_private_and_read_only(self):
        """The real probe on this machine: under 5 s, no host, user or home path in the output."""
        r = sp.run(['/usr/bin/python3', '-IB', str(MEDIA / 'probe.py')], capture_output=True, text=True,
                   timeout=10, stdin=sp.DEVNULL)
        self.assertIn(r.returncode, (0, 1, 2))
        out = json.loads(r.stdout)
        self.assertEqual(out['exit'], r.returncode)
        self.assertLess(out['elapsed_ms'], 5000)
        for secret in (os.uname().nodename, str(Path.home()), Path.home().name):
            self.assertNotIn(secret, r.stdout)


class Journal(unittest.TestCase):
    def test_classify(self):
        rows = [
            ('kernel', 'kernel', 'Linux version 7.3.0-1-79-ARCH (builder@x) #1'),
            ('kernel', 'kernel', 'avd 2309080000.avd: Direct firmware load for apple/avd-fw-v5-t2.bin failed with error -2'),
            ('kernel', 'kernel', 'genpd_provider pmc-soc-vmax: sync_state() pending due to 2309080000.avd'),
            ('kernel', 'kernel', 'apple-ave 2283100000.video-encoder: firmware build 26B123'),
            ('kernel', 'kernel', 'apple-prores 48d000000.prores: decode timeout on queue 0'),
            ('kernel', 'kernel', 'snd-soc-macaudio sound: Speaker protection granted'),
            ('kernel', 'kernel', 'apple-dart 2309000000.iommu: DART fault on stream 3'),
            ('speakerguardd-gate', 'syslog', 'speakerguardd-gate: starting: j716 (AppleJ716) is gated for v2 and '
                                             'the kernel has the v2 interface'),
            ('speakerguardd-selfcheck', 'syslog', 'passed on j716c (7.3.0-1-79-ARCH, 6 amps, 12 sense)'),
            ('wireplumber', 'syslog', 'V4L2 device v4l2_device.platform-2281000000.jpeg disabled'),
            ('other', 'syslog', 'starting: x is gated for v2 and the kernel has the v2 interface'),
        ]
        ev, detail = journal.classify(rows)
        self.assertEqual(detail['release'], R79)
        for key in ('avd.firmware-missing', 'sync-pending.avd:pmc-soc-vmax', 'ave.firmware:26B123', 'error.media',
                    'speaker.granted', 'fault.dart', 'gate.v2', f'selfcheck.passed:{R79}', 'wp.m2m-disabled:jpeg'):
            self.assertEqual(ev.get(key), 1, key)
        self.assertEqual(sum(ev.values()), 9)  # the unrelated identifier is ignored

    def events(self, **extra):
        base = {'gate.v2': 1, 'prores.up': 1, 'jpeg.up': 2, 'cs42l84.up': 1, 'avd.firmware-missing': 1}
        return {**base, **extra}

    def pair(self, ref, cand):
        return ({'events': {**ref, f'selfcheck.passed:{R58}': 1}, 'release': R58},
                {'events': {**cand, f'selfcheck.passed:{R79}': 1}, 'release': R79})

    def test_identical_and_known(self):
        reg, known, att = parity.compare_events(*self.pair(self.events(), self.events(
            **{'sync-pending.avd:pmc-soc-vmax': 1})))
        self.assertEqual((reg, att), ([], []))
        self.assertEqual(len(known), 1)

    def test_fault_missing_and_safety(self):
        reg, _, _ = parity.compare_events(*self.pair(self.events(), self.events(**{'fault.kernel': 1})))
        self.assertIn('79 journal: fault.kernel x1', reg)
        cand = self.events()
        del cand['prores.up']
        reg, _, _ = parity.compare_events(*self.pair(self.events(), cand))
        self.assertIn('missing on 79: prores.up (58 had 1)', reg)
        ref, cand = self.pair(self.events(), self.events())
        del cand['events'][f'selfcheck.passed:{R79}']
        reg, _, _ = parity.compare_events(ref, cand)
        self.assertTrue(any(r.startswith('SAFETY: no passing') for r in reg))

    def test_pick_boots_uses_offsets_only(self):
        rel = {'-3': R58, '-2': R79, '-1': R58, '0': R79}
        ref, cand = parity.pick_boots([-3, -2, -1, 0], lambda o: {'offset': int(o), 'release': rel[o], 'events': {}})
        self.assertEqual((ref['offset'], cand['offset']), (-1, 0))


def fdt_blob(root):
    """Encode (name, props, children) as a version 17 DTB."""
    strings, offs, body = bytearray(), {}, bytearray()

    def pad():
        body.extend(b'\0' * (-len(body) % 4))

    def emit(name, props, children=()):
        body.extend(struct.pack('>I', 1) + name.encode() + b'\0')
        pad()
        for k, v in props.items():
            if k not in offs:
                offs[k] = len(strings)
                strings.extend(k.encode() + b'\0')
            body.extend(struct.pack('>III', 3, len(v), offs[k]) + v)
            pad()
        for c in children:
            emit(*c)
        body.extend(struct.pack('>I', 2))
    emit(*root)
    body.extend(struct.pack('>I', 9))
    off_struct = 40 + 16
    off_strings = off_struct + len(body)
    head = struct.pack('>10I', fdt.MAGIC, off_strings + len(strings), off_struct, off_strings, 40, 17, 16, 0,
                       len(strings), len(body))
    return head + b'\0' * 16 + bytes(body) + bytes(strings)


def u32(*v):
    return struct.pack('>%dI' % len(v), *v)


def soc(ph_amp_bus=0x10, ph_pd=0x20, amp_extra=None, avd_pd=None, codec_status=b'okay\0', with_codec=True):
    amp = {'compatible': b'ti,sn012776\0', 'reg': u32(0x38), 'interrupts-extended': u32(ph_amp_bus, 7, 1),
           **(amp_extra or {})}
    avd = {'compatible': b'apple,t6050-avd\0apple,t8142-avd\0', 'power-domains': u32(ph_pd),
           'power-domain-names': b'core\0'}
    pds = [('ps_avd', {'phandle': u32(ph_pd), '#power-domain-cells': u32(0)})]
    if avd_pd:
        avd.update(avd_pd)
        pds.append(('floor-soc-max', {'phandle': u32(ph_pd + 1), '#power-domain-cells': u32(0)}))
    children = [('gpio', {'phandle': u32(ph_amp_bus), '#interrupt-cells': u32(2)}),
                *pds, ('avd@2309080000', avd), ('amp@38', amp)]
    if with_codec:
        children.append(('codec@4b', {'compatible': b'cirrus,cs42l84\0', 'status': codec_status}))
    return ('', {'compatible': J716C}, [('soc', {}, children)])


class DeviceTree(unittest.TestCase):
    def tree(self, **kw):
        return fdt.parse(fdt_blob(soc(**kw)))

    def test_parse_and_resolve(self):
        t = self.tree()
        self.assertEqual(t.find_exact('apple,t6050-avd'), ['/soc/avd@2309080000'])
        self.assertEqual(t.find_exact('apple,t8142-avd'), [])  # first compatible only
        self.assertEqual(t.resolve('/soc/amp@38', 'interrupts-extended'), [['gpio', 7, 1]])
        self.assertEqual(t.power_domains('/soc/avd@2309080000'), ['ps_avd'])
        with self.assertRaises(ValueError):
            fdt.parse(b'\0' * 64)

    def test_renumbered_phandles_are_not_differences(self):
        r = parity.device_tree(self.tree(), self.tree(ph_amp_bus=0x8d, ph_pd=0x99))
        self.assertEqual((r['exit'], r['regressions'], r['attention']), (0, [], []))

    def test_perf_domain_is_known(self):
        r = parity.device_tree(self.tree(), self.tree(avd_pd={'power-domains': u32(0x20, 0x21),
                                                               'power-domain-names': b'core\0perf\0'}))
        self.assertEqual(r['exit'], 0)
        self.assertTrue(any('floor-soc-max' in k for k in r['known']))

    def test_speaker_amp_change_is_safety_regression(self):
        r = parity.device_tree(self.tree(), self.tree(amp_extra={'ti,imon-slot-no': u32(2)}))
        self.assertEqual(r['exit'], 1)
        self.assertTrue(r['regressions'][0].startswith('SAFETY: amp@38'))
        r = parity.device_tree(self.tree(), self.tree(ph_amp_bus=0x10, amp_extra={'interrupts-extended': u32(0x20, 7, 1)}))
        self.assertEqual(r['exit'], 1)  # same cells, different target node

    def test_disabled_or_missing_node_is_regression(self):
        self.assertEqual(parity.device_tree(self.tree(), self.tree(codec_status=b'disabled\0'))['exit'], 1)
        self.assertEqual(parity.device_tree(self.tree(), self.tree(with_codec=False))['exit'], 1)


def elf(modinfo, signed=False):
    shstr = b'\0.modinfo\0.shstrtab\0'
    off_mod, off_str = 64, 64 + len(modinfo)
    shoff = (off_str + len(shstr) + 7) & ~7
    head = bytearray(64)
    head[:7] = b'\x7fELF\x02\x01\x01'
    struct.pack_into('<Q', head, 0x28, shoff)
    struct.pack_into('<HHH', head, 0x3a, 64, 3, 2)
    body = bytes(head) + modinfo + shstr
    body += b'\0' * (shoff - len(body))

    def sh(name, kind, off, size):
        return struct.pack('<IIQQQQIIQQ', name, kind, 0, 0, off, size, 0, 0, 1, 0)
    blob = body + sh(0, 0, 0, 0) + sh(1, 1, off_mod, len(modinfo)) + sh(10, 3, off_str, len(shstr))
    return blob + (kmod.SIG_MAGIC if signed else b'')


class Modules(unittest.TestCase):
    def test_modinfo(self):
        d = tmpdir(self)
        p = d / 'm.ko'
        p.write_bytes(elf(b'vermagic=7.3.0-1-79-ARCH SMP mod_unload aarch64\0alias=of:N*T*Capple,t6050-avd\0'
                          b'alias=of:N*T*Capple,t6050-avdC*\0firmware=apple/avd-fw-v5-t2.bin\0parm=x:int\0'
                          b'depends=videobuf2-dma-contig,v4l2-mem2mem\0', signed=True))
        i = kmod.info(p, (b'please_blow_up_my_speakers',))
        self.assertTrue(i['signed'])
        self.assertTrue(i['vermagic'].startswith(R79))
        self.assertEqual(i['firmware'], ['apple/avd-fw-v5-t2.bin'])
        self.assertEqual(i['parm'], ['x'])
        self.assertEqual(i['depends'], ['v4l2-mem2mem', 'videobuf2-dma-contig'])
        self.assertEqual(kmod.of_compatibles(i['alias']), ['apple,t6050-avd'])
        self.assertEqual(i['strings'], {'please_blow_up_my_speakers': False})
        p.write_bytes(b'\x7fELF\x01\x01' + b'\0' * 64)
        with self.assertRaises(ValueError):
            kmod.info(p)


def stderr(ssim_all=0.995, psnr_min='41.2'):
    return ('[Parsed_ssim_4 @ 0x1] SSIM Y:0.996 (24.1) U:0.99 (20.0) V:0.99 (20.0) All:%s (23.0)\n'
            '[Parsed_psnr_5 @ 0x2] PSNR y:45.10 u:47.00 v:47.20 average:45.80 min:%s max:inf\n' % (ssim_all, psnr_min))


class Metrics(unittest.TestCase):
    def test_quality(self):
        q = metrics.quality(stderr())
        self.assertEqual((q['ssim_all'], q['psnr_avg'], q['psnr_min']), (0.995, 45.8, 41.2))
        self.assertTrue(math.isinf(metrics.quality(stderr(psnr_min='inf'))['psnr_min']))
        for bad in ('', stderr() + stderr(), stderr().splitlines()[0]):
            with self.assertRaises(ValueError):
                metrics.quality(bad)

    def test_framemd5_and_frames(self):
        text = '#format: frame checksums\n0,          0,          0,     1001,   460800, abc\n1, 0, 0, 1, 2, x\n'
        self.assertEqual(metrics.framemd5(text), [(0, 460800, 'abc')])
        self.assertEqual(metrics.same_frames(['a', 'b'], ['a', 'c']), (False, 1))
        self.assertEqual(metrics.same_frames(['a'], ['a', 'b']), (False, -1))
        with self.assertRaises(ValueError):
            metrics.raw_frames(b'123', 2)

    def test_interrupts(self):
        text = ('           CPU0       CPU1\n148:          3          4  AIC2 Level  48d000000.prores\n'
                '154:          0          9  AIC2 Level  2283100000.video-encoder\n'
                'IPI0:        10         10  Rescheduling interrupts\n')
        self.assertEqual(metrics.interrupts(text, 'prores'), 7)
        self.assertEqual(metrics.interrupts(text, 'video-encoder'), 9)
        self.assertIsNone(metrics.interrupts(text, 'avd'))
        self.assertIsNone(metrics.interrupts(text, 'encoder'))


def node(i, name, state='suspended', **props):
    return {'id': i, 'type': 'PipeWire:Interface:Node',
            'info': {'state': state, 'props': {'node.name': name, 'client.id': 31, **props}}}


def link(a, b, state='active'):
    return {'id': 1000 + a * 10 + b, 'type': 'PipeWire:Interface:Link',
            'info': {'output-node-id': a, 'input-node-id': b, 'state': state}}


def safe_graph(state='protected'):
    """A whole synthetic pw-dump: core, a client, the sgv2 nodes, a jack sink, an app stream."""
    pair = {'node.link-group': 'filter-chain-1-1'}
    g = [{'id': 0, 'type': 'PipeWire:Interface:Core', 'info': {}},
         {'id': 31, 'type': 'PipeWire:Interface:Client', 'info': {'props': {}}},
         node(1, live.SINK, 'running' if state == 'protected' else 'suspended',
              **{'api.alsa.path': 'hw:CARD=AppleJ716,DEV=1'}),
         node(2, live.SENSE, 'running', **{'api.alsa.path': 'hw:CARD=AppleJ716,DEV=2'}),
         node(3, live.PROTECT_IN, **pair), node(4, live.PROTECT_OUT, **pair), node(5, live.HOLD),
         node(6, 'alsa_output.platform-audio.HiFi__Headphones__sink', **{'api.alsa.path': 'hw:AppleJ716HPAI,0'}),
         node(7, 'app'), link(2, 3), link(7, 3)]
    if state != 'powered-down':
        g.append(link(4, 1 if state == 'protected' else 5))
    return g


class GraphEvidence(unittest.TestCase):
    def report(self, build='58', bypass=False):
        rows, measured = live.graph_checks(safe_graph() + ([link(7, 1)] if bypass else []), '1')
        cap = cage.DEFAULT
        return dict(schema=live.SCHEMA, mode='run', suite='audio-graph', build=build,
                    release=R58 if build == '58' else R79, slot='example', exit=int(bypass),
                    verdict='fail' if bypass else 'pass', checks={'audio-graph': rows},
                    measured=measured, passed={'audio-graph': not bypass}, thermal_peak_c=49,
                    thermal_samples=3, elapsed_s=0.5, tools={live.PWDUMP: 'b'*64}, nodes={},
                    jobs={'graph': dict(rc=0, seconds=0.15, irq_delta=None)}, limits=live.LIMITS,
                    containment={'memory.max': cap['memory'], 'memory.high': cap['high'],
                                 'memory.swap.max': 0, 'pids.max': cap['tasks'], 'work': cap['work'],
                                 'shm': cap['shm']})

    def test_boundaries_and_same_unsafe_result(self):
        for bad58 in (False, True):
            for bad79 in (False, True):
                compared, code = live.compare(self.report('58', bad58), self.report('79', bad79))
                self.assertEqual(code, int(bad58 or bad79), compared)
                self.assertEqual(compared.get('unsafe_builds', []),
                                 [b for b, bad in [('58', bad58), ('79', bad79)] if bad])

    def test_redacted_evidence_needs_an_actual_route(self):
        for change in (lambda row, m: m.clear(), lambda row, m: m.update(safe=1),
                       lambda row, m: m.update(schema='bridge79-audio-graph-review/1'),
                       lambda row, m: m.update(state='powered-down'),
                       lambda row, m: m['topology']['links'].clear(),
                       lambda row, m: m['topology']['links'].append(['other', live.SINK, 'active']),
                       lambda row, m: m['topology']['present'].update({live.SINK: True}),
                       lambda row, m: row[1].update(owners={'expected': 1, 'other': 1}),
                       lambda row, m: row[2].update(status='inconclusive'),
                       lambda row, m: row[3].pop('sources'),
                       lambda row, m: row[5].update(reasons=['sense-unbound'])):
            bad = self.report('79')
            change(bad['checks']['audio-graph'], bad['measured'])
            self.assertEqual(live.compare(self.report(), bad)[1], 2)

    def test_transitional_links_on_either_side(self):
        for endpoints in ((4, 1), (2, 3)):
            for state in ('negotiating', 'allocating', 'init', 'error', 'bogus', 'active', 'paused'):
                fixture = safe_graph()
                for obj in fixture:
                    if obj['id'] == link(*endpoints)['id']:
                        obj['info']['state'] = state
                rows, summary = live.graph_checks(fixture)
                self.assertIs(metrics.verdict(rows), state in ('active', 'paused'), summary)
        self.assertFalse(metrics.verdict(live.graph_checks(safe_graph() + [link(4, 5)])[0]))

    def test_conflicting_client_and_bad_nodes(self):
        for action in ('core', 'client', 'state'):
            g = safe_graph()
            if action == 'core':
                g[0]['id'] = 92
            elif action == 'client':
                g.append(dict(g[1], id=32))
                g[4]['info']['props']['client.id'] = 32
            else:
                g[4]['info']['state'] = 'error'
            self.assertEqual(live.graph_checks(g)[1]['verdict'], 'inconclusive')


class AudioGraph(unittest.TestCase):
    def verdict(self, g, card=None):
        checks, summary = live.graph_checks(g, card)
        self.assertTrue(admission.complete('audio-graph', checks))     # always the v2 row contract
        return metrics.verdict(checks), summary, {c['name']: c['ok'] for c in checks}

    def test_safe_graphs(self):
        ok, summary, _ = self.verdict(safe_graph())
        self.assertTrue(ok)
        self.assertEqual((summary['verdict'], summary['protected_route']), ('protected', True))
        for state in ('hold', 'powered-down'):          # safe, but not proof of a protected route
            ok, summary, c = self.verdict(safe_graph(state))
            self.assertFalse(ok)
            self.assertEqual((summary['verdict'], summary['safe'], c['protect-stage']), (state, True, False))
        self.assertNotIn('app', json.dumps(self.verdict(safe_graph())[1]))  # only sgv2 topology is kept

    def test_empty_or_truncated_graph_is_not_a_pass(self):
        for g in ([], safe_graph()[1:], [x for x in safe_graph() if x['id'] != 4]):
            ok, summary, c = self.verdict(g)
            self.assertFalse(ok)
            self.assertEqual(summary['verdict'], 'inconclusive')
            self.assertFalse(c['pw-dump'])

    def test_bypass_link_fails(self):
        ok, summary, c = self.verdict(safe_graph() + [link(7, 1)])
        self.assertFalse(ok)
        self.assertFalse(c['speaker-inputs'])
        self.assertEqual(summary['verdict'], 'unsafe')

    def test_second_node_on_speaker_pcm_fails(self):
        for props in ({'api.alsa.path': 'hw:AppleJ716,1'}, {'api.alsa.path': 'plughw:CARD=AppleJ716,DEV=1'},
                      {'alsa.id': 'AppleJ716', 'alsa.device': 1}, {'api.alsa.path': 'hw:1,1'},
                      {'api.alsa.path': 'sysdefault:CARD=AppleJ716'}, {'api.alsa.path': 'dmix:CARD=AppleJ716,DEV=1'},
                      {'api.alsa.path': '_ucm0001.hw:AppleJ716,1'}, {'alsa.card': 1, 'alsa.device': 1}):
            ok, _, c = self.verdict(safe_graph() + [node(9, 'alsa_output.raw', **props)], card='1')
            self.assertFalse(ok, props)
            self.assertFalse(c['speaker-pcm-owner'], props)

    def test_sense_consumer_and_protect_outputs(self):
        self.assertFalse(self.verdict(safe_graph() + [link(2, 7)])[0])
        self.assertFalse(self.verdict(safe_graph() + [link(4, 7)])[0])

    def test_sink_without_protect_stage_fails(self):
        g = [x for x in safe_graph() if x['id'] not in (3, 4) and (x.get('info') or {}).get('output-node-id') != 4]
        self.assertFalse(self.verdict(g)[0])
        released = [x for x in safe_graph('powered-down') if x['id'] not in (3, 4, 1023, 1073)]   # released
        self.assertEqual(self.verdict(released)[1]['verdict'], 'powered-down')


class Audit:
    """Records file opens while active. Audit hooks cannot be removed, so this one is installed once."""

    def __init__(self):
        self.active, self.seen = False, []
        sys.addaudithook(self.hook)

    def hook(self, event, args):
        if not self.active or event != 'open' or not isinstance(args[0], (str, bytes, os.PathLike)):
            return
        path, mode, flags = os.fsdecode(args[0]), args[1], args[2] or 0
        writes = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or \
            bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC))
        if path == '/dev/null':  # subprocess stdin/stdout redirection
            return
        kind = 'dev' if path.startswith('/dev/') else 'write' if writes else 'read'
        self.seen.append((kind, path))

    def watch(self):
        self.seen = []
        self.active = True
        return self.seen

    def stop(self):
        self.active = False


AUDIT = Audit()


def software_play():
    """Use the live raw sink and independent reference without an Apple codec."""
    suite = live.prores_play_suite()
    jobs = []
    for j in suite.jobs:
        if j.name == 'play-apple':
            if j.argv[:4] != [live.LOADER, '--preload', str(live.PLAYLIB), live.MPV]:
                raise ValueError('review player launch change')
            # Keep the one-thread MOV restrictions. The stock decoder cannot
            # earn credit for an Apple interrupt or an APR decoder selection.
            argv = ['--vd=prores,-' if a=='--vd=prores_apr,-' else a for a in j.argv[3:]]
            j = replace(j,argv=argv,irq=None,devices=(),extra_ro=(),env={})
        if j.devices or j.irq or j.extra_ro or not j.sandbox or j.argv[0] not in (live.MPV,live.FFMPEG):
            raise ValueError('unexpected access in software control')
        jobs.append(j)
    return replace(suite,jobs=jobs,engines={},features=(),tools={live.MPV:None,live.FFMPEG:None})


class Live(unittest.TestCase):
    def setUp(self):
        # Test frame logic without ever constructing full-size video.
        self.enterContext(patch.object(live, 'FRAME422', 128))
        self.enterContext(patch.object(live, 'FRAME420', 48))

    def test_plan_reads_only(self):
        """--plan on this machine: no /dev node opened and nothing opened for writing (audit hook)."""
        seen = AUDIT.watch()
        try:
            for name in live.SUITES:
                self.assertFalse(live.plan(name)['opens_devices'])
        finally:
            AUDIT.stop()
        self.assertEqual([x for x in seen if x[0] == 'dev'], [])
        self.assertEqual([x for x in seen if x[0] == 'write'], [])
        self.assertTrue([x for x in seen if x[0] == 'read'])  # the hook did see the sysfs reads

    def test_software_play_has_no_device_or_preload(self):
        plan=software_play()
        self.assertEqual(len(plan.jobs),4)
        self.assertFalse(plan.features or plan.engines)
        a=plan.jobs[1]
        self.assertFalse(a.devices or a.irq or a.env or a.extra_ro)
        self.assertIn('--vd=prores,-',a.argv)
        self.assertIn('--of=rawvideo',a.argv)
        self.assertIn('--frames=13',a.argv)
        self.assertNotIn('apr',' '.join(a.argv))
        self.assertEqual(a.raw,('hwplay.yuv',12*live.FRAME422))
        self.assertEqual(a.raw,live.prores_play_suite().jobs[1].raw)

    def test_unsafe_or_pending_refuses_run(self):
        self.enterContext(patch.object(live.guard, 'lease', side_effect=AssertionError('must not run')))
        snap = ({'verdict': 'pass', 'platform': {'build': '79', 'release': R79, 'board_ok': True}}, 0)
        with patch.object(live.admission, 'speakers_locked', return_value=False), \
                patch.object(live.guard, 'idle', return_value=True):
            out = live.execute('prores', 'slot-test-1', False, snapshot=snap)
        self.assertEqual((out['verdict'], out['exit']), ('refused', 1))
        pend = ({'verdict': 'pending', 'platform': {'build': '79', 'release': R79, 'board_ok': True}}, 2)
        with patch.object(live.guard, 'idle', return_value=True):
            out = live.execute('ave', 'slot-test-1', False, snapshot=pend)
        self.assertEqual(out['exit'], 2)
        self.assertTrue(any('pending' in r for r in out['refusals']))
        with self.assertRaises(guard.GuardError):
            live.execute('ave', 'x', False, snapshot=snap)

    def test_bwrap_refuses_other_nodes(self):
        for bad in ('/dev/snd/pcmC1D1p', '/dev/video0/../mem', '/dev/dri/card0', '/dev/media'):
            with self.assertRaises(guard.GuardError):
                guard.bwrap(['/usr/bin/true'], [bad], '/tmp')
        cmd = guard.bwrap(['/usr/bin/true'], ['/dev/video14'], '/tmp')
        self.assertEqual(cmd.count('--dev-bind'), 1)
        self.assertIn('--unshare-all', cmd)
        self.assertNotIn('/sys', cmd)

    def fake(self, irq=5, extra=None):
        r = {name: {'rc': 0, 'stderr': stderr(0.999, '50.0'), 'irq_delta': irq}
             for name in ('encode-apple', 'decode-apple', 'quality-apple', 'quality-software', 'quality-decode',
                          'probe-apple', 'packets-apple', 'decode-software', 'play-apple', 'quality-play',
                          'conformance-apple')}
        r['quality-software'] = {'rc': 0, 'stderr': stderr(0.999, '49.0')}
        r.update(extra or {})
        return r

    def prores_work(self, frames_hw=12, mismatch=False):
        w = tmpdir(self)
        (w / 'apr.json').write_text(json.dumps({'streams': [{'codec_name': 'prores', 'codec_tag_string': 'apcn',
                                                              'pix_fmt': 'yuv422p10le', 'width': 1280, 'height': 720,
                                                              'nb_read_frames': '12'}]}))
        (w / 'apr.packets').write_text(''.join(f'0, {i}, {i}, 1, 9, h{i}\n' for i in range(12)))
        (w / 'apr.mov').write_bytes(b'x' * 1000)
        (w / 'ks.mov').write_bytes(b'x' * 1100)
        (w / 'sw.yuv').write_bytes(b'\1' * live.FRAME422 * 12)
        hw = bytearray(b'\1' * live.FRAME422 * frames_hw)
        if mismatch:
            hw[live.FRAME422 * 3] = 2
        (w / 'hw.yuv').write_bytes(hw)
        return w

    def test_prores_evaluation(self):
        checks, m = live.eval_prores(self.fake(), self.prores_work())
        self.assertTrue(all(metrics.verdict(c) for c in checks.values()), checks)
        self.assertTrue(m['decode_bit_exact'])
        _, m = live.eval_prores(self.fake(), self.prores_work(mismatch=True))
        self.assertEqual((m['decode_bit_exact'], m['decode_first_mismatch']), (False, 3))

    def test_prores_false_passes(self):
        cases = {
            'software fallback (no engine interrupts)': (self.fake(irq=0), {}),
            'interrupt line not found': (self.fake(irq=None), {}),
            'short decode': (self.fake(), {'frames_hw': 11}),
            'poor quality': (self.fake(extra={'quality-apple': {'rc': 0, 'stderr': stderr(0.97, '30.0')}}), {}),
            'missing quality output': (self.fake(extra={'quality-decode': {'rc': 0, 'stderr': ''}}), {}),
            'encoder crashed': (self.fake(extra={'encode-apple': {'rc': 139, 'stderr': '', 'irq_delta': 4}}), {}),
        }
        for label, (results, work) in cases.items():
            checks, _ = live.eval_prores(results, self.prores_work(**work))
            self.assertFalse(all(metrics.verdict(c) for c in checks.values()), label)

    def test_play_requires_apple_decoder_in_log(self):
        w = tmpdir(self)
        for f in ('hwplay.yuv', 'swplay.yuv'):
            (w / f).write_bytes(b'\0' * live.FRAME422 * 12)
        good = self.fake(extra={'play-apple': {'rc': 0, 'irq_delta': 3,
                                               'stderr': '[vd] Opening decoder prores_apr\n[vd] Selected codec'}})
        self.assertTrue(metrics.verdict(live.eval_play(good, w)[0]['prores-play']))
        for log in ('[vd] Opening decoder prores\n', '[vd] prores_apr\n[vd] Falling back to software decoding\n'):
            bad = self.fake(extra={'play-apple': {'rc': 0, 'irq_delta': 3, 'stderr': log}})
            self.assertFalse(metrics.verdict(live.eval_play(bad, w)[0]['prores-play']), log)

    def test_avd_bit_exact_required(self):
        w = tmpdir(self)
        r = {}
        for codec in live.AVD_CODECS:
            (w / f'sw-{codec}.yuv').write_bytes(b'\5' * live.FRAME420 * 24)
            (w / f'hw-{codec}.yuv').write_bytes(b'\5' * live.FRAME420 * 24)
            r[f'decode-apple-{codec}'] = {'rc': 0, 'irq_delta': 2}
        self.assertTrue(metrics.verdict(live.eval_avd(r, w)[0]['avd-decode']))
        raw = bytearray((w / 'hw-vp9.yuv').read_bytes())
        raw[-1] ^= 1
        (w / 'hw-vp9.yuv').write_bytes(raw)
        checks = live.eval_avd(r, w)[0]['avd-decode']
        self.assertFalse(metrics.verdict(checks))
        self.assertEqual([c['name'] for c in checks if not c['ok']], ['vp9:bit-exact'])

    def run_doc(self, build, passed, quality, packets):
        suite = live.prores_suite()
        # Supply consistent synthetic filter summaries before evaluating.
        # A failure must originate in an actual score, not a flipped verdict.
        r = self.fake()
        for name, avg, low in (('apple',50.5,50.0),('software',44.5,44.0),('decode','inf','inf')):
            data = quality.get(name,{})
            avg, low = data.get('psnr_avg',avg), data.get('psnr_min',low)
            ssim = 1.0 if avg=='inf' else .999
            r['quality-'+name]['stderr'] = (f'SSIM Y:{ssim} All:{ssim}\n'
                                            f'PSNR y:{avg} average:{avg} min:{low}\n')
        work = self.prores_work(mismatch=quality.get('decode',{}).get('psnr_avg','inf')!='inf')
        (work/'apr.packets').write_text(''.join(f'0, {i}, {i}, 1, 9, {h*32}\n'
                                                for i,h in enumerate(packets*6)))
        checks, measured = live._finite(live.eval_prores(r,work))
        self.assertEqual({k:metrics.verdict(v) for k,v in checks.items()},passed)
        irq = {c['name'].split(':')[0]:c['delta'] for rows in checks.values() for c in rows
               if 'delta' in c}
        jobs = {j.name:dict(rc=0,seconds=0.1,irq_delta=irq.get(j.name)) for j in suite.jobs}
        tools = {str(k).replace(str(Path.home()),'~'):v or 'a'*64 for k,v in suite.tools.items()}
        cap = cage.DEFAULT
        return {'schema':live.SCHEMA, 'mode': 'run', 'suite': 'prores', 'build': build,
                'verdict': 'pass' if all(passed.values()) else 'fail','exit':int(not all(passed.values())),
                'release':R58 if build=='58' else R79,'checks':checks,'passed':passed,
                'measured':measured,'slot':'example','jobs':jobs,'thermal_peak_c':50,'thermal_samples':8,
                'elapsed_s':4,'tools':tools,'nodes':{'enc':'/dev/video22','dec':'/dev/video11'},
                'limits':live.LIMITS,'containment':{'memory.max':cap['memory'],'memory.high':cap['high'],
                'memory.swap.max':0,'pids.max':cap['tasks'],'work':cap['work'],'shm':cap['shm']}}

    def test_incomplete_reports_cannot_compare(self):
        passed = {'prores-encode':True,'prores-decode':True}
        a,b = (self.run_doc(build,passed,{},['a','b']) for build in ('58','79'))
        self.assertEqual(live.compare(a,b)[1],0)
        for key in ('checks','jobs','measured','tools','limits','containment','nodes','passed'):
            for val in ({},None):
                with self.subTest(field=key,val=val):
                    self.assertEqual(live.compare(dict(a,**{key:val}),dict(b,**{key:val}))[1],2)
        for fields, val in (
                (['jobs','encode-apple','irq_delta'],True),
                (['jobs','decode-apple','irq_delta'],0),
                (['jobs','decode-software','rc'],False),
                (['checks','prores-encode',1,'delta'],0),
                (['checks','prores-encode',0,'name'],'unrelated'),
                (['checks','prores-encode',0,'ok'],False),
                (['checks','prores-decode',2,'frames'],13),
                (['containment','memory.max'],1<<40),
                (['containment','memory.swap.max'],1),
                (['containment','work'],False),
                (['tools',live.FFMPEG],'b'*64),
                (['thermal_peak_c'],70),
                (['thermal_samples'],0),
                (['nodes','dec'],'/dev/video22'),
                (['exit'],True),
                (['release'],R58),
                (['measured','quality','apple','psnr_min'],float('nan')),
                (['measured','quality','software'],{}),
                (['measured','quality','decode','ssim_y'],1.1),
                (['measured','apr_packets'],['a'*32])):
            with self.subTest(fields=fields):
                row=json.loads(json.dumps(b))
                obj=row
                for key in fields[:-1]:
                    obj=obj[key]
                obj[fields[-1]]=val
                self.assertEqual(live.compare(a,row)[1],2)

    def test_compare_runs(self):
        q = {'apple': {'psnr_avg': 45.0, 'psnr_min': 41.0}, 'decode': {'psnr_avg': 'inf', 'psnr_min': 'inf'}}
        base = self.run_doc('58', {'prores-encode': True, 'prores-decode': True}, q, ['a', 'b'])
        same = self.run_doc('79', {'prores-encode': True, 'prores-decode': True}, q, ['a', 'b'])
        res, code = live.compare(base, same)
        self.assertEqual((code, res['regressions']), (0, []))
        self.assertIn('ProRes encoder packets bit-identical across builds', res['known'])
        worse = self.run_doc('79', {'prores-encode': True, 'prores-decode': False},
                             {'apple': {'psnr_avg': 44.0, 'psnr_min': 41.0}, 'decode': {'psnr_avg': 60, 'psnr_min': 44}},
                             ['a', 'c'])
        res, code = live.compare(base, worse)
        self.assertEqual(code, 1)
        self.assertEqual(len(res['regressions']), 4)  # decode fails, apple avg drop, decode avg and min below inf
        res, code = live.compare(base, {**same, 'suite': 'ave'})
        self.assertEqual(code, 2)
        res, code = live.compare(base, {**same, 'verdict': 'refused'})
        self.assertEqual(code, 2)


CONTROL_MONITOR = None


def control_setup(case):
    if CONTROL_MONITOR is None:
        case.skipTest('integration needs an attended, isolated control')
    cage.verify(private_pid=True)
    guard.need(Path('/usr/bin/bwrap').is_file(), 'bubblewrap unavailable')
    case.monitor = CONTROL_MONITOR
    guard.need(case.monitor.sample() < guard.START_MAX_C, 'control above start temperature')
    case.work = tmpdir(case)


class Sandbox(unittest.TestCase):
    """Starts bubblewrap with no device: proves the camera and other engines are not visible."""

    def setUp(self):
        control_setup(self)

    def test_no_device_nodes_visible(self):
        for sysfs in (False, True):
            out = self.work / f'ls-{sysfs}.txt'
            rc, tail, _ = guard.run(guard.bwrap(['/usr/bin/ls', '-1', '/dev'], [], self.work, sysfs=sysfs),
                                    self.monitor, cwd=self.work, timeout=10, stdout_path=out)
            self.assertEqual(rc, 0, tail)
            names = out.read_text().split()
            self.assertTrue(names)
            self.assertFalse([n for n in names if n.startswith(('video', 'media', 'snd', 'dri', 'mem', 'v4l'))])

    def test_no_network_and_private_home(self):
        rc, tail, _ = guard.run(guard.bwrap(['/usr/bin/sh', '-c', 'test "$HOME" = /work && ! test -e /home'],
                                            [], self.work), self.monitor, cwd=self.work, timeout=10)
        self.assertEqual(rc, 0, tail)

    def test_deadline_kills_group(self):
        before = cage.members()
        # Match the real launcher's separate session. Require both sleeps to have
        # started, so a failed sandbox launch cannot count as a successful stop.
        marker = self.work/'started'
        argv = guard.bwrap(['/usr/bin/sh', '-c',
                            'sleep 30 & a=$!; sleep 30 & b=$!; '
                            'kill -0 "$a" "$b" && printf started > /work/started && wait'],
                           [], self.work)
        with self.assertRaises(guard.Deadline):
            guard.run(argv, self.monitor, cwd=self.work, timeout=1)
        with marker.open('rb') as stream:
            self.assertEqual(stream.read(8), b'started')
        self.assertEqual(cage.members(), before, 'deadline left media tasks behind')


class SoftwarePath(unittest.TestCase):
    """Run every device-free job of the live suites on generated patterns, then feed the
    software results in place of the engine's: the checks must pass only with engine interrupts."""

    def setUp(self):
        control_setup(self)
        guard.need(all(Path(x).is_file() for x in (live.FFMPEG, live.MPV)), 'missing reference tools')

    def run_jobs(self, suite, substitute):
        results = {}
        for job in suite.jobs:
            if job.name in substitute:
                src, dst = substitute[job.name]
                with live.bounded.regular(self.work/src,live.bounded.FILE,
                                          exact=job.raw[1] if job.raw else None):
                    pass
                shutil.copyfile(self.work / src, self.work / dst)
                results[job.name] = {'rc': 0, 'stderr': '', 'irq_delta': 0}
                continue
            if job.devices or not job.sandbox:
                continue
            if not all(live._ran(results, n) for n in job.needs):
                results[job.name] = {'rc': None}
                continue
            rc, tail, _ = guard.run(guard.bwrap(job.argv, [], self.work, job.extra_ro, job.env), self.monitor,
                                    cwd=self.work, timeout=20,
                                    file_limit=job.raw[1]+1 if job.raw else live.bounded.FILE,
                                    stdout_path=self.work / job.stdout if job.stdout else None)
            results[job.name] = {'rc': rc, 'stderr': tail}
            self.assertEqual(rc, 0, f'{job.name}: {tail[-400:]}')
            live.finished(job,self.work,results[job.name])
        return results

    def test_play_software_stand_in(self):
        results=self.run_jobs(software_play(),{})
        self.assertEqual(set(results),{'source','play-apple','decode-software','quality-play'})
        checks, measured=live.eval_play(results,self.work)
        self.assertEqual([c['name'] for c in checks['prores-play'] if not c['ok']],
                         ['play-apple:engine-interrupts','decoder-selected'])
        self.assertTrue(measured['play_bit_exact'])
        self.assertIsNone(measured['play_first_mismatch'])

    def test_prores_software_stand_in(self):
        suite = live.prores_suite()
        r = self.run_jobs(suite, {'encode-apple': ('ks.mov', 'apr.mov'), 'decode-apple': ('sw.yuv', 'hw.yuv')})
        # The jobs that depend on the stand-ins ran in order after them.
        for name in ('probe-apple', 'packets-apple', 'quality-apple', 'quality-software', 'quality-decode'):
            self.assertEqual(r[name]['rc'], 0, name)
        checks, m = live.eval_prores(r, self.work)
        failing = {f: [c['name'] for c in cs if not c['ok']] for f, cs in checks.items()}
        self.assertEqual(failing, {'prores-encode': ['encode-apple:engine-interrupts'],
                                   'prores-decode': ['decode-apple:engine-interrupts']}, checks)
        self.assertTrue(m['decode_bit_exact'])
        for name in ('encode-apple', 'decode-apple'):
            r[name]['irq_delta'] = 1
        checks, _ = live.eval_prores(r, self.work)
        self.assertTrue(all(metrics.verdict(c) for c in checks.values()), checks)

    def test_ave_software_stand_in(self):
        r = self.run_jobs(live.ave_suite(), {'encode-apple': ('x264.h264', 'ave.h264')})
        checks, m = live.eval_ave(r, self.work)
        self.assertEqual([c['name'] for c in checks['ave-h264'] if not c['ok']], ['encode-apple:engine-interrupts'])
        self.assertGreater(m['quality']['software']['psnr_avg'], live.LIMITS['ave_psnr_avg_db'])


CONTROLS = {
    '--software-play': ('SoftwarePath.test_play_software_stand_in',),
    '--contained': ('Sandbox.test_no_device_nodes_visible', 'Sandbox.test_no_network_and_private_home',
                    'Sandbox.test_deadline_kills_group', 'SoftwarePath.test_play_software_stand_in',
                    'SoftwarePath.test_prores_software_stand_in', 'SoftwarePath.test_ave_software_stand_in')
}


def verified_control(choice):
    """A stand-in can never publish an engine qualification. Refuse partial success."""
    global CONTROL_MONITOR
    names = CONTROLS[choice]
    limits = cage.verify(private_pid=True)
    with guard.lease():
        monitor = guard.Thermal()
        guard.need(monitor.sample() < guard.START_MAX_C, 'control above start temperature')
        cases = unittest.defaultTestLoader.loadTestsFromNames(names, sys.modules[__name__])
        guard.need(cases.countTestCases() == len(names), 'incomplete test selection')
        CONTROL_MONITOR = monitor
        try:
            r = unittest.TextTestRunner(failfast=True).run(cases)
        finally:
            CONTROL_MONITOR = None
        guard.need(r.testsRun == len(names) and r.wasSuccessful() and not r.skipped
                   and not r.expectedFailures and not r.unexpectedSuccesses, 'incomplete or failed control')
        monitor.sample()
        guard.need(cage.verify(private_pid=True) == limits, 'control containment changed')
    cage.emit(dict(control=choice[2:], tests=r.testsRun, thermal_samples=monitor.samples,
                   peak_c=round(monitor.peak, 1), hardware_credit=False))
    return 0


def main():
    args = sys.argv[1:]
    try:
        if len(args) == 1 and args[0] in CONTROLS:
            cmd = cage.command([Path(__file__).resolve(), '--inside-control', args[0]])
            sys.exit(cage.run(cmd, control=args[0][2:], count=len(CONTROLS[args[0]])))
        if len(args) == 2 and args[0] == '--inside-control' and args[1] in CONTROLS:
            sys.exit(verified_control(args[1]))
    except (cage.Refusal, guard.GuardError, OSError) as exc:
        print('Stopped:',exc,file=sys.stderr)
        sys.exit(2)
    os.nice(19 - os.nice(0)) if os.nice(0) < 19 else None
    unittest.main(verbosity=1)


if __name__ == '__main__':
    main()
