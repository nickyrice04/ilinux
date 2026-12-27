#!/usr/bin/python3 -IB
"""Read-only power, device and runtime-PM snapshot of a T6050 J716c for the 58 vs 79 trial.

  python3 -IB probe.py [--baseline FILE] [--deadline S]

Prints one JSON object (schema bridge79.power.probe/1) to stdout and nothing else.
Exit 0 pass, 1 regression, 2 unavailable.

Reads only /proc and /sys files. Never opens /dev, debugfs or /sys/power, never
writes, never spawns a process, never loads a module and never changes a setting.
Records no serial numbers, MAC or Bluetooth addresses, USB ids or names, UUIDs,
host names, network names, user paths or kernel command lines.

--root DIR (tests only) points at a fixture tree with the layout of / (proc, sys).
"""
import json
import os
import re
import sys
import time

SCHEMA = 'bridge79.power.probe/1'
BOARD = b'apple,j716c'
SOC = b'apple,t6050'
BUILDS = {'7.3.0-1-58-ARCH': '58', '7.3.0-1-79-ARCH': '79'}
SETTLE_S = 240            # uptime before runtime-PM fractions are judged
DIE_RISK_MC = 85000
DIE_REGRESSION_MC = 95000
# pmgr nodes that carry power-domain state in the device tree
DOMAIN_FLAGS = ('apple,always-on', 'apple,firmware-owned', 'apple,no-auto-pm', 'apple,min-state')
PM_DT_PROPS = ('apple,keep-live-across-sleep', 'apple,sleep-wakeup-path')
# SMC sensors read by label; hwmon indices move between builds (58 PSTR is "power-PSTR",
# 79 renames the node to "power-pstr"), so an index would be a false positive.
SMC_LABELS = {'Total System Power': 'system_mW', 'AC Input Power': 'ac_input_mW',
              'Heatpipe Power': 'heatpipe_mW', '3.8 V Rail Power': 'rail_3v8_mW'}
REQUIRED_CONTEXT = ('die_mC', 'ac_online', 'battery_present', 'system_mW')
SAFE_NAME = re.compile(r'^[A-Za-z0-9_.:@,+\-]{1,64}$')
IRQ_KEY = re.compile(r'[^A-Za-z0-9_.:@,+/\-]')
MAC_LIKE = re.compile(r'([0-9A-Fa-f]{2}[:_-]){5}[0-9A-Fa-f]{2}')
UNTESTED = ['s2idle and deep sleep entry or resume', 'battery drain and battery-only idle power',
            'USB-C, Thunderbolt and display hotplug', 'audio playback through the speaker guard',
            'accelerated rendering', 'storage under load', 'Wi-Fi and Bluetooth traffic',
            'domain on/off state (debugfs only; inferred from consumers here)',
            'clock rates (debugfs only)', 'watchdog expiry and reset']


class Unavailable(Exception):
    pass


class Reader:
    """All file access goes through here so the read set is auditable and fixture-testable."""

    def __init__(self, root='/', deadline=4.0):
        self.root = root.rstrip('/') or '/'
        self.t0 = time.monotonic()
        self.deadline = deadline
        self.reads = 0

    def p(self, rel):
        rel = rel.lstrip('/')
        if not (rel.startswith('sys/') or rel.startswith('proc/')):
            raise PermissionError('probe reads only /sys and /proc: ' + rel)
        if rel.startswith('sys/kernel/debug') or rel.startswith('sys/power'):
            raise PermissionError('excluded path: ' + rel)
        return os.path.join(self.root, rel)

    def check_time(self):
        if time.monotonic() - self.t0 > self.deadline:
            raise TimeoutError('deadline')

    def raw(self, rel, limit=4096):
        self.reads += 1
        if self.reads % 64 == 0:
            self.check_time()
        try:
            with open(self.p(rel), 'rb') as fh:
                return fh.read(limit)
        except (OSError, ValueError):
            return None

    def text(self, rel):
        b = self.raw(rel)
        if b is None:
            return None
        return b.decode('utf-8', 'replace').strip()

    def int(self, rel):
        t = self.text(rel)
        try:
            return int(t)
        except (TypeError, ValueError):
            return None

    def ls(self, rel):
        try:
            return sorted(os.listdir(self.p(rel)))
        except OSError:
            return []

    def link(self, rel):
        try:
            return os.path.basename(os.readlink(self.p(rel)))
        except OSError:
            return None

    def exists(self, rel):
        return os.path.lexists(self.p(rel))


