#!/usr/bin/python3 -IB
"""Classify each display pipeline's idle power state from read-only evidence.

Never opens a device node, never writes sysfs, needs no privilege. Sources:
  * the live device tree (/sys/firmware/devicetree/base): which DCPs exist,
    their connector, mailbox, DARTs, PHYs and display crossbars, and which
    PMGR domains those consumers vote on;
  * runtime PM attributes under /sys: the coprocessor mailbox, the DARTs and
    the genpd virtual devices (genpd:N:<dev>) that carry each domain vote;
  * the current boot's kernel log (journalctl -k -b, or --klog FILE): the
    firmware's own power-state lines and the driver's idle-off failures.

Why these signals (build 58 source, see EXTERNAL.md):
  * apple_mbox_start()/apple_mbox_stop() take and drop a runtime PM reference,
    and RTKit stops the mailbox when it detaches from a stopped coprocessor,
    so a DCP mailbox's runtime status says whether the host keeps that DCP's
    firmware live.
  * The display DARTs have no power-domains on this tree and their dark mode
    (apple_dart_power_dark()) is a software flag, so their runtime status says
    nothing about power: a DART of an idle-off pipeline stays "active".
  * A genpd virtual device is one consumer's vote on one PMGR domain. A vote
    on a domain marked apple,always-on changes nothing and is not counted.

  extaudit.py                 table for this machine
  extaudit.py --json          one JSON object (facts and verdicts)
  extaudit.py --klog FILE     take the kernel log from FILE (seconds-first lines)
  extaudit.py --facts FILE    classify recorded facts (extaudit --json output)
"""
import argparse, json, os, re, struct, subprocess, sys
from pathlib import Path

DT = Path('/sys/firmware/devicetree/base')
SYS = Path('/sys')

# ---------------------------------------------------------------- pure logic

POWER_LINE = re.compile(r'hard_power_state (\d+) fTimingsUpdatePowerState (\d+) '
                        r'fControllerPowerState (\d+) fSoftPowerState (\d+)')
HPD_LINE = re.compile(r'DP2HDMI HPD connected:(-?\d+)')
DEV_LINE = re.compile(r'apple-dcp ([0-9a-f]+)\.dcp: (.*)$')
IDLE_LINE = re.compile(r'dcpext idle: (.*?)\s*$')
# Build 58's dcpext idle messages (dcp.c, dcp-v27-sleep.inc): every dev_err and
# dev_warn, and the info line that leaves the pipe on, is a failure. The benign
# ones are the debug lines (deferrals, "woke in", "powered off in", "wake cycled
# coprocessor") and the wake retry. A message not listed here counts as a
# failure, so a new one is flagged rather than missed.
IDLE_BENIGN = re.compile(r'deferring|^woke in |^V27 wake cycled coprocessor$|; retrying$')
IDLE_OFF = re.compile(r'^powered off in ')


def parse_klog(lines):
    """Per DCP unit address: last firmware power state, last HDMI HPD sample,
    idle-off failures, logged idle-offs (debug only) and the time of the last
    line (seconds since boot). Lines start with that time, see kernel_log()."""
    out = {}
    for line in lines:
        m = DEV_LINE.search(line)
        if not m:
            continue
        unit, text = m.groups()
        rec = out.setdefault(unit, dict(hard=None, ctrl=None, hpd=None,
                                        idle_failures=[], idle_offs=0, last_s=None))
        try:
            rec['last_s'] = float(line.split(None, 1)[0])
        except (ValueError, IndexError):
            pass
        p = POWER_LINE.search(text)
        if p:
            rec['hard'], rec['ctrl'] = int(p.group(1)), int(p.group(3))
        h = HPD_LINE.search(text)
        if h:
            rec['hpd'] = int(h.group(1))
        i = IDLE_LINE.search(text)
        if i:
            what = i.group(1)
            if IDLE_OFF.search(what):
                rec['idle_offs'] += 1
            elif not IDLE_BENIGN.search(what):
                rec['idle_failures'].append(what)
    return out


def _vote_text(v):
    return '%s holds %s' % (v['consumer'], v['domain'])


