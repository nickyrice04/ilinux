#!/usr/bin/python3 -IB
"""Offline tests for probe.py, qualify.py, idle_ab.py, lib/ and the candidates. No live writes.

  python3 -IB tests/test_power.py            # all tests, about 2 s
  python3 -IB tests/test_power.py -k probe   # a subset (unittest -k)

Every temporary tree lives under scratch/ in this folder and is removed afterwards.
"""
import contextlib
import copy
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HERE, os.path.join(HERE, 'lib'), os.path.join(HERE, 'tests')]
import dtcompare  # noqa: E402
import fdt  # noqa: E402
import fixture  # noqa: E402
import idle_ab  # noqa: E402
import probe  # noqa: E402
import qualify  # noqa: E402
import static58v79  # noqa: E402

SCRATCH = os.path.join(HERE, 'scratch')


class Tmp(unittest.TestCase):
    def setUp(self):
        os.makedirs(SCRATCH, exist_ok=True)
        self.tmp = tempfile.mkdtemp(prefix='t-', dir=SCRATCH)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def tree(self, spec, name='root'):
        root = os.path.join(self.tmp, name)
        os.makedirs(root)
        return fixture.build(root, spec)

    def run_probe(self, spec, base=None, name='root'):
        root = self.tree(spec, name)
        args = ['--root', root]
        if base is not None:
            bp = os.path.join(self.tmp, name + '-base.json')
            with open(bp, 'w') as fh:
                json.dump(base, fh)
            args += ['--baseline', bp]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = probe.main(args)
        return rc, json.loads(out.getvalue())

    def ids(self, doc, severity=None):
        return {(f['id'], f['subject']) for f in doc.get('findings', [])
                if severity is None or f['severity'] == severity}