def safe(name):
    if name is None:
        return None
    if MAC_LIKE.search(name):
        return '<redacted>'
    return name if SAFE_NAME.match(name) else '<other>'


def irq_key(text):
    if MAC_LIKE.search(text):
        return '<redacted>'
    return IRQ_KEY.sub('_', text.replace(' ', '_'))[:80] or '<none>'


def be32(b):
    if not b or len(b) % 4:
        return []
    return [int.from_bytes(b[i:i + 4], 'big') for i in range(0, len(b), 4)]


def dt_strings(b):
    return [] if not b else [s.decode('ascii', 'replace') for s in b.rstrip(b'\0').split(b'\0')]


# ---------------------------------------------------------------- identity

def identity(r):
    compat = r.raw('proc/device-tree/compatible') or b''
    parts = compat.rstrip(b'\0').split(b'\0')
    release = r.text('proc/sys/kernel/osrelease') or ''
    up = r.text('proc/uptime')
    uptime = float(up.split()[0]) if up else None
    trial = r.raw('proc/device-tree/chosen/aurora,trial')
    return {
        'board_ok': BOARD in parts and SOC in parts,
        'release': release,
        'build': BUILDS.get(release, 'other'),
        'uptime_s': round(uptime, 1) if uptime is not None else None,
        'trial': trial is not None,
    }


# ---------------------------------------------------------------- context

def context(r):
    ctx = {}
    hw = {}
    for h in r.ls('sys/class/hwmon'):
        name = r.text(f'sys/class/hwmon/{h}/name')
        if name:
            hw.setdefault(name, []).append(h)
    die = hw.get('macsmc_soc_die', [])
    ctx['die_mC'] = r.int(f'sys/class/hwmon/{die[0]}/temp1_input') if die else None
    smc = {}
    for h in hw.get('macsmc_hwmon', []):
        for f in r.ls(f'sys/class/hwmon/{h}'):
            if not f.endswith('_label') or not f.startswith('power'):
                continue
            label = r.text(f'sys/class/hwmon/{h}/{f}')
            key = SMC_LABELS.get(label)
            if key:
                v = r.int(f'sys/class/hwmon/{h}/{f[:-6]}_input')
                smc[key] = None if v is None else round(v / 1000)
    for key in SMC_LABELS.values():
        ctx[key] = smc.get(key)
    psy = 'sys/class/power_supply'
    ctx['ac_online'] = r.int(f'{psy}/macsmc-ac/online')
    bat = f'{psy}/macsmc-battery'
    ctx['battery_present'] = r.int(f'{bat}/present')
    ctx['battery_status'] = r.text(f'{bat}/status')
    ctx['battery_percent'] = r.int(f'{bat}/capacity')
    pw = r.int(f'{bat}/power_now')
    ctx['battery_power_mW'] = None if pw is None else round(pw / 1000)
    t = r.int(f'{bat}/temp')
    ctx['battery_temp_mC'] = None if t is None else t * 100
    zones = {}
    for z in r.ls('sys/class/thermal'):
        if not z.startswith('thermal_zone'):
            continue
        typ = safe(r.text(f'sys/class/thermal/{z}/type'))
        zones[typ or z] = r.int(f'sys/class/thermal/{z}/temp')
    ctx['thermal_zones'] = zones
    temps = [v for v in zones.values() if isinstance(v, int)] + ([ctx['die_mC']] if ctx['die_mC'] else [])
    ctx['max_mC'] = max(temps) if temps else None
    la = r.text('proc/loadavg')
    if la:
        f = la.split()
        ctx['loadavg1'] = float(f[0])
        ctx['procs_running'] = int(f[3].split('/')[0])
    ctx['sleep_params'] = {p: r.text(f'sys/module/apple_sleep/parameters/{p}')
                           for p in r.ls('sys/module/apple_sleep/parameters')}
    ctx['aspm_policy'] = None
    pol = r.text('sys/module/pcie_aspm/parameters/policy')
    if pol:
        m = re.search(r'\[([a-z]+)\]', pol)
        ctx['aspm_policy'] = m.group(1) if m else None
    ctx['watchdog'] = {k: r.text(f'sys/module/watchdog/parameters/{k}')
                       for k in ('open_timeout', 'handle_boot_enabled')}
    # 79 adds apple_wdt.hibernation_restore_timeout (apple_wdt.c:108 at eaa4888); read, never written
    ctx['apple_wdt_params'] = {p: r.text(f'sys/module/apple_wdt/parameters/{p}')
                               for p in r.ls('sys/module/apple_wdt/parameters')}
    return ctx


