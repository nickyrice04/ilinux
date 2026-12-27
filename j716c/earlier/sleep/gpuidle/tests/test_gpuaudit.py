# SPDX-License-Identifier: MIT
"""Tests for tools/gpuaudit.py on a fake device tree, sysfs, /proc and /dev.

The fixture mirrors what this J716c showed read-only on 2026-12-21 (build 58):
gfx (0xed) under afr (0x149) and gpx (0x14a), the GPU and both GFX mailboxes on
gfx, the PMP's pmp-gfx report entry on gfx with no referrer, Hyprland and
Xwayland on the display card and the GPU render node.
"""

import builtins
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.environ.get('GPUAUDIT') or os.path.join(HERE, '..', 'tools', 'gpuaudit.py')


def load():
    spec = importlib.util.spec_from_file_location('gpuaudit_under_test', PATH)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


G = load()

BOOT_LOG = [
    'apple-pmgr-pwrstate 2300e80000.power-management:power-controller@100: '
    'always-on domain afr is off at boot, turning it on',
    'apple-pmgr-pwrstate 2300e80000.power-management:power-controller@110: '
    'always-on domain gfx is off at boot, turning it on',
    'aurora 2302600000.gpu: GPU firmware: 27.2 (26B123), G17C',
    'aurora 2302600000.gpu: GPU idle power-off delay: 2 ms',
    '[drm] Initialized aurora 1.0.0 for 2302600000.gpu on minor 0',
]


def u32(*v):
    return b''.join(x.to_bytes(4, 'big') for x in v)