def classify(p):
    """Verdict for one pipeline's facts (a dict, see collect()).

    Returns (state, held, reasons). state is one of 'unbound', 'no-signal',
    'stopped', 'live-in-use', 'live-idle', 'live-unknown'. held lists what the
    host keeps powered for this pipeline: its firmware, its display controller
    and its own domain votes (always-on domains and votes of consumers shared
    with other pipelines are left out). reasons explains the verdict."""
    reasons, held = [], []
    if not p.get('driver'):
        return 'unbound', held, ['no driver bound to the DCP']
    own = [v for v in p.get('votes', []) if v.get('status') == 'active'
           and not v.get('always_on')]
    for v in own:
        (reasons if v.get('shared') else held).append(
            _vote_text(v) + (' (shared consumer: not attributed to this pipeline)'
                             if v.get('shared') else ''))
    k = p.get('klog') or {}
    if k.get('idle_failures'):
        reasons.append('idle-off failures logged: ' + '; '.join(k['idle_failures'][:3]))
    mbox = p.get('mailbox_rpm')
    if mbox is None:
        return 'no-signal', held, reasons + ['mailbox runtime PM not visible']
    if mbox == 'suspended':
        reasons.insert(0, 'coprocessor mailbox runtime-suspended: firmware stopped')
        darts = p.get('dart_rpm') or {}
        if darts and all(s == 'active' for s in darts.values()):
            reasons.append('its DARTs still report runtime-active: telemetry only, '
                           'not power (no power-domains; dark mode is a software flag)')
        return 'stopped', held, reasons
    if mbox != 'active':
        return 'no-signal', held, reasons + ['mailbox runtime status %r' % mbox]
    held.insert(0, 'coprocessor firmware (mailbox runtime-active)')
    hard, ctrl, hpd, kind = k.get('hard'), k.get('ctrl'), k.get('hpd'), p.get('kind')
    if hard == 1:
        reasons.insert(0, 'firmware reports the display powered (hard_power_state 1)')
        return 'live-in-use', held, reasons
    if hard == 0:
        if ctrl == 1:
            held.insert(1, 'display controller (fControllerPowerState 1)')
        if kind == 'hdmi':
            reasons.insert(0, {0: 'HDMI HPD low at the last sample',
                               1: 'HDMI sink present, display off'}.get(
                hpd, 'no HDMI HPD sample in the log'))
            reasons.append('HDMI pipelines are outside the firmware-27 idle-off '
                           '(dcp_v27_ext_idle_capable(), build 58 to main)')
        elif kind == 'usb-c':
            reasons.insert(0, 'USB-C pipeline live with its display off: idle-off '
                              'not reached (deferral, failure or a held route)')
        else:
            reasons.insert(0, 'internal pipeline live with its display off')
        return 'live-idle', held, reasons
    reasons.insert(0, "no firmware power-state line in this boot's log")
    return 'live-unknown', held, reasons


def summarize(report):
    """Counts by state and kind, and everything held by external pipelines."""
    out = dict(states={}, external_held=[])
    for r in report:
        key = '%s/%s' % (r['kind'], r['state'])
        out['states'][key] = out['states'].get(key, 0) + 1
        if r['kind'] != 'internal':
            out['external_held'] += ['%s.dcp: %s' % (r['unit'], h) for h in r['held']]
    return out


# ---------------------------------------------------------------- collection

def _read(path):
    try:
        return path.read_bytes()
    except OSError:
        return None


def _text(path):
    raw = _read(path)
    return raw.decode(errors='replace').strip('\0').strip() if raw is not None else None


def _strings(path):
    t = _text(path)
    return [s for s in t.split('\0')] if t else []