# ---------------------------------------------------------------- devices

def unit_address(of_node_target):
    # '../../firmware/devicetree/base/soc@200000000/usb@2a2280000' -> 'usb@2a2280000'
    return of_node_target.rsplit('/', 1)[-1] if of_node_target else None


def device_record(r, base):
    rec = {}
    rec['driver'] = r.link(f'{base}/driver')
    st = r.text(f'{base}/power/runtime_status')
    rec['runtime_status'] = st
    if st in ('active', 'suspended', 'suspending', 'resuming', 'error'):
        rec['active_ms'] = r.int(f'{base}/power/runtime_active_time')
        rec['suspended_ms'] = r.int(f'{base}/power/runtime_suspended_time')
    ctl = r.text(f'{base}/power/control')
    if ctl:
        rec['control'] = ctl
    wk = r.text(f'{base}/power/wakeup')
    if wk:
        rec['wakeup'] = wk
    try:
        tgt = os.readlink(r.p(f'{base}/of_node'))
        rec['of'] = unit_address(tgt)
    except OSError:
        pass
    return rec


def devices(r):
    out = {}
    for name in r.ls('sys/bus/platform/devices'):
        out['platform:' + safe(name)] = dict(device_record(r, f'sys/bus/platform/devices/{name}'), bus='platform')
    for name in r.ls('sys/bus/pci/devices'):
        base = f'sys/bus/pci/devices/{name}'
        rec = device_record(r, base)
        rec['bus'] = 'pci'
        rec['power_state'] = r.text(f'{base}/power_state')
        link = {}
        for a in ('clkpm', 'l0s_aspm', 'l1_aspm', 'l1_1_aspm', 'l1_2_aspm'):
            v = r.text(f'{base}/link/{a}')
            link[a] = None if v is None else v == '1'
        if any(v is not None for v in link.values()):
            rec['link'] = link
        out['pci:' + safe(name)] = rec
    for name in r.ls('sys/bus/genpd/devices'):
        out['genpd:' + safe(name)] = dict(device_record(r, f'sys/bus/genpd/devices/{name}'), bus='genpd')
    # USB: counts only. Attached devices are user data; never record their ids or names.
    usb = r.ls('sys/bus/usb/devices')
    return out, {'usb_attached': sum(1 for u in usb if re.fullmatch(r'\d+-\d+(\.\d+)*', u)),
                 'usb_hosts': sum(1 for u in usb if re.fullmatch(r'usb\d+', u))}


def classes(r):
    """Counts that match the recorded trial's detection checks."""
    c = {}
    c['typec_ports'] = len([p for p in r.ls('sys/class/typec') if re.fullmatch(r'port\d+', p)])
    c['sound_cards'] = len([p for p in r.ls('sys/class/sound') if re.fullmatch(r'card\d+', p)])
    c['backlight'] = len(r.ls('sys/class/backlight'))
    c['thermal_zones'] = len([p for p in r.ls('sys/class/thermal') if p.startswith('thermal_zone')])
    c['power_supplies'] = len(r.ls('sys/class/power_supply'))
    c['hwmon'] = len(r.ls('sys/class/hwmon'))
    c['wakeup_sources'] = len(r.ls('sys/class/wakeup'))
    c['genpd_providers'] = len(r.ls('sys/bus/genpd_provider/devices'))
    c['genpd_consumers'] = len(r.ls('sys/bus/genpd/devices'))
    return c


# ---------------------------------------------------------------- device tree power fingerprint

DOMAIN_PARENTS = ('power-management@', 'pmp-report@')