class Tree:
    """A fake /sys/firmware/devicetree/base, /sys, /proc and /dev."""

    def __init__(self):
        self.top = tempfile.mkdtemp(prefix='gpuaudit-')
        self.dt = os.path.join(self.top, 'dt')
        self.sys = os.path.join(self.top, 'sys')
        self.proc = os.path.join(self.top, 'proc')
        self.dev = os.path.join(self.top, 'dev')
        for d in (self.dt, self.sys, self.proc, self.dev):
            os.makedirs(d)

    def node(self, path, **props):
        p = os.path.join(self.dt, path.strip('/'))
        os.makedirs(p, exist_ok=True)
        for k, v in props.items():
            k = k.replace('__', ',').replace('_', '-')
            if k.startswith('-'):            # '#power-domain-cells'
                k = '#' + k[1:]
            if isinstance(v, str):
                v = v.encode() + b'\0'
            elif isinstance(v, (list, tuple)) and v and isinstance(v[0], str):
                v = b''.join(s.encode() + b'\0' for s in v)
            elif v is True:
                v = b''
            with open(os.path.join(p, k), 'wb') as fh:
                fh.write(v)
        return p

    def rm(self, path, prop):
        os.unlink(os.path.join(self.dt, path.strip('/'), prop))

    def device(self, name, dtpath, driver=None, rpm='active', active=1000, susp=0):
        d = os.path.join(self.sys, 'bus/platform/devices', name)
        os.makedirs(os.path.join(d, 'power'), exist_ok=True)
        os.symlink(os.path.join(self.dt, dtpath.strip('/')), os.path.join(d, 'of_node'))
        if driver:
            drv = os.path.join(self.sys, 'bus/platform/drivers', driver)
            os.makedirs(drv, exist_ok=True)
            os.symlink(drv, os.path.join(d, 'driver'))
        for f, v in (('runtime_status', rpm), ('runtime_active_time', str(active)),
                     ('runtime_suspended_time', str(susp)), ('control', 'auto')):
            with open(os.path.join(d, 'power', f), 'w') as fh:
                fh.write(v + '\n')

    def unbind(self, name):
        os.unlink(os.path.join(self.sys, 'bus/platform/devices', name, 'driver'))

    def rpm(self, name, status):
        with open(os.path.join(self.sys, 'bus/platform/devices', name, 'power',
                               'runtime_status'), 'w') as fh:
            fh.write(status + '\n')

    def process(self, pid, comm, *targets):
        fd = os.path.join(self.proc, str(pid), 'fd')
        os.makedirs(fd, exist_ok=True)
        with open(os.path.join(self.proc, str(pid), 'comm'), 'w') as fh:
            fh.write(comm + '\n')
        for i, t in enumerate(targets):
            os.symlink(t, os.path.join(fd, str(3 + i)))

    def drm(self, link, node):
        d = os.path.join(self.dev, 'dri', 'by-path')
        os.makedirs(d, exist_ok=True)
        os.symlink('../' + node, os.path.join(d, link))

    def text(self, rel, s):
        p = os.path.join(self.top, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w') as fh:
            fh.write(s)
        return p

    def close(self):
        shutil.rmtree(self.top)


GPU = 'soc@2300000000/gpu@2302600000'
MB0 = 'soc@2300000000/mailbox@2302600000'
MB1 = 'soc@2300000000/mailbox@2302e00000'
PMGR = 'soc@2300000000/power-management@2300e80000'
GPX, AFR, GFX = PMGR + '/power-controller@0', PMGR + '/power-controller@100', \
    PMGR + '/power-controller@110'
REPORT = 'soc@200000000/pmp-report@284240000'

INTERRUPTS = """           CPU0       CPU1
 99:     735029     154860   AIC2 68336 Level     2302600000.mailbox-recv
100:          0          0   AIC2 68333 Level     2302600000.mailbox-send
101:       7539        890   AIC2 68340 Level     2302e00000.mailbox-recv
102:          0          0   AIC2 68337 Level     2302e00000.mailbox-send
"""


def j716c():
    t = Tree()
    pd = {'_power_domain_cells': u32(0)}
    t.node(PMGR, compatible=['apple,t6050-pmgr', 'syscon'], status='okay')
    t.node(GPX, label='gpx', status='okay', apple__always_on=True,
           phandle=u32(0x14a), **pd)
    t.node(AFR, label='afr', status='okay', apple__always_on=True,
           apple__min_state=u32(0), phandle=u32(0x149), **pd)
    t.node(GFX, label='gfx', status='okay', apple__always_on=True,
           apple__min_state=u32(0), power_domains=u32(0x149, 0x14a),
           phandle=u32(0xed), **pd)
    t.node(GPU, compatible=['apple,agx-g17c', 'apple,agx-g17s'], status='okay',
           power_domains=u32(0xed))
    t.node(MB0, compatible='apple,t6050-j775d-ascwrap-v6', status='okay',
           power_domains=u32(0xed))
    t.node(MB1, compatible='apple,t6050-j775d-ascwrap-v6', status='okay',
           power_domains=u32(0xed))
    t.node(REPORT, compatible='apple,t6050-pmp-v2-report', status='okay')
    t.node(REPORT + '/report@f', compatible=['apple,t6050-pmp-v2-report-entry',
                                             'apple,t6000-pmp-v2-report-entry'],
           label='pmp-gfx', power_domains=u32(0xed), phandle=u32(0x300), **pd)
    t.node(REPORT + '/report@12', compatible=['apple,t6050-pmp-v2-report-entry'],
           label='pmp-dispint', apple__always_on=True, phandle=u32(0x301), **pd)
    t.device('2302600000.gpu', GPU, driver='aurora', rpm='unsupported', active=0)
    t.device('2302600000.mailbox', MB0, driver='apple-mailbox', active=60734991, susp=1724)
    t.device('2302e00000.mailbox', MB1, driver='apple-mailbox', active=60734994, susp=1724)
    t.device('2300e80000.power-management:power-controller@110', GFX,
             driver='apple-pmgr-pwrstate')
    t.text('proc/interrupts', INTERRUPTS)
    t.text('proc/uptime', '60961.26 1000.00\n')
    t.drm('platform-2302600000.gpu-card', 'card0')
    t.drm('platform-2302600000.gpu-render', 'renderD128')
    t.drm('platform-display-subsystem-card', 'card1')
    t.process(1085, 'Hyprland', '/dev/dri/card1', '/dev/dri/renderD128', '/dev/null')
    t.process(1166, 'Xwayland', '/dev/dri/card1', '/dev/dri/renderD128')
    t.process(2000, 'chromium', '/dev/dri/renderD128')
    t.process(3000, 'bash', '/dev/pts/0')
    t.klog = t.text('klog.txt', '\n'.join(BOOT_LOG) + '\n')
    return t


def run(t, log=None):
    klog = t.klog if log is None else t.text('klog2.txt', '\n'.join(log) + '\n')
    f = G.collect(root=t.dt, sysfs=t.sys, proc=t.proc, dev=t.dev, klog=klog)
    return f, G.classify(f)


def row(c, label):
    return next(r for r in c['domains'] if r['label'] == label)


class Baseline(unittest.TestCase):
    def setUp(self):
        self.t = j716c()

    def tearDown(self):
        self.t.close()

    def test_chain_and_floors(self):
        f, c = run(self.t)
        self.assertEqual([d['label'] for d in f['domains']], ['gfx', 'afr', 'gpx'])
        self.assertEqual(f['gpu_device'], '2302600000.gpu')
        self.assertEqual(row(c, 'gfx')['verdict'], 'required; hardware may power-gate it when idle')
        self.assertEqual(row(c, 'afr')['verdict'], 'required; hardware may power-gate it when idle')
        self.assertEqual(row(c, 'gpx')['verdict'],
                         'required; idle floor not set by the DT (root read needed)')
        self.assertEqual(c['leaks'], [])
        self.assertEqual(c['floor_unknown'], ['gpx'])

    def test_holders(self):
        _, c = run(self.t)
        gfx = row(c, 'gfx')['users']
        self.assertIn('2302600000.gpu (aurora, runtime PM disabled, so genpd counts it in use)',
                      gfx)
        self.assertIn('2302600000.mailbox (apple-mailbox, runtime-active)', gfx)
        self.assertIn('child domain report@f (state not visible without debugfs)', gfx)
        self.assertEqual(row(c, 'afr')['users'], ['child domain gfx (live)'])
        self.assertEqual(row(c, 'gpx')['users'], ['child domain gfx (live)'])

    def test_composition(self):
        _, c = run(self.t)
        comp = c['composition']
        self.assertTrue(comp['uses_gpu'])
        self.assertEqual(comp['display_servers_on_gpu'], ['Hyprland', 'Xwayland'])
        self.assertEqual(comp['gpu_client_processes'], 3)

    def test_pmp_not_told(self):
        _, c = run(self.t)
        self.assertEqual(c['pmp_reports'], [{
            'entry': 'pmp-gfx', 'path': '/' + REPORT + '/report@f', 'referrers': [],
            'pmp_told_about_gpu': False}])

    def test_irq_and_log(self):
        f, c = run(self.t)
        self.assertEqual(f['devices']['/' + MB0]['irq'],
                         {'2302600000.mailbox-recv': 889889, '2302600000.mailbox-send': 0})
        self.assertEqual(f['klog']['off_at_boot'], ['afr', 'gfx'])
        self.assertEqual(f['klog']['firmware'], '27.2 (26B123), G17C')
        self.assertEqual(f['uptime_s'], 60961.26)
        self.assertTrue(any(n.startswith('afr was off at boot: the boot chain hands it over')
                            for n in c['notes']))
        self.assertIn('GPU cores power off 2 ms after the last job (the firmware minimum)',
                      c['notes'])


class Failures(unittest.TestCase):
    def setUp(self):
        self.t = j716c()

    def tearDown(self):
        self.t.close()

    def test_unbound_gpu_leaves_a_leak(self):
        self.t.unbind('2302600000.gpu')
        for m in ('2302600000.mailbox', '2302e00000.mailbox'):
            self.t.rpm(m, 'suspended')
        _, c = run(self.t)
        self.assertEqual(c['leaks'], ['gfx', 'afr', 'gpx'])
        self.assertEqual(row(c, 'gfx')['verdict'], 'LEAK: held on with no user')

    def test_runtime_suspended_users_do_not_hold(self):
        for m in ('2302600000.gpu', '2302600000.mailbox', '2302e00000.mailbox'):
            self.t.rpm(m, 'suspended')
        _, c = run(self.t)
        self.assertIn('gfx', c['leaks'])

    def test_gpu_alone_holds_gfx(self):
        for m in ('2302600000.mailbox', '2302e00000.mailbox'):
            self.t.rpm(m, 'suspended')
        _, c = run(self.t)
        self.assertEqual(c['leaks'], [])
        self.assertTrue(row(c, 'gfx')['live'])

    def test_one_live_mailbox_holds_the_chain(self):
        self.t.unbind('2302600000.gpu')
        self.t.rpm('2302600000.mailbox', 'suspended')
        _, c = run(self.t)
        self.assertEqual(c['leaks'], [])
        self.assertEqual(row(c, 'afr')['users'], ['child domain gfx (live)'])

    def test_not_always_on_and_unused_is_not_a_leak(self):
        self.t.unbind('2302600000.gpu')
        for m in ('2302600000.mailbox', '2302e00000.mailbox'):
            self.t.rpm(m, 'suspended')
        self.t.rm(GFX, 'apple,always-on')
        _, c = run(self.t)
        self.assertEqual(row(c, 'gfx')['verdict'], 'no user')
        self.assertEqual(c['leaks'], ['afr', 'gpx'])

    def test_floor_rules(self):
        self.t.rm(GFX, 'apple,min-state')
        self.t.node(AFR, apple__no_auto_pm=True)
        _, c = run(self.t)
        self.assertEqual(row(c, 'gfx')['verdict'],
                         'required; idle floor not set by the DT (root read needed)')
        self.assertEqual(row(c, 'afr')['verdict'], 'required; auto-PM off: no idle gating')
        self.assertTrue(any(n.startswith('afr was off at boot and is forced on')
                            for n in c['notes']))

    def test_firmware_owned_floor(self):
        self.t.node(GPX, apple__firmware_owned=True)
        _, c = run(self.t)
        self.assertEqual(row(c, 'gpx')['verdict'], 'required; firmware-owned')

    def test_idle_hold_above_minimum(self):
        _, c = run(self.t, BOOT_LOG[:3] + ['aurora 2302600000.gpu: GPU idle power-off delay: 50 ms'])
        self.assertIn('GPU cores power off 50 ms after the last job '
                      '(held above the firmware minimum of 2 ms)', c['notes'])

    def test_pmp_entry_named_by_the_gpu(self):
        self.t.node(GPU, apple__pmp_report_entry=u32(0x300))
        _, c = run(self.t)
        self.assertEqual(c['pmp_reports'][0]['referrers'], ['/' + GPU])
        self.assertTrue(c['pmp_reports'][0]['pmp_told_about_gpu'])

    def test_compositor_without_gpu(self):
        shutil.rmtree(os.path.join(self.t.proc, '1085'))
        shutil.rmtree(os.path.join(self.t.proc, '1166'))
        self.t.process(1085, 'Hyprland', '/dev/dri/card1')
        _, c = run(self.t)
        self.assertFalse(c['composition']['uses_gpu'])
        self.assertEqual(c['composition']['display_servers'], ['Hyprland'])
        self.assertEqual(c['composition']['gpu_client_processes'], 1)

    def test_unknown_provider_stops_parsing(self):
        self.t.node(GPU, power_domains=u32(0x999, 0xed))
        f, c = run(self.t)
        self.assertEqual(f['domains'], [])
        self.assertEqual(c['leaks'], [])

    def test_missing_sources(self):
        shutil.rmtree(self.t.proc)
        shutil.rmtree(self.t.dev)
        os.makedirs(self.t.proc)
        f, c = run(self.t)
        self.assertEqual(f['drm_holders'], {})
        self.assertIsNone(f['uptime_s'])
        self.assertFalse(c['composition']['uses_gpu'])


class ReadOnly(unittest.TestCase):
    def test_no_writes_no_device_opens(self):
        t = j716c()
        try:
            before = {}
            for d, _, files in os.walk(t.top):
                for n in files:
                    p = os.path.join(d, n)
                    before[p] = os.lstat(p).st_mtime_ns
            opened = []
            real_open, real_osopen = builtins.open, os.open

            def spy_open(file, mode='r', *a, **k):
                opened.append((str(file), mode))
                return real_open(file, mode, *a, **k)

            def spy_osopen(path, flags, *a, **k):
                opened.append((str(path), 'os.open:%o' % flags))
                return real_osopen(path, flags, *a, **k)

            builtins.open, os.open = spy_open, spy_osopen
            try:
                run(t)
            finally:
                builtins.open, os.open = real_open, real_osopen
            self.assertTrue(opened)
            for p, mode in opened:
                self.assertFalse(any(ch in mode for ch in 'wax+'), (p, mode))
                self.assertFalse(p.startswith(t.dev) or p.startswith('/dev/'), p)
                self.assertNotIn('/drm/', p)
            after = {}
            for d, _, files in os.walk(t.top):
                for n in files:
                    p = os.path.join(d, n)
                    after[p] = os.lstat(p).st_mtime_ns
            self.assertEqual(before, after)
        finally:
            t.close()

    def test_facts_round_trip(self):
        t = j716c()
        saved = (G.DT, G.SYS, G.PROC, G.DEV)
        try:
            G.DT, G.SYS, G.PROC, G.DEV = t.dt, t.sys, t.proc, t.dev
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = G.main(['--json', '--klog', t.klog])
            self.assertEqual(rc, 0)
            snap = t.text('snap.json', buf.getvalue())
            live = json.loads(buf.getvalue())
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = G.main(['--facts', snap])
            self.assertEqual(rc2, 0)
            self.assertEqual(buf2.getvalue().strip(),
                             G.render(live['facts'], G.classify(live['facts'])))
            self.assertIn('summary: no GPU-die domain is held on without a user; '
                          'idle floor not visible for gpx', buf2.getvalue())
        finally:
            G.DT, G.SYS, G.PROC, G.DEV = saved
            t.close()


class Recorded(unittest.TestCase):
    """The kernel log lines recorded from this boot, if present."""

    def test_recorded_boot_log(self):
        p = os.path.join(HERE, '..', 'evidence', 'klog-gpu-boot0.txt')
        if not os.path.exists(p):
            self.skipTest('no recorded log')
        with open(p) as fh:
            k = G.parse_klog(fh.read().splitlines())
        self.assertEqual(k['off_at_boot'], ['afr', 'gfx'])
        self.assertEqual(k['idle_off_ms'], 2)
        self.assertEqual(k['firmware'], '27.2 (26B123), G17C')
        self.assertEqual(k['drm'], [{'driver': 'aurora', 'device': '2302600000.gpu',
                                     'minor': 0}])


if __name__ == '__main__':
    unittest.main()
