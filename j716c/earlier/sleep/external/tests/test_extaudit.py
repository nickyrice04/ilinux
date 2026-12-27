#!/usr/bin/python3 -IB
"""Tests for tools/extaudit.py.

  * parse_klog(): this boot's recorded log, and every "dcpext idle:" message
    in build 58's source, sorted into failures and benign lines by log level;
  * classify(): this boot's state, an HDMI sink in use, a USB-C display in
    use, a USB-C pipeline that failed to idle, unbound, no signal, no log, a
    shared crossbar vote, an always-on vote;
  * collect(): a synthetic device tree and sysfs shaped like this J716c
    (phandle arguments, piodma DARTs, genpd vote indices, always-on domains,
    shared consumers), checked to read only inside the trees it is given;
  * main(): --facts round trip and the summary.

  nice -n 19 python3 -I -B tests/test_extaudit.py [-v]

Writes only a scratch tree under build/ and removes it.
"""
import contextlib, importlib.util, io, json, os, pathlib, re, shutil, struct, sys
import tempfile, unittest
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent
SRC58 = TOP.parent / 'upstream' / 'src58' / 'linux' / 'drivers' / 'gpu' / 'drm' / 'apple'
KLOG = TOP / 'evidence' / 'klog-dcpext-boot0.txt'

# EXTAUDIT points the tests at another copy (tests/mutate.sh uses it for mutants).
_spec = importlib.util.spec_from_file_location(
    'extaudit', os.environ.get('EXTAUDIT') or TOP / 'tools' / 'extaudit.py')
ea = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ea)

FW = 'apple-dcp %s.dcp: RTKit: syslog message: nifiedPipeline.cpp:5253: '


def _full(unit):
    return unit if len(unit) > 4 else unit + '00000'


def power(unit, hard, ctrl, t=1.0):
    return ('%.6f ' % t) + FW % _full(unit) + (
        'hard_power_state %d fTimingsUpdatePowerState 1 fControllerPowerState %d '
        'fSoftPowerState 0  newCtrlrState 0' % (hard, ctrl))


def dline(unit, text, t=2.0):
    return '%.6f apple-dcp %s.dcp: %s' % (t, _full(unit), text)


# ------------------------------------------------------------------ fixtures

class Tree:
    """A device tree and sysfs on disk, in the layout the kernel exports."""

    def __init__(self, base):
        self.dt, self.sys = base / 'dt', base / 'sys'
        self.dt.mkdir(parents=True)
        self.sys.mkdir(parents=True)
        self._ph = {}

    def phandle(self, path):
        if path not in self._ph:
            self._ph[path] = len(self._ph) + 1
            d = self.dt / path
            d.mkdir(parents=True, exist_ok=True)
            (d / 'phandle').write_bytes(struct.pack('>I', self._ph[path]))
        return self._ph[path]

    def node(self, path, props):
        d = self.dt / path
        d.mkdir(parents=True, exist_ok=True)
        for k, v in props.items():
            if v is True:
                raw = b''
            elif isinstance(v, str):
                raw = v.encode() + b'\0'
            elif v and all(isinstance(x, str) and not x.startswith('/') for x in v):
                raw = b''.join(x.encode() + b'\0' for x in v)
            else:
                cells = [self.phandle(x[1:]) if isinstance(x, str) else x for x in v]
                raw = struct.pack('>%dI' % len(cells), *cells)
            (d / k).write_bytes(raw)
        return d

    def rpm(self, dev, status, driver=None, genpd=None):
        base = (self.sys / 'devices' / ('genpd:%d:%s' % (genpd, dev)) if genpd is not None
                else self.sys / 'bus' / 'platform' / 'devices' / dev)
        (base / 'power').mkdir(parents=True, exist_ok=True)
        (base / 'power' / 'runtime_status').write_text(status + '\n')
        if driver:
            os.symlink('../../../bus/platform/drivers/' + driver, base / 'driver')