def dt_domains(r):
    """Power domains in the live tree (pmgr states, PMC floors, PMP report entries): label -> flags."""
    out = {}
    base = 'proc/device-tree'
    for soc in r.ls(base):
        if not soc.startswith('soc@'):
            continue
        for pm in r.ls(f'{base}/{soc}'):
            if not pm.startswith(DOMAIN_PARENTS):
                continue
            for node in r.ls(f'{base}/{soc}/{pm}'):
                nb = f'{base}/{soc}/{pm}/{node}'
                if not r.exists(f'{nb}/#power-domain-cells'):
                    continue
                label = dt_strings(r.raw(f'{nb}/label'))
                label = label[0] if label else node
                status = dt_strings(r.raw(f'{nb}/status'))
                rec = {'node': f'{soc}/{pm}/{node}', 'enabled': (status[0] if status else 'okay') in ('okay', 'ok')}
                for flag in DOMAIN_FLAGS:
                    if r.exists(f'{nb}/{flag}'):
                        v = be32(r.raw(f'{nb}/{flag}'))
                        rec[flag.split(',', 1)[1]] = v[0] if v else True
                ph = be32(r.raw(f'{nb}/phandle'))
                if ph:
                    rec['phandle'] = ph[0]
                parents = be32(r.raw(f'{nb}/power-domains'))
                if parents:
                    rec['parent_phandles'] = parents
                key = safe(label)
                if key in out:
                    key = safe(f'{label}@{node}')
                out[key] = rec
    return out


def infer_domains(r, domains, devs):
    """Infer which domains Linux must keep on, from bound consumers' runtime-PM state.

    The on/off state itself is only in debugfs (pm_genpd_summary), so this is an inference:
    a domain is held while a bound consumer is active or has no runtime PM, while a child
    domain is held, or while it is always-on. Firmware-owned domains are outside Linux's control.
    """
    by_ph = {rec['phandle']: label for label, rec in domains.items() if 'phandle' in rec}
    holders = {label: [] for label in domains}
    consumers = {label: 0 for label in domains}
    for key, rec in devs.items():
        if rec.get('bus') != 'platform':
            continue
        name = key.split(':', 1)[1]
        if r.exists(f'sys/bus/platform/devices/{name}/of_node/#power-domain-cells'):
            continue  # a domain node itself: its parents are handled as subdomains below
        pds = be32(r.raw(f'sys/bus/platform/devices/{name}/of_node/power-domains'))
        labels = [by_ph.get(ph) for ph in pds]
        for i, label in enumerate(labels):
            if label is None:
                continue
            consumers[label] += 1
            if not rec.get('driver'):
                continue
            st = rec.get('runtime_status')
            if len(labels) > 1:
                virt = devs.get(f'genpd:genpd:{i}:{name}')
                if virt is not None:
                    st = virt.get('runtime_status')
            if st in ('active', 'resuming', 'suspending', 'unsupported', 'error'):
                holders[label].append(f'{name}:{st}')
    children = {label: [] for label in domains}
    for label, rec in domains.items():
        for ph in rec.get('parent_phandles', []):
            parent = by_ph.get(ph)
            if parent in children:
                children[parent].append(label)
    state = {}

    def resolve(label, depth=0):
        if label in state:
            return state[label]
        rec = domains[label]
        if not rec['enabled']:
            st = 'disabled'
        elif rec.get('always-on'):
            st = 'always-on'
        elif rec.get('firmware-owned'):
            st = 'firmware-owned'
        else:
            st = 'held' if holders[label] else 'releasable'
            if st == 'releasable' and depth < 16:
                for c in children[label]:
                    if resolve(c, depth + 1) in ('held', 'always-on'):
                        st = 'held'
                        holders[label].append('child:' + c)
                        break
        state[label] = st
        return st

    for label in domains:
        resolve(label)
    return {label: {'state': state[label], 'consumers': consumers[label],
                    'holders': sorted(holders[label])[:8]} for label in domains}


def dt_sleep_props(r, devs):
    """Which bound devices carry sleep-related DT flags (79 adds keep-live-across-sleep to six DARTs)."""
    out = {}
    for key, rec in devs.items():
        if rec.get('bus') != 'platform':
            continue
        name = key.split(':', 1)[1]
        for p in PM_DT_PROPS:
            if r.exists(f'sys/bus/platform/devices/{name}/of_node/{p}'):
                out.setdefault(p, []).append(name)
    return {k: sorted(v) for k, v in out.items()}