class ProbeTests(Tmp):
    def test_probe_58_fixture_passes_without_findings(self):
        rc, doc = self.run_probe(fixture.spec58())
        self.assertEqual(rc, 0, doc.get('reason'))
        self.assertEqual(doc['verdict'], 'pass')
        self.assertEqual(doc['kernel']['build'], '58')
        self.assertEqual(doc['context']['system_mW'], 9000)
        self.assertEqual(self.ids(doc, 'regression'), set())

    def test_not_j716c_is_unavailable(self):
        s = fixture.spec58()
        s['compatible'] = [b'apple,j414c', b'apple,t6020']
        rc, doc = self.run_probe(s)
        self.assertEqual(rc, 2)
        self.assertEqual(doc['verdict'], 'unavailable')

    def test_runtime_error_is_regression(self):
        s = fixture.spec58()
        s['devices']['2281000000.jpeg']['status'] = 'error'
        rc, doc = self.run_probe(s)
        self.assertEqual(rc, 1)
        self.assertIn(('runtime-error', 'platform:2281000000.jpeg'), self.ids(doc, 'regression'))

    def test_missing_die_sensor_is_regression(self):
        s = fixture.spec58()
        s['hwmon'] = s['hwmon'][1:]
        rc, doc = self.run_probe(s)
        self.assertEqual(rc, 1)
        self.assertIn(('context-missing', 'die_mC'), self.ids(doc, 'regression'))

    def test_implausible_die_value_is_regression(self):
        s = fixture.spec58()
        s['hwmon'][0] = ('macsmc_soc_die', {'temp1_input': '0'})
        rc, doc = self.run_probe(s)
        self.assertEqual(rc, 1)

    def test_runtime_accounting_beyond_uptime_is_drift(self):
        s = fixture.spec58()
        s['devices']['2281000000.jpeg'].update(active=5_000_000, suspended=5_000_000)
        rc, doc = self.run_probe(s)
        self.assertEqual(rc, 1)
        self.assertIn(('counter-drift', 'platform:2281000000.jpeg'), self.ids(doc, 'regression'))

    def test_counter_falling_between_reads_is_drift(self):
        a = {'platform:x': {'active_ms': 100, 'suspended_ms': 500}}
        b = {'platform:x': {'active_ms': 90, 'suspended_ms': 520}}
        d = probe.counter_sanity(a, b, 10.0)
        self.assertEqual([x['counter'] for x in d], ['active_ms'])

    def test_enabled_domain_without_provider_is_regression(self):
        s = fixture.spec58()
        s['providers'].remove('jpg')
        rc, doc = self.run_probe(s)
        self.assertEqual(rc, 1)
        self.assertIn(('domain-unregistered', 'jpg'), self.ids(doc, 'regression'))

    def test_floor_provider_named_pmc_label_is_matched_by_node(self):
        # pmc.c registers soc-vmax as pmc-soc-vmax; a by-label match would be a false regression
        rc, doc = self.run_probe(fixture.spec79())
        self.assertNotIn(('domain-unregistered', 'soc-vmax'), self.ids(doc))
        self.assertEqual(rc, 0, doc['findings'])

    def test_floor_without_provider_is_caught(self):
        s = fixture.spec79()
        s['providers'].remove('pmc-soc-vmax')
        rc, doc = self.run_probe(s)
        self.assertEqual(rc, 1)
        self.assertIn(('domain-unregistered', 'soc-vmax'), self.ids(doc, 'regression'))

    def test_predicted_79_against_58_baseline_passes_and_reports_improvements(self):
        _, base = self.run_probe(fixture.spec58(), name='a')
        rc, doc = self.run_probe(fixture.spec79(), base=base, name='b')
        self.assertEqual(rc, 0, [f for f in doc['findings'] if f['severity'] == 'regression'])
        imp = self.ids(doc, 'improvement')
        self.assertIn(('domain-releasable', 'auss'), imp)
        self.assertIn(('domain-releasable', 'msr0'), imp)
        self.assertIn(('newly-idle', 'platform:2285000000.scaler'), imp)
        self.assertIn(('domain-new', 'soc-vmax'), self.ids(doc, 'info'))
        self.assertEqual(doc['context']['system_mW'], 8900)  # read by label after the index shuffle

    def test_sensor_lost_against_baseline_is_regression(self):
        _, base = self.run_probe(fixture.spec58(), name='a')
        s = fixture.spec79()
        s['hwmon'][1] = ('macsmc_hwmon', {'power1_label': 'AC Input Power', 'power1_input': '1'})
        rc, doc = self.run_probe(s, base=base, name='b')
        self.assertEqual(rc, 1)
        self.assertIn(('counter-missing', 'heatpipe_mW'), self.ids(doc, 'regression'))

    def test_driver_lost_and_device_missing_are_regressions(self):
        _, base = self.run_probe(fixture.spec58(), name='a')
        s = fixture.spec58()
        s['devices']['2281000000.jpeg']['driver'] = None
        del s['devices']['2a1ac0000.acio']
        rc, doc = self.run_probe(s, base=base, name='b')
        self.assertEqual(rc, 1)
        reg = self.ids(doc, 'regression')
        self.assertIn(('driver-lost', 'platform:2281000000.jpeg'), reg)
        self.assertIn(('device-missing', 'platform:2a1ac0000.acio'), reg)

    def test_renamed_platform_device_with_same_node_and_driver_is_not_missing(self):
        _, base = self.run_probe(fixture.spec58(), name='a')
        s = fixture.spec58()
        s['devices']['2a1ac0000.acio-renamed'] = s['devices'].pop('2a1ac0000.acio')
        rc, doc = self.run_probe(s, base=base, name='b')
        self.assertEqual(rc, 0, doc['findings'])

    def test_devices_sharing_a_unit_address_are_not_collapsed(self):
        # pmgr pwrstate children share unit addresses (three @100 on live 58); losing one
        # must not hide behind its siblings.
        s = fixture.spec58()
        for pm in ('pmgr-a@1', 'pmgr-b@2', 'pmgr-c@3'):
            s['devices'][pm.split('@')[1] + '.power-management:power-controller@100'] = dict(
                driver='apple-pmgr-pwrstate', status='unsupported', of=pm + '/power-controller@100',
                domains=[])
        _, base = self.run_probe(s, name='a')
        rc, doc = self.run_probe(s, base=base, name='same')
        self.assertEqual(rc, 0, doc['findings'])
        t = copy.deepcopy(s)
        del t['devices']['2.power-management:power-controller@100']
        rc, doc = self.run_probe(t, base=base, name='b')
        self.assertEqual(rc, 1)
        self.assertIn(('device-missing', 'platform:2.power-management:power-controller@100'),
                      self.ids(doc, 'regression'))

    def test_ambiguous_unit_address_is_never_used_to_pair_a_rename(self):
        s = fixture.spec58()
        for pm in ('pmgr-a@1', 'pmgr-b@2'):
            s['devices'][pm.split('@')[1] + '.pmgr:power-controller@100'] = dict(
                driver='apple-pmgr-pwrstate', status='unsupported', of=pm + '/power-controller@100', domains=[])
        _, base = self.run_probe(s, name='a')
        t = copy.deepcopy(s)
        del t['devices']['1.pmgr:power-controller@100'], t['devices']['2.pmgr:power-controller@100']
        t['devices']['3.pmgr:power-controller@100'] = dict(
            driver='apple-pmgr-pwrstate', status='unsupported', of='pmgr-c@3/power-controller@100', domains=[])
        rc, doc = self.run_probe(t, base=base, name='b')
        self.assertEqual(rc, 1)
        reg = self.ids(doc, 'regression')
        self.assertIn(('device-missing', 'platform:1.pmgr:power-controller@100'), reg)
        self.assertIn(('device-missing', 'platform:2.pmgr:power-controller@100'), reg)

    def test_stuck_active_only_judged_when_settled(self):
        _, base = self.run_probe(fixture.spec58(), name='a')
        s = fixture.spec58()
        s['devices']['2281000000.jpeg'].update(status='active', active=800000, suspended=10000)
        rc, doc = self.run_probe(s, base=base, name='b')
        self.assertEqual(rc, 1)
        self.assertIn(('stuck-active', 'platform:2281000000.jpeg'), self.ids(doc, 'regression'))
        s['uptime'] = 120.0
        for d in s['devices'].values():   # keep every counter inside the shorter uptime
            for f in ('active', 'suspended'):
                if d.get(f):
                    d[f] = d[f] * 110 // 900
        s['devices']['2281000000.jpeg'].update(active=100000, suspended=10000)
        rc, doc = self.run_probe(s, base=base, name='c')
        self.assertEqual(rc, 0)
        self.assertIn(('stuck-active-unsettled', 'platform:2281000000.jpeg'), self.ids(doc, 'info'))

    def test_provider_missing_against_baseline(self):
        s = fixture.spec58()
        s['domains']['extra'] = ('400', 30, {}, [])
        s['providers'].append('extra')
        _, base = self.run_probe(s, name='a')
        t = copy.deepcopy(s)
        t['providers'].remove('extra')
        t['domains']['extra'] = ('400', 30, {}, [])
        rc, doc = self.run_probe(t, base=base, name='b')
        self.assertEqual(rc, 1)
        self.assertIn(('provider-missing', 'extra'), self.ids(doc, 'regression'))

    def test_class_count_fell_is_regression(self):
        _, base = self.run_probe(fixture.spec58(), name='a')
        s = fixture.spec58()
        s['typec'] = 3
        rc, doc = self.run_probe(s, base=base, name='b')
        self.assertEqual(rc, 1)

    def test_aspm_loss_is_risk_not_regression(self):
        s = fixture.spec58()
        s['pci'] = {'0000:01:00.0': {'driver': 'apple_centauri_t6050', 'status': 'suspended',
                                     'link': {'l1_aspm': '1', 'clkpm': '0'}}}
        _, base = self.run_probe(s, name='a')
        s['pci']['0000:01:00.0']['link']['l1_aspm'] = '0'
        rc, doc = self.run_probe(s, base=base, name='b')
        self.assertEqual(rc, 0)
        self.assertIn(('aspm-lost', 'pci:0000:01:00.0'), self.ids(doc, 'risk'))

    def test_context_mismatch_never_fails(self):
        _, base = self.run_probe(fixture.spec58(), name='a')
        s = fixture.spec58()
        s['ac'] = '0'
        s['battery']['status'] = 'Discharging'
        s['hwmon'][0] = ('macsmc_soc_die', {'temp1_input': '60000'})
        rc, doc = self.run_probe(s, base=base, name='b')
        self.assertEqual(rc, 0)
        self.assertIn(('context-mismatch', 'ac_online'), self.ids(doc, 'info'))

    def test_bad_baseline_is_unavailable(self):
        root = self.tree(fixture.spec58())
        bp = os.path.join(self.tmp, 'bad.json')
        with open(bp, 'w') as fh:
            fh.write('{"schema": "other"}')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = probe.main(['--root', root, '--baseline', bp])
        self.assertEqual(rc, 2)

    def test_unknown_argument_is_unavailable(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = probe.main(['--write'])
        self.assertEqual(rc, 2)

    def test_internal_error_is_unavailable_not_regression(self):
        root = self.tree(fixture.spec58())
        real = probe.snapshot
        probe.snapshot = lambda r: {}.__getitem__('kernel')
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = probe.main(['--root', root])
        finally:
            probe.snapshot = real
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(out.getvalue())['reason'], 'internal error: KeyError')

    def test_deadline_gives_unavailable(self):
        r = probe.Reader(self.tree(fixture.spec58()), deadline=-1)
        with self.assertRaises(TimeoutError):
            probe.snapshot(r, sample_gap=0)

    def test_reader_refuses_paths_outside_sys_and_proc(self):
        r = probe.Reader('/')
        for bad in ('dev/watchdog', 'sys/power/state', 'sys/kernel/debug/pm_genpd/pm_genpd_summary',
                    'home/x', 'etc/hostname'):
            with self.assertRaises(PermissionError):
                r.p(bad)

    def test_probe_source_has_no_write_or_process_calls(self):
        src = open(os.path.join(HERE, 'probe.py')).read()
        for bad in ("'w'", '"w"', "'a'", 'subprocess', 'os.system', 'os.remove', 'os.unlink',
                    'O_WRONLY', 'O_RDWR', '/dev/', 'serial_number', 'hostname', 'cmdline'):
            self.assertNotIn(bad, src, bad)

    def test_mac_like_names_are_redacted(self):
        s = fixture.spec58()
        s['wakeup'].append(('hci0:a4:83:e7:12:34:56', 3))
        rc, doc = self.run_probe(s)
        text = json.dumps(doc)
        self.assertNotIn('a4:83:e7', text)
        self.assertIn('<redacted>', doc['wakeup'])

    def test_interrupt_keys_drop_linux_irq_numbers(self):
        rc, doc = self.run_probe(fixture.spec58())
        self.assertIn('AIC2/67874/Level/nvme-apple', doc['irq_rates'])
        self.assertFalse(any(k.startswith('4') for k in doc['irq_rates']))