def _cells(path):
    raw = _read(path)
    if not raw or len(raw) % 4:
        return []
    return list(struct.unpack('>%dI' % (len(raw) // 4), raw))


def _phandles(root):
    out = {}
    for ph in root.rglob('phandle'):
        cells = _cells(ph)
        if len(cells) == 1:
            out[cells[0]] = ph.parent
    return out


def _unit(node):
    return node.name.split('@', 1)[1] if '@' in node.name else None


def _devname(node):
    """Platform device name of a DT node (unit address, then node name)."""
    return '%s.%s' % (_unit(node), node.name.split('@', 1)[0])


def _ncells(node, prop):
    c = _cells(node / prop)
    return c[0] if c else 0


def _refs(node, prop, cells_prop, ph):
    """Nodes referenced by a phandle-list property (phandle plus N args)."""
    out, vals, i = [], _cells(node / prop), 0
    while i < len(vals):
        target = ph.get(vals[i])
        if target is None:
            break
        out.append(target)
        i += 1 + _ncells(target, cells_prop)
    return out


def _votes(consumer, ph, sysfs):
    """One entry per PMGR domain the consumer node names: the domain, whether
    it is always-on, and the runtime status of the consumer's vote on it."""
    names = _strings(consumer / 'power-domain-names')
    doms = _refs(consumer, 'power-domains', '#power-domain-cells', ph)
    dev = _devname(consumer)
    out = []
    for idx, dom in enumerate(doms):
        if len(doms) > 1:
            st = _text(sysfs / 'devices' / ('genpd:%d:%s' % (idx, dev)) / 'power' / 'runtime_status')
        else:
            st = _text(sysfs / 'bus' / 'platform' / 'devices' / dev / 'power' / 'runtime_status')
        out.append(dict(consumer=dev, name=names[idx] if idx < len(names) else str(idx),
                        domain=_text(dom / 'label') or dom.name,
                        always_on=(dom / 'apple,always-on').exists(), status=st))
    return out


def collect(root=DT, sysfs=SYS, klog=None):
    ph = _phandles(root)
    platform = sysfs / 'bus' / 'platform' / 'devices'
    pipelines, users = [], {}
    for soc in sorted(root.glob('soc@*')):
        for node in sorted(soc.glob('dcp@*')):
            comp = _strings(node / 'compatible')
            if _text(node / 'status') not in (None, 'okay', 'ok'):
                continue
            unit = _unit(node)
            conn = _text(node / 'apple,connector-type')
            ext = any('dcpext' in c for c in comp)
            hdmi = conn == 'HDMI-A' or (node / 'hdmi-hpd-gpios').exists()
            kind = 'internal' if not ext else ('hdmi' if hdmi else 'usb-c')
            p = dict(unit=unit, kind=kind, compatible=comp, connector=conn)
            drv = platform / ('%s.dcp' % unit) / 'driver'
            p['driver'] = os.path.basename(os.readlink(drv)) if drv.is_symlink() else None
            mb = _refs(node, 'mboxes', '#mbox-cells', ph)
            p['mailbox'] = _devname(mb[0]) if mb else None
            p['mailbox_rpm'] = (_text(platform / p['mailbox'] / 'power' / 'runtime_status')
                                if p['mailbox'] else None)
            darts = _refs(node, 'iommus', '#iommu-cells', ph)
            if (node / 'piodma').is_dir():
                darts += _refs(node / 'piodma', 'iommus', '#iommu-cells', ph)
            p['dart_rpm'] = {_devname(d): _text(platform / _devname(d) / 'power' / 'runtime_status')
                             for d in darts}
            consumers = (_refs(node, 'phys', '#phy-cells', ph) +
                         _refs(node, 'mux-controls', '#mux-control-cells', ph))
            p['votes'] = []
            for c in consumers:
                users.setdefault(_devname(c), set()).add(unit)
                p['votes'] += _votes(c, ph, sysfs)
            p['klog'] = (klog or {}).get(unit)
            pipelines.append(p)
    for p in pipelines:
        for v in p['votes']:
            v['shared'] = len(users.get(v['consumer'], ())) > 1
    return pipelines


def kernel_log(path=None):
    """This boot's kernel log as seconds-first lines, parsed (None if unreadable)."""
    if path is not None:
        text = Path(path).read_text(errors='replace')
    else:
        try:
            text = subprocess.run(['journalctl', '-k', '-b', '-o', 'short-monotonic',
                                   '--no-pager', '-q'], capture_output=True, text=True,
                                  timeout=30, check=False).stdout
        except (OSError, subprocess.TimeoutExpired):
            return None
    lines = [re.sub(r'^\[ *([0-9.]+)\] \S+ kernel: ', r'\1 ', l) for l in text.splitlines()]
    return parse_klog(lines)


def audit(facts):
    report = []
    for p in facts:
        state, held, reasons = classify(p)
        report.append(dict(p, state=state, held=held, reasons=reasons))
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--facts', type=Path, help='classify recorded facts (extaudit --json)')
    ap.add_argument('--klog', type=Path, help='kernel log file instead of journalctl')
    ap.add_argument('--no-log', action='store_true', help='skip the kernel log')
    args = ap.parse_args(argv)
    if args.facts:
        facts = json.loads(args.facts.read_text())
        facts = facts.get('pipelines', facts) if isinstance(facts, dict) else facts
    else:
        klog = None if args.no_log else kernel_log(args.klog)
        facts = collect(klog=klog)
    report = audit(facts)
    if args.json:
        json.dump(dict(pipelines=report, summary=summarize(report)), sys.stdout,
                  indent=1, sort_keys=True, default=sorted)
        print()
        return 0
    for r in report:
        print('%s.dcp %-8s %-12s' % (r['unit'], r['kind'], r['state']))
        for h in r['held']:
            print('    held: %s' % h)
        for x in r['reasons']:
            print('    why:  %s' % x)
    s = summarize(report)
    print('states: ' + ', '.join('%s %d' % kv for kv in sorted(s['states'].items())))
    return 0


if __name__ == '__main__':
    sys.exit(main())