# ---------------------------------------------------------------- counters

def wakeups(r):
    out = {}
    for w in r.ls('sys/class/wakeup'):
        base = f'sys/class/wakeup/{w}'
        name = safe(r.text(f'{base}/name')) or w
        rec = {k: r.int(f'{base}/{k}') for k in ('event_count', 'active_count', 'wakeup_count',
                                                   'expire_count', 'total_time_ms')}
        key = name
        n = 2
        while key in out:
            key = f'{name}#{n}'
            n += 1
        out[key] = rec
    return out


def interrupts(r):
    """Per-IRQ totals across CPUs, keyed by hwirq + action name (no numbers that move between boots)."""
    raw = r.raw('proc/interrupts', limit=1 << 20)
    if raw is None:
        return None
    lines = raw.decode('utf-8', 'replace').splitlines()
    if not lines:
        return None
    ncpu = len(lines[0].split())
    out = {}
    for line in lines[1:]:
        parts = line.split()
        if not parts or not parts[0].endswith(':'):
            continue
        counts = []
        for tok in parts[1:1 + ncpu]:
            if tok.isdigit():
                counts.append(int(tok))
            else:
                break
        rest = parts[1 + len(counts):]
        irq = parts[0][:-1]
        if irq.isdigit():
            # "<chip> <hwirq> <trigger> <action>": the Linux irq number moves between boots, these do not
            key = irq_key('/'.join(rest))
        else:
            key = 'ipi:' + irq_key(irq)
        out[key] = out.get(key, 0) + sum(counts)
    return out


def counter_sanity(first, second, uptime):
    """Drift between two reads a moment apart: monotonic counters may not fall."""
    drifted = []
    for key, a in first.items():
        b = second.get(key)
        if b is None:
            continue
        for f in ('active_ms', 'suspended_ms'):
            x, y = a.get(f), b.get(f)
            if isinstance(x, int) and isinstance(y, int) and y < x:
                drifted.append({'subject': key, 'counter': f, 'detail': f'fell from {x} to {y}'})
        x, y = a.get('active_ms'), a.get('suspended_ms')
        if isinstance(x, int) and isinstance(y, int) and uptime:
            if x < 0 or y < 0:
                drifted.append({'subject': key, 'counter': 'runtime', 'detail': 'negative time'})
            elif x + y > uptime * 1000 * 1.02 + 2000:
                drifted.append({'subject': key, 'counter': 'runtime',
                                'detail': f'active+suspended {x + y} ms exceeds uptime'})
    return drifted


# ---------------------------------------------------------------- evaluation

def fraction_suspended(rec):
    a, s = rec.get('active_ms'), rec.get('suspended_ms')
    if not isinstance(a, int) or not isinstance(s, int) or a + s <= 0:
        return None
    return s / (a + s)


def device_alias(key, rec):
    """Fallback identity across DT node renames: platform bus + DT unit address."""
    if rec.get('bus') == 'platform' and rec.get('of') and '@' in rec['of']:
        return 'platform@' + rec['of'].split('@', 1)[1]
    return None


def pair_devices(bdevs, ndevs):
    """Pair baseline and current devices by exact key, then by a DT unit address that is
    unique among the leftovers on both sides. pmgr pwrstate children share unit addresses
    (three @100 nodes on 58), so an address is never used when ambiguous: a plain
    alias map would collapse them and hide a missing device."""
    pairs = [(k, k) for k in bdevs if k in ndevs]
    left_b = [k for k in bdevs if k not in ndevs]
    left_n = [k for k in ndevs if k not in bdevs]

    def index(keys, devs):
        idx = {}
        for k in keys:
            a = device_alias(k, devs[k])
            if a:
                idx.setdefault(a, []).append(k)
        return idx
    ib, i_n = index(left_b, bdevs), index(left_n, ndevs)
    missing, used = [], set()
    for k in left_b:
        a = device_alias(k, bdevs[k])
        if a and len(ib.get(a, ())) == 1 and len(i_n.get(a, ())) == 1:
            pairs.append((k, i_n[a][0]))
            used.add(i_n[a][0])
        else:
            missing.append(k)
    new = [k for k in left_n if k not in used]
    return pairs, missing, new


