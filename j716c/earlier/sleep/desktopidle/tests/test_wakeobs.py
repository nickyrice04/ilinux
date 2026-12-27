#!/usr/bin/env python3
"""Synthetic, CPU-only tests for tools/wakeobs.py.  Every input is a fixture
tree in a temporary directory; nothing live is read.  WAKEOBS=<path> tests a
different copy of the tool (the mutants in mutate.sh use it)."""

import builtins
import importlib.util
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.environ.get('WAKEOBS') or os.path.join(HERE, '..', 'tools', 'wakeobs.py')
spec = importlib.util.spec_from_file_location('wakeobs', TOOL)
W = importlib.util.module_from_spec(spec)
spec.loader.exec_module(W)

SECRET_COMMS = ('secret-browser', 'private-notes')
ADDRS = ('2302600000', '2302e00000', '48ae08000', '302e08000', '419608000', '28c608000')

INTERRUPTS = """\
           CPU0       CPU1       CPU2       CPU3
 11:       9000        100          0          5     AIC  1196 Level     2302600000.mailbox-recv
 12:          0          0          0          0     AIC  1195 Level     2302600000.mailbox-send
 13:        300          0          0          0     AIC  1198 Level     2302e00000.mailbox-recv
 14:         40          2          0          0     AIC  900 Level     48ae08000.mailbox-recv
 15:          7          0          0          0     AIC  901 Level     302e08000.mailbox-recv
 16:         11          0          0          0     AIC  902 Level     419608000.mailbox-recv
 17:          5          0          0          0     AIC  903 Level     28c608000.mailbox-recv
 18:          1          0          0          0     AIC  904 Level     7ff000000.mailbox-recv
 19:        500        500        500        500     AIC  905 Level     nvme-something
IPI0:      1000       1000       1000       1000       Rescheduling interrupts
IPI1:        10         10         10         10       Function call interrupts
Err:          0
"""


def scaled_interrupts(factor):
    """The same table with every mailbox count multiplied by factor."""
    out = []
    for i, line in enumerate(INTERRUPTS.splitlines()):
        if i and 'mailbox' in line:
            parts = line.split()
            head = [parts[0]] + [str(int(x) * factor) for x in parts[1:5]] + parts[5:]
            out.append(' '.join(head))
        else:
            out.append(line)
    return '\n'.join(out) + '\n'