SOC = 'soc@200000000'
AON = {'atc0_usb_aon': '288300000/power-controller@148', 'atc1_usb_aon': '288300000/power-controller@160',
       'atc2_usb_aon': '288300000/power-controller@178', 'atc3_usb_aon': '288300000/power-controller@190'}
DOMS = {'atc0_common': '280600000/power-controller@208', 'atc1_common': '280600000/power-controller@210',
        'atc2_common': '280600000/power-controller@238', 'atc3_common': '280600000/power-controller@240',
        'atc0_phymxwrap': '288300000/power-controller@158', 'atc3_phymxwrap': '288300000/power-controller@1a0'}
USBC = ('2b2e', '302e', '306e')
COMBO = (('2a3', 'atc0'), ('2ab', 'atc1'), ('383', 'atc2'))


def dom(label):
    return '/%s/power-management@%s' % (SOC, {**AON, **DOMS}.get(label, '280600000/power-controller@999'))


def j716c(base, usbc_mbox=('suspended',) * 3, hdmi_mbox='active', hdmi_votes='active',
          typec_common=('suspended',) * 3, hdmi_driver='apple-dcp'):
    """This machine's display pipelines in the state recorded at 07:05."""
    t = Tree(base)
    for label, where in {**AON, **DOMS}.items():
        props = {'label': label, '#power-domain-cells': [0]}
        if label in AON:
            props['apple,always-on'] = True
        t.node('%s/power-management@%s' % (SOC, where), props)
    for (pre, atc), common in zip(COMBO, typec_common):
        t.node('%s/phy@%s000000' % (SOC, pre), {
            '#phy-cells': [1], 'power-domain-names': ['usb-aon', 'common', 'wrapper'],
            'power-domains': [dom(atc + '_usb_aon'), dom(atc + '_common'), dom(atc + '_phymxwrap')]})
        t.node('%s/mux@%s24c000' % (SOC, pre), {
            '#mux-control-cells': [1], 'power-domain-names': ['usb-aon', 'common'],
            'power-domains': [dom(atc + '_usb_aon'), dom(atc + '_common')]})
        for i in range(3):
            t.rpm('%s000000.phy' % pre, 'suspended', genpd=i)
        t.rpm('%s24c000.mux' % pre, 'active', genpd=0)
        t.rpm('%s24c000.mux' % pre, common, genpd=1)
    for unit, mbox in zip(USBC, usbc_mbox):
        t.node('%s/mailbox@%s08000' % (SOC, unit), {'#mbox-cells': [0]})
        for dart in ('300000', '340000'):
            t.node('%s/iommu@%s%s' % (SOC, unit[:3], dart), {'#iommu-cells': [1]})
            t.rpm('%s%s.iommu' % (unit[:3], dart), 'active', driver='apple-dart')
        t.node('%s/dcp@%s00000' % (SOC, unit), {
            'compatible': ['apple,t6050-dcpext', 'apple,dcpext'], 'status': 'okay',
            'apple,connector-type': 'USB-C',
            'mboxes': ['/%s/mailbox@%s08000' % (SOC, unit)],
            'iommus': ['/%s/iommu@%s340000' % (SOC, unit[:3]), 0x17],
            'phys': sum((['/%s/phy@%s000000' % (SOC, p), 6] for p, _ in COMBO), []),
            'mux-controls': sum((['/%s/mux@%s24c000' % (SOC, p), 0] for p, _ in COMBO), [])})
        t.node('%s/dcp@%s00000/piodma' % (SOC, unit), {
            'iommus': ['/%s/iommu@%s300000' % (SOC, unit[:3]), 4]})
        t.rpm('%s08000.mailbox' % unit, mbox, driver='apple-mailbox')
        t.rpm('%s00000.dcp' % unit, 'unsupported', driver='apple-dcp')
    # HDMI: fixed PHY and crossbar of ATC3
    t.node('%s/phy@38b000000' % SOC, {
        '#phy-cells': [0], 'power-domain-names': ['usb-aon', 'common', 'wrapper'],
        'power-domains': [dom('atc3_usb_aon'), dom('atc3_common'), dom('atc3_phymxwrap')]})
    t.node('%s/mux@38b24c000' % SOC, {
        '#mux-control-cells': [1], 'power-domain-names': ['usb-aon', 'common'],
        'power-domains': [dom('atc3_usb_aon'), dom('atc3_common')]})
    for i in range(3):
        t.rpm('38b000000.phy', 'active' if i == 0 else hdmi_votes, genpd=i)
    t.rpm('38b24c000.mux', 'active', genpd=0)
    t.rpm('38b24c000.mux', hdmi_votes, genpd=1)
    t.node('%s/mailbox@392e08000' % SOC, {'#mbox-cells': [0]})
    for dart in ('300000', '340000'):
        t.node('%s/iommu@392%s' % (SOC, dart), {'#iommu-cells': [1]})
        t.rpm('392%s.iommu' % dart, 'active', driver='apple-dart')
    t.node('%s/dcp@392e00000' % SOC, {
        'compatible': ['apple,t6050-dcpext', 'apple,dcpext'], 'status': 'okay',
        'apple,connector-type': 'HDMI-A', 'hdmi-hpd-gpios': [1, 0xe, 0],
        'mboxes': ['/%s/mailbox@392e08000' % SOC],
        'iommus': ['/%s/iommu@392340000' % SOC, 0x17],
        'phys': ['/%s/phy@38b000000' % SOC],
        'mux-controls': ['/%s/mux@38b24c000' % SOC, 0]})
    t.node('%s/dcp@392e00000/piodma' % SOC, {'iommus': ['/%s/iommu@392300000' % SOC, 4]})
    t.rpm('392e08000.mailbox', hdmi_mbox, driver='apple-mailbox')
    t.rpm('392e00000.dcp', 'unsupported', driver=hdmi_driver)
    # internal panel
    t.node('%s/mailbox@48ae08000' % SOC, {'#mbox-cells': [0]})
    t.node('%s/dcp@48ae00000' % SOC, {
        'compatible': ['apple,t6050-dcp', 'apple,dcp'], 'status': 'okay',
        'mboxes': ['/%s/mailbox@48ae08000' % SOC]})
    t.rpm('48ae08000.mailbox', 'active', driver='apple-mailbox')
    t.rpm('48ae00000.dcp', 'unsupported', driver='apple-dcp')
    # a disabled DCP is skipped
    t.node('%s/dcp@123e00000' % SOC, {'compatible': ['apple,t6050-dcpext'], 'status': 'disabled'})
    return t