def evaluate(snap, base=None):
    findings = []

    def add(fid, sev, subject, detail):
        findings.append({'id': fid, 'severity': sev, 'subject': subject, 'detail': detail})

    ctx, k = snap['context'], snap['kernel']
    settled = (k.get('uptime_s') or 0) >= SETTLE_S
    # absolute rules
    for key in REQUIRED_CONTEXT:
        if ctx.get(key) is None:
            add('context-missing', 'regression', key, 'required power or thermal reading absent')
    die = ctx.get('die_mC')
    if isinstance(die, int):
        if die >= DIE_REGRESSION_MC:
            add('thermal-limit', 'regression', 'die_mC', f'{die} m°C at or above {DIE_REGRESSION_MC}')
        elif die >= DIE_RISK_MC:
            add('thermal-high', 'risk', 'die_mC', f'{die} m°C at or above {DIE_RISK_MC}')
        elif not (5000 <= die <= 130000):
            add('sensor-implausible', 'regression', 'die_mC', f'{die} m°C outside 5-130 °C')
    for key, rec in snap['devices'].items():
        if rec.get('runtime_status') == 'error':
            add('runtime-error', 'regression', key, 'runtime PM in error state')
    for d in snap['counters']['drifted']:
        add('counter-drift', 'regression', d['subject'], d['counter'] + ': ' + d['detail'])
    providers = set(snap['domains']['providers'])
    # Match by device-tree node, not by name: pmgr power states register under their label,
    # but 79's PMC registers its rail floor "soc-vmax" as "pmc-soc-vmax" (pmc.c, eaa4888).
    provider_nodes = set(snap['domains']['provider_nodes'].values())
    for label, rec in snap['domains']['dt'].items():
        if rec['enabled'] and rec['node'] not in provider_nodes:
            add('domain-unregistered', 'regression', label,
                'enabled in the live device tree but no genpd provider registered for its node')
    if base is None:
        return findings, settled
    # baseline comparison
    if base.get('schema') != SCHEMA:
        raise Unavailable('baseline schema mismatch')
    pairs, missing, new = pair_devices(base['devices'], snap['devices'])
    for bkey in missing:
        b = base['devices'][bkey]
        if b.get('driver'):
            add('device-missing', 'regression', bkey, f"bound to {b['driver']} in baseline, absent now")
        else:
            add('device-missing-unbound', 'info', bkey, 'unbound in baseline, absent now')
    for bkey, nkey in pairs:
        b, n = base['devices'][bkey], snap['devices'][nkey]
        if b.get('driver') and not n.get('driver'):
            add('driver-lost', 'regression', nkey, f"bound to {b['driver']} in baseline, unbound now")
        elif b.get('driver') and n.get('driver') != b.get('driver'):
            add('driver-changed', 'risk', nkey, f"{b['driver']} -> {n['driver']}")
        bs, ns = b.get('runtime_status'), n.get('runtime_status')
        if bs in ('active', 'suspended') and ns == 'unsupported':
            add('runtime-pm-lost', 'regression', nkey, f'runtime PM {bs} in baseline, unsupported now')
        bf, nf = fraction_suspended(b), fraction_suspended(n)
        base_settled = (base['kernel'].get('uptime_s') or 0) >= SETTLE_S
        if bf is not None and nf is not None and bf >= 0.9 and nf < 0.5:
            if settled and base_settled and ns == 'active':
                add('stuck-active', 'regression', nkey,
                    f'suspended {bf:.0%} of baseline boot, {nf:.0%} now and active')
            else:
                add('stuck-active-unsettled', 'info', nkey,
                    f'suspended {bf:.0%} -> {nf:.0%}, not judged before {SETTLE_S} s uptime')
        if bf is not None and nf is not None and bf < 0.5 and nf >= 0.9 and settled and base_settled:
            add('newly-idle', 'improvement', nkey, f'suspended {bf:.0%} -> {nf:.0%}')
        if b.get('link') and n.get('link'):
            for a, bv in b['link'].items():
                nv = n['link'].get(a)
                if bv is True and nv is False:
                    add('aspm-lost', 'risk', nkey, f'{a} enabled in baseline, disabled now')
                elif bv is not True and nv is True:
                    add('aspm-gained', 'improvement', nkey, f'{a} newly enabled (policy only; residency unproven)')
                elif bv is not None and nv is None:
                    add('counter-missing', 'risk', nkey, f'link/{a} attribute absent now')
    for nkey in new:
        n = snap['devices'][nkey]
        if n.get('driver'):
            add('device-new', 'info', nkey, f"bound to {n['driver']}, absent in baseline")
    # classes counted by the first trial
    for c, bv in base['classes'].items():
        nv = snap['classes'].get(c)
        if c in ('genpd_consumers', 'hwmon', 'wakeup_sources', 'thermal_zones', 'genpd_providers'):
            if nv is not None and bv is not None and nv < bv:
                add('class-count-fell', 'risk', c, f'{bv} -> {nv}')
            continue
        if nv is not None and bv is not None and nv < bv:
            add('class-count-fell', 'regression', c, f'{bv} -> {nv}')
    # domains
    bdom, ndom = base['domains']['dt'], snap['domains']['dt']
    for label, b in bdom.items():
        n = ndom.get(label)
        if n is None:
            add('domain-missing', 'risk', label, 'present in baseline tree, absent now')
            continue
        for f in set(b) | set(n):
            if f in ('node', 'phandle', 'parent_phandles'):
                continue
            if b.get(f) != n.get(f):
                add('domain-changed', 'info', label, f'{f}: {b.get(f)} -> {n.get(f)}')
    for label in ndom.keys() - bdom.keys():
        add('domain-new', 'info', label, 'not in baseline tree')
    binf, ninf = base['domains'].get('inferred') or {}, snap['domains'].get('inferred') or {}
    for label, b in binf.items():
        n = ninf.get(label)
        if n is None:
            continue
        bs, ns = b['state'], n['state']
        if bs in ('held', 'always-on') and ns == 'releasable':
            add('domain-releasable', 'improvement', label,
                f'{bs} in baseline, no holder now (inferred; on/off needs debugfs)')
        elif bs == 'releasable' and ns in ('held', 'always-on'):
            sev = 'risk' if settled else 'info'
            add('domain-held', sev, label, f"releasable in baseline, {ns} now: {', '.join(n['holders'][:3])}")
    bprov = set(base['domains']['providers'])
    for label in bprov - providers:
        add('provider-missing', 'regression', label, 'genpd provider registered in baseline, absent now')
    # counters: missing sensors and wakeup sources
    for key in base['context']:
        if key in SMC_LABELS.values() and base['context'][key] is not None and ctx.get(key) is None:
            add('counter-missing', 'regression', key, 'SMC sensor present in baseline, absent now')
    for w, bw in base['wakeup'].items():
        nw = snap['wakeup'].get(w)
        if nw is None:
            add('counter-missing', 'risk', 'wakeup:' + w, 'wakeup source present in baseline, absent now')
            continue
    birq, nirq = base.get('irq_rates') or {}, snap.get('irq_rates') or {}
    for key, rate in nirq.items():
        brate = birq.get(key)
        if rate >= 1000 and (brate is None or rate > 10 * max(brate, 1)):
            add('irq-rate', 'risk', key, f'{rate}/s boot average vs {brate}/s in baseline')
    for key, brate in birq.items():
        if brate >= 1 and key not in nirq:
            add('counter-missing', 'info', 'irq:' + key, 'interrupt line absent now')
    # sleep parameters: a changed default is information for the sleep plan
    for p, v in (base['context'].get('sleep_params') or {}).items():
        nv = (ctx.get('sleep_params') or {}).get(p)
        if nv != v:
            add('sleep-param', 'info', p, f'{v} -> {nv}')
    # context mismatches that make device comparisons weaker (never regressions)
    if base['context'].get('ac_online') != ctx.get('ac_online'):
        add('context-mismatch', 'info', 'ac_online', 'AC state differs from baseline')
    bd, nd = base['context'].get('die_mC'), ctx.get('die_mC')
    if isinstance(bd, int) and isinstance(nd, int) and abs(bd - nd) > 8000:
        add('context-mismatch', 'info', 'die_mC', f'{bd} vs {nd} m°C; power figures are not comparable')
    return findings, settled