class DtTests(Tmp):
    @staticmethod
    def dtb(nodes):
        """Tiny FDT writer: nodes is [(path, {prop: bytes})] in depth-first order."""
        strings, soff = b'', {}
        struct_ = b''

        def pad(b):
            return b + b'\0' * ((4 - len(b) % 4) % 4)
        stack = []
        for path, props in nodes:
            parts = [] if path == '/' else path.strip('/').split('/')
            while stack and (len(stack) > len(parts) or stack != parts[:len(stack)]):
                struct_ += struct.pack('>I', 2)
                stack.pop()
            name = parts[-1] if parts else ''
            struct_ += struct.pack('>I', 1) + pad(name.encode() + b'\0')
            stack = parts if parts else []
            if path == '/':
                stack = []
            for k, v in props.items():
                if k not in soff:
                    soff[k] = len(strings)
                    strings += k.encode() + b'\0'
                struct_ += struct.pack('>III', 3, len(v), soff[k]) + pad(v)
            if path != '/':
                pass
        depth = len(stack) + 1
        struct_ += struct.pack('>I', 2) * depth + struct.pack('>I', 9)
        off_struct = 40 + 16
        off_strings = off_struct + len(struct_)
        total = off_strings + len(strings)
        hdr = struct.pack('>10I', 0xD00DFEED, total, off_struct, off_strings, 40, 17, 16, 0,
                          len(strings), len(struct_))
        return hdr + b'\0' * 16 + struct_ + strings

    def tree(self, ph_auss, ph_dev_dom, always_on=True):
        cells0 = struct.pack('>I', 0)
        pc = {'compatible': b'apple,t6050-pmgr-pwrstate\0', 'label': b'auss\0',
              '#power-domain-cells': cells0, 'phandle': struct.pack('>I', ph_auss)}
        if always_on:
            pc['apple,always-on'] = b''
        nodes = [('/', {'compatible': b'apple,j716c\0'}),
                 ('/soc', {}),
                 ('/soc/power-management@1', {}),
                 ('/soc/power-management@1/power-controller@248', pc),
                 ('/soc/usb@5', {'compatible': b'apple,dwc3\0', 'power-domains': struct.pack('>I', ph_dev_dom)})]
        return fdt.parse_dtb(self.dtb(nodes))[0]

    def test_phandle_renumbering_is_not_a_difference(self):
        a, b = self.tree(10, 10), self.tree(77, 77)
        r = dtcompare.compare(a, b)
        self.assertEqual(r['domains']['changed'], {})
        self.assertEqual(r['devices']['changed'], {})
        self.assertEqual(r['phandle_noise']['raw_reference_changes'], 1)
        self.assertEqual(r['phandle_noise']['semantic_reference_changes'], 0)

    def test_real_flag_change_is_detected(self):
        r = dtcompare.compare(self.tree(10, 10), self.tree(10, 10, always_on=False))
        self.assertEqual(list(r['domains']['changed'].values())[0], {'always-on': [True, None]})

    def test_private_props_are_scrubbed(self):
        n = {'/': {'serial-number': b'X', 'model': b'M'}, '/chosen': {'bootargs': b'root=x'}}
        s = fdt.scrub(n)
        self.assertNotIn('/chosen', s)
        self.assertNotIn('serial-number', s['/'])

    def test_driver_lookup_by_modalias(self):
        pats = [('of:N*T*Capple,t8110-dartC*', 'apple_dart (built-in)'), ('of:N*T*Capple,t8110-dart', 'apple_dart (built-in)'),
                ('of:N*T*Capple,t8140-qspiC*', 'spi_apple_qspi')]
        dart = {'compatible': b'apple,t6050-dart\0apple,t8110-dart\0'}
        dpin = {'compatible': b'apple,t6050-dpin\0apple,dpin\0'}
        self.assertEqual(static58v79.drivers_for('/soc/iommu@411000000', dart, pats)[0], ['apple_dart (built-in)'])
        self.assertEqual(static58v79.drivers_for('/soc/dpin@2a1e50000', dpin, pats)[0], [])

    def test_bad_magic_rejected(self):
        with self.assertRaises(fdt.FdtError):
            fdt.parse_dtb(b'\0' * 64)