class Tree:
    """A fixture device tree and /proc."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix='wakeobs-test-')
        self.dt = os.path.join(self.root, 'dt')
        self.proc = os.path.join(self.root, 'proc')
        os.makedirs(self.dt)
        os.makedirs(self.proc)
        self.next_ph = 1

    def close(self):
        shutil.rmtree(self.root)

    def node(self, path, **props):
        d = os.path.join(self.dt, path)
        os.makedirs(d, exist_ok=True)
        for k, v in props.items():
            k = k.replace('_', '-').replace('HASH', '#')
            with open(os.path.join(d, k), 'wb') as f:
                f.write(v)
        return d

    def mailbox(self, path, cells=None):
        ph = self.next_ph
        self.next_ph += 1
        props = {'phandle': struct.pack('>I', ph), 'compatible': b'apple,asc-mailbox-v4\0'}
        if cells is not None:
            props['HASHmbox_cells'] = struct.pack('>I', cells)
        self.node(path, **props)
        return ph

    def consumer(self, path, compatible, cells):
        self.node(path, compatible=b'\0'.join(c.encode() for c in compatible) + b'\0',
                  mboxes=struct.pack('>%dI' % len(cells), *cells))

    def standard_dt(self):
        g0 = self.mailbox('soc/mailbox@2302600000')
        g1 = self.mailbox('soc/mailbox@2302e00000')
        d0 = self.mailbox('soc/mailbox@48ae08000')
        e0 = self.mailbox('soc/mailbox@302e08000')
        n0 = self.mailbox('soc/mailbox@419608000')
        s0 = self.mailbox('soc/mailbox@28c608000', cells=1)
        orphan = self.mailbox('soc/mailbox@7ff000000')   # nobody's mailbox
        self.consumer('soc/gpu@2300000000', ['apple,agx-g17c', 'apple,agx'], [g0, g1])
        self.consumer('soc/dcp@48a000000', ['apple,t6050-dcp', 'apple,dcp'], [d0])
        self.consumer('soc/dcp@302000000', ['apple,t6050-dcpext', 'apple,dcpext'], [e0])
        self.consumer('soc/nvme@419000000', ['apple,t6050-nvme-ans2'], [n0])
        # #mbox-cells = 1: the argument cell must be skipped, not read as a phandle.
        self.consumer('soc/smc@28c000000', ['apple,t6050-smc'], [s0, orphan])

    def proc_files(self, uptime, interrupts, intr, ctxt):
        with open(os.path.join(self.proc, 'uptime'), 'w') as f:
            f.write('%.2f 1000.00\n' % uptime)
        with open(os.path.join(self.proc, 'interrupts'), 'w') as f:
            f.write(interrupts)
        with open(os.path.join(self.proc, 'stat'), 'w') as f:
            f.write('cpu  1 2 3 4\nintr %d 0 0 5\nctxt %d\nbtime 1\n' % (intr, ctxt))

    def process(self, pid, comm, fds):
        """fds: {fd: (target, fdinfo text or None)}"""
        p = os.path.join(self.proc, str(pid))
        os.makedirs(os.path.join(p, 'fd'), exist_ok=True)
        os.makedirs(os.path.join(p, 'fdinfo'), exist_ok=True)
        with open(os.path.join(p, 'comm'), 'w') as f:
            f.write(comm + '\n')
        for fd, (target, info) in fds.items():
            os.symlink(target, os.path.join(p, 'fd', str(fd)))
            if info is not None:
                with open(os.path.join(p, 'fdinfo', str(fd)), 'w') as f:
                    f.write(info)


def fdinfo(client, render_ns, compute_ns=None, driver='asahi'):
    s = 'pos:\t0\nflags:\t02100002\nmnt_id:\t26\ndrm-driver:\t%s\ndrm-client-id:\t%d\n' % (driver, client)
    s += 'drm-engine-render:\t%d ns\n' % render_ns
    if compute_ns is not None:
        s += 'drm-engine-compute:\t%d ns\n' % compute_ns
    s += 'drm-engine-capacity-render:\t1\ndrm-total-memory:\t100 KiB\n'
    return s


class WakeObsTests(unittest.TestCase):
    def setUp(self):
        self.t = Tree()
        self.t.standard_dt()

    def tearDown(self):
        self.t.close()

    def test_interrupts_sum_cpus_and_keep_names(self):
        self.t.proc_files(10, INTERRUPTS, 1, 1)
        irqs = W.read_interrupts(self.t.proc)
        self.assertEqual(irqs['2302600000.mailbox-recv'], 9105)
        self.assertEqual(irqs['2302600000.mailbox-send'], 0)
        self.assertEqual(irqs['48ae08000.mailbox-recv'], 42)
        self.assertEqual(irqs['nvme-something'], 2000)

    def test_mailbox_roles_from_device_tree(self):
        roles = W.mailbox_roles(self.t.dt)
        self.assertEqual(roles[('mailbox', 0x2302600000)], 'gpu')
        self.assertEqual(roles[('mailbox', 0x2302e00000)], 'gpu')
        self.assertEqual(roles[('mailbox', 0x48ae08000)], 'dcp')
        self.assertEqual(roles[('mailbox', 0x302e08000)], 'dcpext')
        self.assertEqual(roles[('mailbox', 0x419608000)], 'other')
        self.assertEqual(roles[('mailbox', 0x28c608000)], 'other')

    def test_mbox_cells_argument_is_skipped(self):
        # smc's mboxes is <s0 arg>; with #mbox-cells = 1 the second cell is an
        # argument that happens to equal the orphan mailbox's phandle.  It must
        # not be read as a phandle, so the orphan stays unowned.
        roles = W.mailbox_roles(self.t.dt)
        self.assertNotIn(('mailbox', 0x7ff000000), roles)
        self.assertEqual(len(roles), 6)

    def test_role_rules(self):
        self.assertEqual(W.role_of(['apple,agx-g17c']), 'gpu')
        self.assertEqual(W.role_of(['apple,t6050-dcp', 'apple,dcp']), 'dcp')
        self.assertEqual(W.role_of(['apple,t6050-dcpext']), 'dcpext')
        self.assertEqual(W.role_of(['apple,dcpext']), 'dcpext')
        self.assertEqual(W.role_of(['apple,t6050-sep']), 'other')
        self.assertEqual(W.role_of([]), 'other')

    def test_totals_by_role_and_unmapped(self):
        self.t.proc_files(10, INTERRUPTS, 1, 1)
        totals, lines, unmapped = W.mailbox_totals(W.read_interrupts(self.t.proc),
                                                   W.mailbox_roles(self.t.dt))
        self.assertEqual(totals, {'gpu': 9405, 'dcp': 42, 'dcpext': 7, 'other': 17})
        self.assertEqual(lines, {'gpu': 2, 'dcp': 1, 'dcpext': 1, 'other': 3})
        self.assertEqual(unmapped, 1)

    def test_diff_rates(self):
        self.t.proc_files(100.0, INTERRUPTS, 1000, 5000)
        a = W.snapshot(dt=self.t.dt, proc=self.t.proc)
        self.t.proc_files(110.0, scaled_interrupts(3), 1600, 9000)
        b = W.snapshot(dt=self.t.dt, proc=self.t.proc)
        d = W.diff(a, b)
        self.assertAlmostEqual(d['seconds'], 10.0)
        self.assertAlmostEqual(d['mailbox_per_s']['gpu'], 9405 * 2 / 10)
        self.assertAlmostEqual(d['mailbox_per_s']['dcp'], 42 * 2 / 10)
        self.assertAlmostEqual(d['mailbox_per_s']['dcpext'], 7 * 2 / 10)
        self.assertAlmostEqual(d['mailbox_per_s']['other'], 17 * 2 / 10)
        self.assertAlmostEqual(d['stat_per_s']['intr'], 60.0)
        self.assertAlmostEqual(d['stat_per_s']['ctxt'], 400.0)
        self.assertAlmostEqual(d['gpu_per_display_message'], 9405 / 49)
        self.assertIn('1 mailbox lines have no device-tree owner and count as other', d['notes'])

    def test_diff_rejects_other_boot(self):
        self.t.proc_files(100.0, scaled_interrupts(2), 1, 1)
        a = W.snapshot(dt=self.t.dt, proc=self.t.proc)
        self.t.proc_files(50.0, INTERRUPTS, 1, 1)
        b = W.snapshot(dt=self.t.dt, proc=self.t.proc)
        with self.assertRaises(ValueError):
            W.diff(a, b)
        b['uptime'] = 150.0     # later clock, smaller counters: still another boot
        with self.assertRaises(ValueError):
            W.diff(a, b)

    def test_no_display_traffic_ratio_is_none(self):
        no_disp = '\n'.join(l for l in INTERRUPTS.splitlines()
                            if '48ae08000' not in l and '302e08000' not in l) + '\n'
        self.t.proc_files(1.0, no_disp, 1, 1)
        a = W.snapshot(dt=self.t.dt, proc=self.t.proc)
        self.t.proc_files(2.0, no_disp, 1, 1)
        b = W.snapshot(dt=self.t.dt, proc=self.t.proc)
        self.assertIsNone(W.diff(a, b)['gpu_per_display_message'])

    def make_clients(self, scale):
        t = self.t
        for pid in list(os.listdir(t.proc)):
            if pid.isdigit():
                shutil.rmtree(os.path.join(t.proc, pid))
        t.process(100, 'Hyprland', {5: ('/dev/dri/card1', fdinfo(1, 1000 * scale)),
                                    6: ('/dev/dri/renderD128', fdinfo(2, 4000000 * scale))})
        t.process(150, 'quickshell', {9: ('/dev/dri/renderD128', fdinfo(3, 2000000 * scale))})
        # A child that inherited the compositor's render node: same client.
        t.process(300, SECRET_COMMS[1], {4: ('/dev/dri/renderD128', fdinfo(2, 4000000 * scale))})
        t.process(200, SECRET_COMMS[0], {3: ('/dev/dri/renderD128', fdinfo(7, 9000000 * scale, 5 * scale)),
                                         4: ('/dev/null', None),
                                         8: ('socket:[123]', None)})
        # An unreadable fdinfo (another user's process) is skipped.
        t.process(400, 'Xwayland', {3: ('/dev/dri/renderD128', None)})
        if scale > 1:   # a client that appears during the window
            t.process(500, 'other-app', {3: ('/dev/dri/renderD128', fdinfo(11, 50))})

    def test_clients_roles_and_dedupe(self):
        self.make_clients(1)
        cl = {c['id']: c for c in W.drm_clients(self.t.proc)}
        self.assertEqual(sorted(cl), ['asahi:1', 'asahi:2', 'asahi:3', 'asahi:7'])
        self.assertEqual(cl['asahi:2']['role'], 'compositor')     # lowest pid owns it
        self.assertEqual(cl['asahi:3']['role'], 'shell')
        self.assertEqual(cl['asahi:7']['role'], 'other')
        self.assertEqual(cl['asahi:7']['engines'], {'render': 9000000, 'compute': 5})
        self.assertNotIn('capacity-render', cl['asahi:1']['engines'])

    def test_clients_diff(self):
        self.t.proc_files(100.0, INTERRUPTS, 1, 1)
        self.make_clients(1)
        a = W.snapshot(clients=True, dt=self.t.dt, proc=self.t.proc)
        self.t.proc_files(102.0, INTERRUPTS, 1, 1)
        self.make_clients(3)
        b = W.snapshot(clients=True, dt=self.t.dt, proc=self.t.proc)
        d = W.diff(a, b)
        c = d['clients']
        self.assertEqual(c['compositor']['clients'], 2)
        self.assertAlmostEqual(c['compositor']['busy_ms_per_s']['render'], (2000 + 8000000) / 1e6 / 2)
        self.assertAlmostEqual(c['shell']['busy_ms_per_s']['render'], 4000000 / 1e6 / 2)
        self.assertAlmostEqual(c['other']['busy_ms_per_s']['render'], 18000000 / 1e6 / 2)
        self.assertEqual(c['xwayland']['clients'], 0)
        self.assertEqual(d['clients_started'], 1)
        self.assertEqual(d['clients_ended'], 0)
        self.assertIn('DRM clients present in both snapshots', W.render(d))

    def test_output_is_private(self):
        self.t.proc_files(100.0, INTERRUPTS, 1, 1)
        self.make_clients(1)
        a = W.snapshot(clients=True, dt=self.t.dt, proc=self.t.proc)
        self.t.proc_files(101.0, scaled_interrupts(2), 2, 2)
        self.make_clients(3)
        b = W.snapshot(clients=True, dt=self.t.dt, proc=self.t.proc)
        d = W.diff(a, b)
        blob = json.dumps([a, b, d]) + W.render(d)
        for s in SECRET_COMMS + ADDRS + ('Hyprland', 'quickshell', 'Xwayland', 'renderD128', 'card1', '/dev/'):
            self.assertNotIn(s, blob)
        for pid in ('"100"', '"150"', '"200"', '"300"', ' 200 ', ' 300 '):
            self.assertNotIn(pid, blob)

    def test_never_opens_outside_fixture(self):
        self.t.proc_files(100.0, INTERRUPTS, 1, 1)
        self.make_clients(1)
        opened = []
        real_open = builtins.open

        def spy(path, *a, **k):
            opened.append(os.fspath(path))
            return real_open(path, *a, **k)
        builtins.open = spy
        try:
            W.snapshot(clients=True, dt=self.t.dt, proc=self.t.proc)
        finally:
            builtins.open = real_open
        self.assertTrue(opened)
        for p in opened:
            self.assertTrue(p.startswith(self.t.root), p)
            self.assertNotIn('/fd/', p)       # fds are only readlink()ed
            self.assertNotIn('cmdline', p)

    def test_run_waits_once_and_writes_three_files(self):
        self.t.proc_files(100.0, INTERRUPTS, 1, 1)
        calls = []
        old = (W.DT, W.PROC, W.time.sleep)
        W.DT, W.PROC = self.t.dt, self.t.proc

        def fake_sleep(s):
            calls.append(s)
            self.t.proc_files(160.0, scaled_interrupts(2), 61, 61)
        W.time.sleep = fake_sleep
        out = os.path.join(self.t.root, 'out')
        os.makedirs(out)
        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                rc = W.main(['run', '--seconds', '60', '--out-dir', out])
        finally:
            W.DT, W.PROC, W.time.sleep = old
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [60.0])
        self.assertEqual(len(os.listdir(out)), 3)
        self.assertIn('60.0 s window', buf.getvalue())
        self.assertIn('%.1f /s' % (9405 / 60), buf.getvalue())

    def test_run_bounds(self):
        # Out-of-range waits are refused before any snapshot or sleep; the
        # fixture paths and a failing sleep keep a broken bound from reading
        # live files or hanging.
        self.t.proc_files(100.0, INTERRUPTS, 1, 1)
        saved = (W.DT, W.PROC, W.time.sleep)
        W.DT, W.PROC = self.t.dt, self.t.proc

        def no_sleep(s):
            raise AssertionError('slept for an out-of-range window')
        W.time.sleep = no_sleep
        try:
            for bad in ('0', '0.5', '4000'):
                with self.assertRaises(SystemExit) as cm, redirect_stdout(io.StringIO()):
                    sys.stderr, err = io.StringIO(), sys.stderr
                    try:
                        W.main(['run', '--seconds', bad])
                    finally:
                        sys.stderr = err
                self.assertEqual(cm.exception.code, 2)
        finally:
            W.DT, W.PROC, W.time.sleep = saved

    def test_snap_and_diff_cli(self):
        old = (W.DT, W.PROC)
        W.DT, W.PROC = self.t.dt, self.t.proc
        fa = os.path.join(self.t.root, 'a.json')
        fb = os.path.join(self.t.root, 'b.json')
        try:
            self.t.proc_files(10.0, INTERRUPTS, 1, 1)
            self.assertEqual(W.main(['snap', '--out', fa]), 0)
            self.t.proc_files(20.0, scaled_interrupts(2), 11, 11)
            self.assertEqual(W.main(['snap', '--out', fb]), 0)
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(W.main(['diff', fa, fb, '--json']), 0)
        finally:
            W.DT, W.PROC = old
        d = json.loads(buf.getvalue())
        self.assertAlmostEqual(d['mailbox_per_s']['gpu'], 940.5)
        self.assertNotIn('clients', d)


if __name__ == '__main__':
    unittest.main()