def boot_log():
    """This boot's firmware lines, as recorded (07:05)."""
    lines = [power(u, 0, 1, 1.84) for u in USBC + ('392e',)]
    lines.append(dline('392e', 'dcp_fixed_hdmi_reconnect: DP2HDMI HPD connected:0', 1.86))
    lines += [power(u, 0, 0, 7.19) for u in USBC]
    lines.append(power('48ae', 1, 1, 1.5))
    return ea.parse_klog(lines)


# --------------------------------------------------------------------- tests

class ParseKlog(unittest.TestCase):

    @unittest.skipUnless(KLOG.exists(), 'recorded log missing')
    def test_recorded_boot(self):
        k = ea.kernel_log(KLOG)
        self.assertEqual(sorted(k), ['2b2e00000', '302e00000', '306e00000', '392e00000'])
        for u in ('2b2e00000', '302e00000', '306e00000'):
            self.assertEqual((k[u]['hard'], k[u]['ctrl']), (0, 0), u)
            self.assertEqual(k[u]['idle_failures'], [])
            self.assertIsNone(k[u]['hpd'])
        h = k['392e00000']
        self.assertEqual((h['hard'], h['ctrl'], h['hpd']), (0, 1, 0))
        self.assertEqual(h['idle_failures'], [])

    def test_journal_prefix_and_last_state(self):
        lines = ['[    1.840000] host kernel: ' + FW % '2b2e00000' + 'hard_power_state 0 '
                 'fTimingsUpdatePowerState 1 fControllerPowerState 1 fSoftPowerState 0',
                 '[  700.000000] host kernel: ' + FW % '2b2e00000' + 'hard_power_state 1 '
                 'fTimingsUpdatePowerState 1 fControllerPowerState 1 fSoftPowerState 1',
                 '[  701.000000] host kernel: usb 1-1: unrelated']
        lines = [re.sub(r'^\[ *([0-9.]+)\] \S+ kernel: ', r'\1 ', l) for l in lines]
        k = ea.parse_klog(lines)
        self.assertEqual(k['2b2e00000']['hard'], 1)
        self.assertEqual(k['2b2e00000']['last_s'], 700.0)

    @unittest.skipUnless((SRC58 / 'dcp.c').exists(), 'build 58 source missing')
    def test_every_build58_idle_message(self):
        """Every dev_err/dev_warn "dcpext idle:" message is a failure except the
        wake retry; every dev_dbg one is benign; the info line that leaves the
        pipe on is a failure, the info/dbg wake-cycle note is not."""
        found = 0
        for f in ('dcp.c', 'dcp-v27-sleep.inc'):
            text = (SRC58 / f).read_text(errors='replace')
            for m in re.finditer(r'dev_(err|warn|info|dbg)(?:_ratelimited|_once)?\(\s*[^,]+,\s*'
                                 r'"dcpext idle: ([^"]*)"', text, re.S):
                level, fmt = m.groups()
                msg = re.sub(r'%l*[dux]|%#x|%02x', '-110', fmt.replace('\\n', ''))
                k = ea.parse_klog([dline('2b2e', 'dcpext idle: ' + msg)])['2b2e00000']
                failure = bool(k['idle_failures'])
                if level in ('err', 'warn'):
                    expect = not msg.endswith('; retrying')
                elif level == 'info':
                    expect = 'leaving pipe on' in msg
                else:
                    expect = False
                self.assertEqual(failure, expect, '%s %s: %r' % (f, level, msg))
                if msg.startswith('powered off in'):
                    self.assertEqual(k['idle_offs'], 1)
                found += 1
        self.assertGreaterEqual(found, 40)

    def test_unknown_message_counts_as_failure(self):
        k = ea.parse_klog([dline('302e', 'dcpext idle: something new: -5')])
        self.assertEqual(k['302e00000']['idle_failures'], ['something new: -5'])


