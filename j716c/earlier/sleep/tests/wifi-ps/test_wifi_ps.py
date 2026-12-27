#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests for idle/wifi-ps/eyelinux-wifi-ps: fake sysfs, fake iw, no root.

Run: python3 -I -B tests/wifi-ps/test_wifi_ps.py   (from summit/sleep)
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import sys
import tempfile
import unittest

# Never leave a __pycache__ next to the installed-file sources.
sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.environ.get('WIFIPS_SCRIPT') or os.path.join(HERE, '..', '..', 'idle', 'wifi-ps',
                                                        'eyelinux-wifi-ps')

loader = importlib.machinery.SourceFileLoader('wifips', SCRIPT)
spec = importlib.util.spec_from_loader('wifips', loader)
wifips = importlib.util.module_from_spec(spec)
loader.exec_module(wifips)

FAKE_IW = r'''#!{py} -I
import json, os, sys
d = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(d, 'iw-state.json')) as f:
    state = json.load(f)
with open(os.path.join(d, 'iw-calls.log'), 'a') as f:
    f.write(' '.join(sys.argv[1:]) + '\n')
a = sys.argv[1:]
if len(a) == 4 and a[0] == 'dev' and a[2:] == ['get', 'power_save']:
    if a[1] not in state or state[a[1]] == 'fail':
        sys.exit(237)
    print('Power save: ' + state[a[1]])
elif len(a) == 5 and a[0] == 'dev' and a[2:4] == ['set', 'power_save']:
    if state.get(a[1]) == 'fail' or state.get('_set_fails'):
        print('command failed: Operation not supported (-95)', file=sys.stderr)
        sys.exit(161)
    state[a[1]] = a[4]
    with open(os.path.join(d, 'iw-state.json'), 'w') as f:
        json.dump(state, f)
else:
    sys.exit(1)
'''


class WifiPsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.sysfs = os.path.join(t, 'sys')
        self.bin = os.path.join(t, 'bin')
        os.makedirs(self.bin)
        self.iw = os.path.join(self.bin, 'iw')
        with open(self.iw, 'w') as f:
            f.write(FAKE_IW.replace('{py}', sys.executable))
        os.chmod(self.iw, stat.S_IRWXU)
        self.conf = os.path.join(t, 'wifi-ps.conf')
        self.write_conf('POLICY=battery\n')
        self.supply('macsmc-ac', 'Mains', online='1')
        self.supply('macsmc-battery', 'Battery')
        self.netdev('wlp1s0f0', 'apple_centauri_t6050')
        self.netdev('eth0', 'r8169', wireless=False)
        self.iw_state({'wlp1s0f0': 'off'})
        self.root = False
        self._orig_is_root = wifips.is_root
        wifips.is_root = lambda: self.root

    def tearDown(self):
        wifips.is_root = self._orig_is_root
        self.tmp.cleanup()

    # fixtures
    def write_conf(self, text):
        with open(self.conf, 'w') as f:
            f.write(text)

    def supply(self, name, kind, online=None, scope=None):
        d = os.path.join(self.sysfs, 'class', 'power_supply', name)
        os.makedirs(d, exist_ok=True)
        for key, val in (('type', kind), ('online', online), ('scope', scope)):
            if val is not None:
                with open(os.path.join(d, key), 'w') as f:
                    f.write(val + '\n')

    def netdev(self, name, driver, wireless=True):
        d = os.path.join(self.sysfs, 'class', 'net', name)
        drv = os.path.join(self.sysfs, 'bus', 'pci', 'drivers', driver)
        os.makedirs(os.path.join(d, 'device'), exist_ok=True)
        os.makedirs(drv, exist_ok=True)
        os.symlink(drv, os.path.join(d, 'device', 'driver'))
        if wireless:
            os.makedirs(os.path.join(d, 'wireless'))

    def iw_state(self, st):
        with open(os.path.join(self.bin, 'iw-state.json'), 'w') as f:
            json.dump(st, f)

    def iw_now(self):
        with open(os.path.join(self.bin, 'iw-state.json')) as f:
            return json.load(f)

    def calls(self):
        p = os.path.join(self.bin, 'iw-calls.log')
        if not os.path.exists(p):
            return []
        with open(p) as f:
            return f.read().splitlines()

    def sets(self):
        return [c for c in self.calls() if ' set ' in c]

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        argv = ['eyelinux-wifi-ps', '--sysfs', self.sysfs, '--iw', self.iw, '--conf', self.conf]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = wifips.main(argv + list(args))
        return rc, out.getvalue(), err.getvalue()

    # power source detection
    def test_ac_online_is_external(self):
        self.assertTrue(wifips.on_external_power(self.sysfs))

    def test_battery_only(self):
        self.supply('macsmc-ac', 'Mains', online='0')
        self.assertFalse(wifips.on_external_power(self.sysfs))

    def test_usb_source_counts(self):
        self.supply('macsmc-ac', 'Mains', online='0')
        self.supply('tps6598x-source-psy-1-08', 'USB', online='1')
        self.assertTrue(wifips.on_external_power(self.sysfs))

    def test_device_scope_ignored(self):
        self.supply('macsmc-ac', 'Mains', online='0')
        self.supply('hid-mouse-battery', 'USB', online='1', scope='Device')
        self.assertFalse(wifips.on_external_power(self.sysfs))

    def test_no_battery_counts_as_powered(self):
        empty = os.path.join(self.tmp.name, 'empty')
        os.makedirs(os.path.join(empty, 'class', 'power_supply'))
        self.assertTrue(wifips.on_external_power(empty))

    # status is read-only
    def test_status_changes_nothing(self):
        self.supply('macsmc-ac', 'Mains', online='0')
        rc, out, _ = self.run_main('status')
        self.assertEqual(rc, 0)
        self.assertIn('apply would turn it on', out)
        self.assertEqual(self.sets(), [])
        self.assertEqual(self.iw_now()['wlp1s0f0'], 'off')

    def test_status_needs_no_root(self):
        rc, _, _ = self.run_main()
        self.assertEqual(rc, 0)

    # apply
    def test_apply_needs_root(self):
        rc, _, err = self.run_main('apply')
        self.assertEqual(rc, 2)
        self.assertIn('need root', err)
        self.assertEqual(self.calls(), [])

    def test_apply_on_battery_turns_on(self):
        self.root = True
        self.supply('macsmc-ac', 'Mains', online='0')
        rc, out, _ = self.run_main('apply')
        self.assertEqual(rc, 0)
        self.assertEqual(self.sets(), ['dev wlp1s0f0 set power_save on'])
        self.assertEqual(self.iw_now()['wlp1s0f0'], 'on')
        self.assertIn('off -> on', out)

    def test_apply_on_ac_turns_off(self):
        self.root = True
        self.iw_state({'wlp1s0f0': 'on'})
        rc, _, _ = self.run_main('apply')
        self.assertEqual(rc, 0)
        self.assertEqual(self.sets(), ['dev wlp1s0f0 set power_save off'])

    def test_apply_is_idempotent(self):
        self.root = True
        rc, out, _ = self.run_main('apply')
        self.assertEqual(rc, 0)
        self.assertEqual(self.sets(), [])
        self.assertIn('unchanged', out)

    def test_dry_run_changes_nothing_without_root(self):
        self.supply('macsmc-ac', 'Mains', online='0')
        rc, out, _ = self.run_main('apply', '--dry-run')
        self.assertEqual(rc, 0)
        self.assertIn('would run', out)
        self.assertEqual(self.sets(), [])

    def test_off_ignores_policy(self):
        self.root = True
        self.write_conf('POLICY=on\n')
        self.iw_state({'wlp1s0f0': 'on'})
        rc, _, _ = self.run_main('off')
        self.assertEqual(rc, 0)
        self.assertEqual(self.sets(), ['dev wlp1s0f0 set power_save off'])

    # policies
    def test_policy_leave(self):
        self.root = True
        self.write_conf('# comment\nPOLICY = leave  # trailing\n')
        self.supply('macsmc-ac', 'Mains', online='0')
        rc, _, _ = self.run_main('apply')
        self.assertEqual(rc, 0)
        self.assertEqual(self.sets(), [])

    def test_policy_on_and_off(self):
        self.root = True
        self.write_conf('POLICY=on\n')
        self.run_main('apply')
        self.assertEqual(self.iw_now()['wlp1s0f0'], 'on')
        self.write_conf('POLICY="off"\n')
        self.run_main('apply')
        self.assertEqual(self.iw_now()['wlp1s0f0'], 'off')

    def test_unknown_policy_refused(self):
        self.root = True
        self.write_conf('POLICY=sometimes\n')
        rc, _, err = self.run_main('apply')
        self.assertEqual(rc, 2)
        self.assertIn('unknown POLICY', err)
        self.assertEqual(self.calls(), [])

    def test_missing_conf_uses_defaults(self):
        self.root = True
        os.unlink(self.conf)
        self.supply('macsmc-ac', 'Mains', online='0')
        rc, _, _ = self.run_main('apply')
        self.assertEqual(rc, 0)
        self.assertEqual(self.iw_now()['wlp1s0f0'], 'on')

    # interface selection
    def test_other_driver_left_alone(self):
        self.root = True
        self.netdev('wlan9', 'iwlwifi')
        self.iw_state({'wlp1s0f0': 'off', 'wlan9': 'off'})
        self.supply('macsmc-ac', 'Mains', online='0')
        rc, out, _ = self.run_main('apply')
        self.assertEqual(rc, 0)
        self.assertEqual(self.sets(), ['dev wlp1s0f0 set power_save on'])
        self.assertIn('wlan9: driver iwlwifi not in DRIVERS', out)

    def test_named_iface_other_driver_refused(self):
        self.root = True
        self.netdev('wlan9', 'iwlwifi')
        self.iw_state({'wlp1s0f0': 'off', 'wlan9': 'off'})
        rc, _, _ = self.run_main('apply', 'wlan9')
        self.assertEqual(rc, 2)
        self.assertEqual(self.sets(), [])

    def test_named_iface_must_be_wireless(self):
        self.root = True
        rc, _, err = self.run_main('apply', 'eth0')
        self.assertEqual(rc, 2)
        self.assertIn('not a wireless interface', err)

    def test_drivers_from_conf(self):
        self.root = True
        self.netdev('wlan9', 'iwlwifi')
        self.iw_state({'wlp1s0f0': 'off', 'wlan9': 'off'})
        self.write_conf('POLICY=on\nDRIVERS=iwlwifi apple_centauri_t6050\n')
        self.run_main('apply')
        self.assertEqual(sorted(self.sets()), ['dev wlan9 set power_save on',
                                               'dev wlp1s0f0 set power_save on'])

    # failures
    def test_set_failure_reported(self):
        self.root = True
        st = {'wlp1s0f0': 'off', '_set_fails': True}
        self.iw_state(st)
        self.supply('macsmc-ac', 'Mains', online='0')
        rc, _, err = self.run_main('apply')
        self.assertEqual(rc, 1)
        self.assertIn('iw failed', err)

    def test_unreadable_state_still_set(self):
        self.root = True
        self.iw_state({})
        self.supply('macsmc-ac', 'Mains', online='0')
        rc, out, _ = self.run_main('apply')
        self.assertEqual(rc, 0)
        self.assertIn('unknown -> on', out)


if __name__ == '__main__':
    unittest.main(verbosity=1)