def snapshot(r, sample_gap=0.15):
    ident = identity(r)
    if not ident['board_ok']:
        raise Unavailable('not a T6050 J716c')
    devs1, usb = devices(r)
    time.sleep(sample_gap)
    devs, usb = devices(r)
    up = identity(r)['uptime_s']
    ctx = context(r)
    ctx.update(usb)
    irq = interrupts(r)
    rates = None
    if irq and up:
        rates = {k: round(v / up, 1) for k, v in irq.items() if v / up >= 0.1}
    providers = r.ls('sys/bus/genpd_provider/devices')
    provider_nodes = {}
    for p in providers:
        try:
            tgt = os.readlink(r.p(f'sys/bus/genpd_provider/devices/{p}/of_node'))
        except OSError:
            continue
        marker = 'devicetree/base/'
        if marker in tgt:
            provider_nodes[safe(p)] = tgt.split(marker, 1)[1]
    doms = dt_domains(r)
    snap = {
        'schema': SCHEMA,
        'kernel': dict(ident, uptime_s=up),
        'context': ctx,
        'classes': classes(r),
        'devices': devs,
        'domains': {'dt': doms, 'providers': [safe(p) for p in providers],
                    'provider_nodes': provider_nodes, 'inferred': infer_domains(r, doms, devs)},
        'dt_sleep_props': dt_sleep_props(r, devs),
        'wakeup': wakeups(r),
        'irq_rates': rates,
        'counters': {'drifted': counter_sanity(devs1, devs, up), 'missing': []},
    }
    for key in REQUIRED_CONTEXT:
        if ctx.get(key) is None:
            snap['counters']['missing'].append(key)
    return snap