class Classify(unittest.TestCase):

    def facts(self, **over):
        base = dict(unit='392e00000', kind='hdmi', driver='apple-dcp', mailbox_rpm='active',
                    dart_rpm={'392300000.iommu': 'active', '392340000.iommu': 'active'},
                    votes=[], klog=dict(hard=0, ctrl=1, hpd=0, idle_failures=[], idle_offs=0))
        base.update(over)
        return base

    def test_hdmi_nothing_connected(self):
        votes = [dict(consumer='38b000000.phy', domain='atc3_usb_aon', always_on=True, status='active'),
                 dict(consumer='38b000000.phy', domain='atc3_common', always_on=False, status='active'),
                 dict(consumer='38b000000.phy', domain='atc3_phymxwrap', always_on=False, status='active')]
        state, held, why = ea.classify(self.facts(votes=votes))
        self.assertEqual(state, 'live-idle')
        self.assertEqual(held, ['coprocessor firmware (mailbox runtime-active)',
                                'display controller (fControllerPowerState 1)',
                                '38b000000.phy holds atc3_common',
                                '38b000000.phy holds atc3_phymxwrap'])
        self.assertEqual(why[0], 'HDMI HPD low at the last sample')
        self.assertIn('outside the firmware-27 idle-off', why[1])

    def test_hdmi_sink_in_use(self):
        state, held, why = ea.classify(self.facts(klog=dict(hard=1, ctrl=1, hpd=1, idle_failures=[])))
        self.assertEqual(state, 'live-in-use')
        self.assertNotIn('display controller (fControllerPowerState 1)', held)

    def test_hdmi_sink_present_display_off(self):
        state, _, why = ea.classify(self.facts(klog=dict(hard=0, ctrl=1, hpd=1, idle_failures=[])))
        self.assertEqual((state, why[0]), ('live-idle', 'HDMI sink present, display off'))

    def test_usbc_stopped_darts_are_telemetry(self):
        state, held, why = ea.classify(self.facts(
            unit='2b2e00000', kind='usb-c', mailbox_rpm='suspended',
            klog=dict(hard=0, ctrl=0, hpd=None, idle_failures=[])))
        self.assertEqual((state, held), ('stopped', []))
        self.assertTrue(any('telemetry only' in w for w in why))

    def test_usbc_display_in_use(self):
        state, held, _ = ea.classify(self.facts(
            kind='usb-c', klog=dict(hard=1, ctrl=1, hpd=None, idle_failures=[])))
        self.assertEqual(state, 'live-in-use')
        self.assertEqual(held[0], 'coprocessor firmware (mailbox runtime-active)')

    def test_usbc_failed_to_idle(self):
        state, held, why = ea.classify(self.facts(
            kind='usb-c', klog=dict(hard=0, ctrl=0, hpd=None,
                                    idle_failures=['V27 A484 failed: -110'])))
        self.assertEqual(state, 'live-idle')
        self.assertIn('idle-off not reached', why[0])
        self.assertTrue(any('V27 A484 failed: -110' in w for w in why))
        self.assertEqual(held, ['coprocessor firmware (mailbox runtime-active)'])

    def test_unbound_no_signal_unknown(self):
        self.assertEqual(ea.classify(self.facts(driver=None))[0], 'unbound')
        self.assertEqual(ea.classify(self.facts(mailbox_rpm=None))[0], 'no-signal')
        self.assertEqual(ea.classify(self.facts(mailbox_rpm='error'))[0], 'no-signal')
        state, held, why = ea.classify(self.facts(klog=None))
        self.assertEqual(state, 'live-unknown')
        self.assertIn("no firmware power-state line", why[0])

    def test_shared_vote_not_attributed(self):
        v = dict(consumer='2a324c000.mux', domain='atc0_common', always_on=False,
                 status='active', shared=True)
        state, held, why = ea.classify(self.facts(
            unit='302e00000', kind='usb-c', mailbox_rpm='suspended', votes=[v]))
        self.assertEqual((state, held), ('stopped', []))
        self.assertTrue(any('shared consumer' in w for w in why))