class QualifyTests(Tmp):
    def snaps(self):
        _, a = self.run_probe(fixture.spec58(), name='a')
        _, b = self.run_probe(fixture.spec79(), name='b')
        _, c = self.run_probe(fixture.spec58(), name='c')
        return a, b, c

    def q(self, a, b, c=None, any_build=False):
        paths = []
        for i, d in enumerate((a, b, c)):
            if d is None:
                continue
            p = os.path.join(self.tmp, f'arm{i}.json')
            with open(p, 'w') as fh:
                json.dump(d, fh)
            paths.append(p)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = qualify.main(paths + (['--any-build'] if any_build else []))
        return rc, json.loads(out.getvalue())

    def exp(self, rep):
        return {e['id']: e['status'] for e in rep['expectations']}

    def test_predicted_79_qualifies_with_confirmed_expectations(self):
        a, b, c = self.snaps()
        rc, rep = self.q(a, b, c)
        self.assertEqual(rc, 0, [r for r in rep.get('classified', []) if r['class'] == 'regression'])
        e = self.exp(rep)
        self.assertEqual(e['soc-vmax-provider'], 'confirmed')
        self.assertEqual(e['auss-releasable'], 'confirmed')
        self.assertEqual(e['scaler-autosuspend:2285000000.scaler'], 'confirmed')
        self.assertEqual(e['usb-dart-keep-live'], 'confirmed')
        self.assertEqual(e['soc-die-thermal-zone'], 'confirmed')
        self.assertEqual(e['wdt-hibernation-param'], 'confirmed')
        classes = {(r['id'], r['subject']): r['class'] for r in rep['classified']}
        self.assertEqual(classes[('domain-releasable', 'auss')], 'improvement')
        self.assertEqual(classes[('domain-changed', 'auss')], 'expected')

    def test_58_data_does_not_confirm_79_predictions(self):
        a, _, c = self.snaps()
        rc, rep = self.q(a, c, a, any_build=True)
        self.assertEqual(rc, 0)
        # every 79 prediction stays unconfirmed; only the both-build firmware-owned check may pass
        self.assertNotIn('confirmed', {v for k, v in self.exp(rep).items() if k != 'firmware-owned-pcie'})

    def test_regression_on_79_only_is_confirmed_against_both_58_boots(self):
        a, _, c = self.snaps()
        s = fixture.spec79()
        s['devices']['2281000000.jpeg']['driver'] = None
        _, b = self.run_probe(s, name='b2')
        rc, rep = self.q(a, b, c)
        self.assertEqual(rc, 1)
        row = [r for r in rep['classified'] if r['id'] == 'driver-lost'][0]
        self.assertEqual((row['class'], row['confidence']), ('regression', 'high'))

    def test_difference_also_between_58_boots_is_false_positive(self):
        a, _, _ = self.snaps()
        s58 = fixture.spec58()
        del s58['devices']['2a1ac0000.acio']
        _, c = self.run_probe(s58, name='c2')
        s79 = fixture.spec79()
        del s79['devices']['2a1ac0000.acio']
        _, b = self.run_probe(s79, name='b2')
        rc, rep = self.q(a, b, c)
        self.assertEqual(rc, 0)
        row = [r for r in rep['classified'] if r['id'] == 'device-missing'][0]
        self.assertEqual(row['class'], 'false-positive')

    def test_regression_not_reproduced_against_58_after_is_unresolved_not_failed(self):
        # jpeg idles 95 % on 58-before, 60 % on 58-after, 40 % on 79: only A->B crosses the rule
        def spec(base, frac):
            x = base()
            x['devices']['2281000000.jpeg'].update(status='active', active=int(880000 * (1 - frac)),
                                                   suspended=int(880000 * frac))
            return x
        _, a = self.run_probe(spec(fixture.spec58, 0.95), name='a')
        _, b = self.run_probe(spec(fixture.spec79, 0.40), name='b')
        _, c = self.run_probe(spec(fixture.spec58, 0.60), name='c')
        rc, rep = self.q(a, b, c)
        row = [r for r in rep['classified'] if r['id'] == 'stuck-active'][0]
        self.assertEqual(row['class'], 'unresolved-risk')
        self.assertEqual(rc, 0)

    def test_regression_without_after_snapshot_still_fails(self):
        a, _, _ = self.snaps()
        s = fixture.spec79()
        s['providers'].remove('jpg')
        _, b = self.run_probe(s, name='b3')
        rc, rep = self.q(a, b)
        self.assertEqual(rc, 1)

    def test_wrong_arm_order_is_unusable(self):
        a, b, c = self.snaps()
        rc, rep = self.q(b, a, c)
        self.assertEqual(rc, 2)

    def test_scaler_still_active_on_79_is_not_confirmed(self):
        a, _, c = self.snaps()
        s = fixture.spec79()
        s['devices']['2285000000.scaler'].update(status='active', active=890000, suspended=0)
        _, b = self.run_probe(s, name='b4')
        rc, rep = self.q(a, b, c)
        self.assertEqual(self.exp(rep)['scaler-autosuspend:2285000000.scaler'], 'not-observed')

    def test_confidence_interval(self):
        m = qualify.mean_ci([10, 12, 11, 13, 9])
        self.assertAlmostEqual(m['mean'], 11.0)
        self.assertLess(m['ci95'][0], 11)
        self.assertGreater(m['ci95'][1], 11)
        self.assertIsNone(qualify.mean_ci([5])['ci95'])