def summarize(findings):
    out = {}
    for f in findings:
        out[f['severity']] = out.get(f['severity'], 0) + 1
    return out


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    root, base_path, deadline = '/', None, 4.0
    out = {'schema': SCHEMA}
    try:
        while argv:
            a = argv.pop(0)
            if a == '--root' and argv:
                root = argv.pop(0)
            elif a == '--baseline' and argv:
                base_path = argv.pop(0)
            elif a == '--deadline' and argv:
                deadline = min(4.5, max(0.5, float(argv.pop(0))))
            else:
                raise Unavailable(f'usage: probe.py [--baseline FILE] [--deadline S]; bad argument {a!r}')
        r = Reader(root, deadline)
        base = None
        if base_path:
            try:
                with open(base_path, 'rb') as fh:
                    base = json.loads(fh.read(8 << 20))
            except (OSError, ValueError) as exc:
                raise Unavailable(f'baseline unreadable: {type(exc).__name__}')
            if not isinstance(base, dict) or base.get('schema') != SCHEMA:
                raise Unavailable('baseline is not a probe snapshot')
        snap = snapshot(r)
        findings, settled = evaluate(snap, base)
        r.check_time()
        out = snap
        out['settled'] = settled
        out['baseline'] = None if base is None else {
            'release': base['kernel'].get('release'), 'build': base['kernel'].get('build'),
            'uptime_s': base['kernel'].get('uptime_s')}
        out['findings'] = findings
        out['summary'] = summarize(findings)
        out['untested'] = UNTESTED
        out['verdict'] = 'regression' if any(f['severity'] == 'regression' for f in findings) else 'pass'
        out['exit'] = 1 if out['verdict'] == 'regression' else 0
        out['elapsed_ms'] = round((time.monotonic() - r.t0) * 1000)
        out['reads'] = r.reads
    except (Unavailable, TimeoutError, PermissionError) as exc:
        out = {'schema': SCHEMA, 'verdict': 'unavailable', 'exit': 2,
               'reason': str(exc) if not isinstance(exc, TimeoutError) else 'deadline exceeded'}
    except Exception as exc:  # an uncaught error would exit 1, which reads as a regression
        out = {'schema': SCHEMA, 'verdict': 'unavailable', 'exit': 2,
               'reason': f'internal error: {type(exc).__name__}'}
    json.dump(out, sys.stdout, sort_keys=True, separators=(',', ':'))
    sys.stdout.write('\n')
    return out['exit']


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:  # never a traceback: the coordinator parses stdout
        sys.stdout.write(json.dumps({'schema': SCHEMA, 'verdict': 'unavailable', 'exit': 2,
                                     'reason': 'internal error: ' + type(exc).__name__}) + '\n')
        sys.exit(2)