class Collect(unittest.TestCase):

    def setUp(self):
        (TOP / 'build').mkdir(exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(prefix='extaudit-', dir=TOP / 'build'))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_collect(self, tree, klog=None):
        reads, orig = [], pathlib.Path.read_bytes

        def spy(path):
            reads.append(str(path))
            return orig(path)
        pathlib.Path.read_bytes = spy
        try:
            facts = ea.collect(root=tree.dt, sysfs=tree.sys, klog=klog)
        finally:
            pathlib.Path.read_bytes = orig
        roots = (str(tree.dt) + '/', str(tree.sys) + '/')
        self.assertTrue(reads)
        self.assertEqual([r for r in reads if not r.startswith(roots)], [])
        return {p['unit']: p for p in facts}

    def test_this_boot(self):
        t = j716c(self.tmp)
        before = sorted((str(p), p.stat().st_mtime_ns) for p in self.tmp.rglob('*') if not p.is_symlink())
        facts = self.run_collect(t, boot_log())
        after = sorted((str(p), p.stat().st_mtime_ns) for p in self.tmp.rglob('*') if not p.is_symlink())
        self.assertEqual(before, after)
        self.assertEqual(sorted(facts), ['2b2e00000', '302e00000', '306e00000', '392e00000', '48ae00000'])
        h = facts['392e00000']
        self.assertEqual((h['kind'], h['mailbox'], h['mailbox_rpm']), ('hdmi', '392e08000.mailbox', 'active'))
        self.assertEqual(sorted(h['dart_rpm']), ['392300000.iommu', '392340000.iommu'])
        self.assertEqual([(v['consumer'], v['name'], v['domain'], v['always_on'], v['shared'])
                          for v in h['votes']],
                         [('38b000000.phy', 'usb-aon', 'atc3_usb_aon', True, False),
                          ('38b000000.phy', 'common', 'atc3_common', False, False),
                          ('38b000000.phy', 'wrapper', 'atc3_phymxwrap', False, False),
                          ('38b24c000.mux', 'usb-aon', 'atc3_usb_aon', True, False),
                          ('38b24c000.mux', 'common', 'atc3_common', False, False)])
        u = facts['2b2e00000']
        self.assertEqual(u['kind'], 'usb-c')
        self.assertEqual(len(u['votes']), 15)
        self.assertTrue(all(v['shared'] for v in u['votes']))
        self.assertEqual(facts['48ae00000']['kind'], 'internal')

        report = {r['unit']: r for r in ea.audit(facts.values())}
        for x in USBC:
            self.assertEqual((report[x + '00000']['state'], report[x + '00000']['held']), ('stopped', []))
        self.assertEqual(report['392e00000']['state'], 'live-idle')
        self.assertEqual(report['392e00000']['held'], [
            'coprocessor firmware (mailbox runtime-active)',
            'display controller (fControllerPowerState 1)',
            '38b000000.phy holds atc3_common', '38b000000.phy holds atc3_phymxwrap',
            '38b24c000.mux holds atc3_common'])
        self.assertEqual(report['48ae00000']['state'], 'live-in-use')
        s = ea.summarize(report.values())
        self.assertEqual(s['states'], {'usb-c/stopped': 3, 'hdmi/live-idle': 1, 'internal/live-in-use': 1})
        self.assertEqual(len(s['external_held']), 5)

    def test_usbc_port_in_use_is_shared(self):
        t = j716c(self.tmp, usbc_mbox=('active', 'suspended', 'suspended'),
                  typec_common=('active', 'suspended', 'suspended'))
        log = boot_log()
        log['2b2e00000']['hard'] = 1
        report = {r['unit']: r for r in ea.audit(self.run_collect(t, log).values())}
        self.assertEqual(report['2b2e00000']['state'], 'live-in-use')
        self.assertEqual(report['2b2e00000']['held'], ['coprocessor firmware (mailbox runtime-active)'])
        self.assertTrue(any('2a324c000.mux holds atc0_common' in w for w in report['302e00000']['reasons']))
        self.assertEqual(report['302e00000']['held'], [])

    def test_hdmi_unbound_and_idle_off(self):
        t = j716c(self.tmp, hdmi_driver=None)
        self.assertEqual(ea.classify(self.run_collect(t, boot_log())['392e00000'])[0], 'unbound')
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        # what a working HDMI idle-off would look like: firmware stopped, votes dropped
        t = j716c(self.tmp, hdmi_mbox='suspended', hdmi_votes='suspended')
        state, held, _ = ea.classify(self.run_collect(t, boot_log())['392e00000'])
        self.assertEqual((state, held), ('stopped', []))

    def test_no_log(self):
        t = j716c(self.tmp)
        report = {r['unit']: r for r in ea.audit(self.run_collect(t, None).values())}
        self.assertEqual(report['392e00000']['state'], 'live-unknown')
        self.assertEqual(report['2b2e00000']['state'], 'stopped')


class Main(unittest.TestCase):

    def test_facts_round_trip(self):
        (TOP / 'build').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='extaudit-', dir=TOP / 'build') as d:
            t = j716c(Path(d) / 'tree')
            facts = ea.collect(root=t.dt, sysfs=t.sys, klog=boot_log())
            f = Path(d) / 'facts.json'
            f.write_text(json.dumps(dict(pipelines=facts)))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(ea.main(['--facts', str(f), '--json']), 0)
            got = json.loads(out.getvalue())
            self.assertEqual(got['summary']['states'],
                             {'usb-c/stopped': 3, 'hdmi/live-idle': 1, 'internal/live-in-use': 1})
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                ea.main(['--facts', str(f)])
            self.assertIn('392e00000.dcp hdmi     live-idle', out.getvalue())


if __name__ == '__main__':
    unittest.main()