class IdleTests(Tmp):
    def arm(self, build, mean, n=60, busy=0.02, die=44000, start=245.0, jitter=40, resid=None, run=1):
        rows = []
        for i in range(n):
            v = mean + (jitter if (i // run) % 2 else -jitter)
            rows.append({'t': i * 5.0, 'uptime_s': start + i * 5, 'system_mW': v, 'die_mC': die,
                         'busy_frac': busy, 'intr_total': 1000 * i, 'excluded': [] if busy <= 0.15 else ['busy'],
                         'runtime': {'platform:dev': [0 if resid is None else int(i * 5000 * (1 - resid)),
                                                      0 if resid is None else int(i * 5000 * resid)]}})
        return {'schema': idle_ab.SCHEMA, 'kernel': {'build': build}, 'calibration': False, 'step_s': 5,
                'start_uptime_s': start, 'samples': rows}

    def analyze(self, a1, b, a2, **kw):
        paths = []
        for name, d in (('a1', a1), ('b', b), ('a2', a2)):
            p = os.path.join(self.tmp, name + '.json')
            with open(p, 'w') as fh:
                json.dump(d, fh)
            paths.append(p)
        return idle_ab.analyze(paths, kw.get('margin', 100), 30, kw.get('any_build', False))

    def test_equal_power_is_equivalent(self):
        r = self.analyze(self.arm('58', 9000), self.arm('79', 9010), self.arm('58', 8990))
        self.assertEqual((r['verdict'], r['exit']), ('equivalent', 0))

    def test_higher_power_on_79_is_regression(self):
        r = self.analyze(self.arm('58', 9000), self.arm('79', 9400), self.arm('58', 9000))
        self.assertEqual((r['verdict'], r['exit']), ('regression', 1))
        self.assertLess(r['resolution_mW'], 100)

    def test_lower_power_on_79_is_improvement(self):
        r = self.analyze(self.arm('58', 9000), self.arm('79', 8500), self.arm('58', 9000))
        self.assertEqual((r['verdict'], r['exit']), ('improvement', 0))

    def test_autocorrelated_noise_does_not_fake_a_regression(self):
        # 30 s runs of +-600 mW: per-sample limits would call +350 mW a regression; block means do not
        kw = dict(jitter=600, run=6)
        r = self.analyze(self.arm('58', 9000, **kw), self.arm('79', 9350, **kw), self.arm('58', 9000, **kw))
        self.assertEqual(r['exit'], 2, r['effect_B_minus_58'])

    def test_control_drift_makes_it_inconclusive(self):
        r = self.analyze(self.arm('58', 9000), self.arm('79', 9100), self.arm('58', 9300))
        self.assertEqual(r['exit'], 2)

    def test_thermal_mismatch_makes_it_inconclusive(self):
        r = self.analyze(self.arm('58', 9000), self.arm('79', 9400, die=52000), self.arm('58', 9000))
        self.assertEqual(r['exit'], 2)

    def test_busy_samples_are_excluded_and_can_starve_an_arm(self):
        r = self.analyze(self.arm('58', 9000), self.arm('79', 9000, busy=0.5), self.arm('58', 9000))
        self.assertEqual(r['exit'], 2)
        self.assertEqual(r['arms']['B']['excluded'], {'busy': 60})

    def test_short_arm_is_inconclusive(self):
        r = self.analyze(self.arm('58', 9000), self.arm('79', 9000, n=20), self.arm('58', 9000))
        self.assertEqual(r['exit'], 2)

    def test_exclusion_gates(self):
        first = {'ac_online': 1, 'die_mC': 44000, 'system_mW': 9000, 'cpu_total': 1000, 'cpu_busy': 10,
                 'backlight': 100, 'kbd': 0, 'usb_attached': 1, 'battery_status': 'Full'}
        self.assertEqual(idle_ab.validity(None, dict(first), first), [])
        cases = {'ac': {'ac_online': 0}, 'die': {'die_mC': 71000}, 'meter': {'system_mW': None},
                 'busy': {'cpu_total': 2000, 'cpu_busy': 300}, 'backlight': {'backlight': 50},
                 'usb': {'usb_attached': 2}, 'charging': {'battery_status': 'Charging'}}
        for why, change in cases.items():
            cur = dict(first, **change)
            self.assertIn(why, idle_ab.validity(first, cur, first), why)
        cur = dict(first, cpu_total=2000, cpu_busy=100)   # 9 % busy is allowed
        self.assertEqual(idle_ab.validity(first, cur, first), [])

    def test_device_residency_regression_fails_even_with_equal_power(self):
        r = self.analyze(self.arm('58', 9000, resid=0.98), self.arm('79', 9000, resid=0.1),
                         self.arm('58', 9000, resid=0.97))
        self.assertEqual((r['verdict'], r['exit']), ('device-regression', 1))

    def test_wrong_builds_are_unusable(self):
        r = self.analyze(self.arm('58', 9000), self.arm('58', 9000), self.arm('58', 9000))
        self.assertEqual(r['exit'], 2)

    def test_calibration_file_cannot_be_an_arm(self):
        b = self.arm('79', 9000)
        b['calibration'] = True
        with self.assertRaises(ValueError):
            self.analyze(self.arm('58', 9000), b, self.arm('58', 9000))

    def test_sampler_on_fixture_writes_once_and_refuses_overwrite(self):
        root = self.tree(fixture.spec58())
        out = os.path.join(self.tmp, 'cal.json')
        tick = [0.0]

        def clock():
            return tick[0]

        def sleep(s):
            tick[0] += s
        with contextlib.redirect_stdout(io.StringIO()):
            idle_ab.sample(out, 20, 5, True, root=root, sleep=sleep, clock=clock)
        doc = json.load(open(out))
        self.assertEqual(len(doc['samples']), 5)
        self.assertEqual(doc['samples'][0]['system_mW'], 9000)
        self.assertEqual(oct(os.stat(out).st_mode & 0o777), '0o600')
        with self.assertRaises(SystemExit):
            idle_ab.sample(out, 20, 5, True, root=root, sleep=sleep, clock=clock)

    def test_sampler_refuses_late_start_outside_calibration(self):
        s = fixture.spec58()
        s['uptime'] = 900.0
        root = self.tree(s)
        with self.assertRaises(SystemExit):
            idle_ab.sample(os.path.join(self.tmp, 'late.json'), 20, 5, False, root=root, sleep=lambda x: None)


class EvidenceTests(unittest.TestCase):
    def test_pinned_79_sources_match_provenance(self):
        prov = os.path.join(HERE, 'upstream/79-eaa4888/PROVENANCE.txt')
        import hashlib
        n = 0
        for line in open(prov):
            if line.startswith('#'):
                continue
            parts = dict(x.split('=', 1) for x in line.split()[1:] if '=' in x)
            path = os.path.join(HERE, 'upstream/79-eaa4888', line.split()[0])
            self.assertEqual(parts['match'], 'yes', line)
            self.assertEqual(hashlib.sha256(open(path, 'rb').read()).hexdigest(), parts['sha256'], path)
            n += 1
        self.assertGreaterEqual(n, 15)

    def test_candidate_patch_applies_to_pinned_79_sources(self):
        if not shutil.which('patch'):
            self.skipTest('patch not installed')
        os.makedirs(SCRATCH, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            for rel in ('drivers/soc/apple/sleep.c', 'drivers/soc/apple/sleep-test.c'):
                os.makedirs(os.path.join(tmp, os.path.dirname(rel)), exist_ok=True)
                shutil.copyfile(os.path.join(HERE, 'upstream/79-eaa4888', rel), os.path.join(tmp, rel))
            res = subprocess.run(['patch', '-p1', '--dry-run', '-i',
                                  os.path.join(HERE, 'candidates/0001-79-soc-apple-sleep-WD2-s2idle-net.patch')],
                                 cwd=tmp, capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertEqual(res.returncode, 0, res.stdout)
            self.assertNotIn('fuzz', res.stdout)
            self.assertNotIn('offset', res.stdout)

    def test_candidate_keeps_wd2_deadline_in_step(self):
        text = open(os.path.join(HERE, 'candidates/0001-79-soc-apple-sleep-WD2-s2idle-net.patch')).read()
        self.assertIn('+	apple_sleep_wd2_deadline = ktime_add_ms(ktime_get(),', text)

    def test_ancestry_record_is_complete(self):
        d = json.load(open(os.path.join(HERE, 'upstream/compare/ancestry.json')))
        self.assertEqual(len(d['commits']), 14)
        self.assertTrue(d['commits']['963d20abf11b700c03a53c92f143dbb81bc55d16']['in79'])
        self.assertFalse(d['commits']['520e173f368e80beb41bb8b67224023aac7aa7f8']['in79'])


if __name__ == '__main__':
    unittest.main(verbosity=1)
