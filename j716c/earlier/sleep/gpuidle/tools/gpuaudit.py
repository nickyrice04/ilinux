#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""gpuaudit: read-only audit of the GPU die's power domains (T6050: gpx, afr, gfx).

For this boot it answers:
  * which PMGR domains the GPU hangs off (its power-domains, then their parents);
  * who holds each one on: bound consumers, live child domains, the DT's always-on;
  * whether the hardware may power-gate it at idle (apple,min-state and auto-PM);
  * whether the Wayland session uses the GPU (who holds the GPU's DRM nodes);
  * whether the PMP is ever told about the GPU (its report entry has a referrer);
  * the GPU-related kernel log lines and the GPU mailboxes' interrupt totals.

Reads only: the live device tree, platform devices' of_node and driver links and
PM-core power/runtime_* attributes, /proc/interrupts, /proc/uptime, /dev/dri/by-path
symlinks, /proc/<pid>/fd symlinks of processes this user may inspect, and the
kernel journal (journalctl -k) unless --no-log or --klog FILE. It never opens a
device node, never reads a driver's own sysfs attributes and never writes.
"""

import json
import os
import re
import subprocess
import sys

DT = '/sys/firmware/devicetree/base'
SYS = '/sys'
PROC = '/proc'
DEV = '/dev'

GPU_COMPAT = re.compile(r'^apple,agx-')
REPORT_COMPAT = 'apple,t6050-pmp-v2-report-entry'
FIRMWARE_IDLE_OFF_MS = 2      # drivers/gpu/drm/asahi/g17/power.rs, build 58

KLOG = {
    'off_at_boot': re.compile(r'always-on domain (\S+) is off at boot, turning it on'),
    'idle_off_ms': re.compile(r'GPU idle power-off delay: (\d+) ms'),
    'firmware': re.compile(r'GPU firmware: (.+?)\s*$'),
    'pmp_warn': re.compile(r'(PMP request for the GPU.*?)\s*$'),
    'drm': re.compile(r'\[drm\] Initialized (\S+) \S+ for (\S+) on minor (\d+)'),
}


# ---------------------------------------------------------------- device tree

def _read(path):
    try:
        with open(path, 'rb') as f:
            return f.read()
    except OSError:
        return None


def _strs(node, prop):
    b = _read(os.path.join(node, prop))
    if b is None:
        return None
    return [s.decode('ascii', 'replace') for s in b.split(b'\0') if s]


def _str(node, prop):
    s = _strs(node, prop)
    return s[0] if s else None


def _u32s(node, prop):
    b = _read(os.path.join(node, prop))
    if b is None or len(b) % 4:
        return None
    return [int.from_bytes(b[i:i + 4], 'big') for i in range(0, len(b), 4)]


def _has(node, prop):
    return os.path.isfile(os.path.join(node, prop))


def _walk(root, maxdepth):
    stack = [(root, 0)]
    while stack:
        path, depth = stack.pop()
        yield path
        if depth >= maxdepth:
            continue
        try:
            names = sorted(os.listdir(path), reverse=True)
        except OSError:
            continue
        for n in names:
            p = os.path.join(path, n)
            if os.path.isdir(p) and not os.path.islink(p):
                stack.append((p, depth + 1))


def _rel(root, path):
    r = os.path.relpath(path, root)
    return '/' if r == '.' else '/' + r


def _available(node):
    return (_str(node, 'status') or 'okay') in ('okay', 'ok')


def collect_dt(root=DT, maxdepth=4):
    nodes = list(_walk(root, maxdepth))
    by_ph = {}
    for p in nodes:
        ph = _u32s(p, 'phandle')
        if ph:
            by_ph[ph[0]] = p

    def cells_of(ph):
        p = by_ph.get(ph)
        if p is None:
            return None
        c = _u32s(p, '#power-domain-cells')
        return c[0] if c else None

    def refs(node, prop):
        v = _u32s(node, prop) or []
        out, i = [], 0
        while i < len(v):
            n = cells_of(v[i])
            if n is None:           # unknown provider: the rest cannot be parsed
                break
            out.append(v[i])
            i += 1 + n
        return out

    gpu = None
    for p in nodes:
        comp = _strs(p, 'compatible') or []
        if any(GPU_COMPAT.match(c) for c in comp) and _available(p):
            gpu = p
            break

    domains, order = {}, []

    def add_domain(p):
        if p in domains:
            return
        ms = _u32s(p, 'apple,min-state')
        d = {
            'path': _rel(root, p),
            'label': _str(p, 'label') or os.path.basename(p),
            'status': _str(p, 'status') or 'okay',
            'always_on': _has(p, 'apple,always-on'),
            'min_state': ms[0] if ms else None,
            'firmware_owned': _has(p, 'apple,firmware-owned'),
            'no_auto_pm': _has(p, 'apple,no-auto-pm'),
            'auto_pm_opt_in': _has(p, 'apple,auto-pm'),
            'auto_managed': _has(p, 'apple,auto-managed'),
            'parents': [],
        }
        domains[p] = d
        order.append(p)
        for ph in refs(p, 'power-domains'):
            pp = by_ph.get(ph)
            if pp is not None:
                d['parents'].append(_rel(root, pp))
                add_domain(pp)

    if gpu is not None:
        for ph in refs(gpu, 'power-domains'):
            if ph in by_ph:
                add_domain(by_ph[ph])

    consumers = []
    reports = []
    for p in nodes:
        comp = _strs(p, 'compatible') or []
        if _has(p, 'power-domains'):
            for ph in refs(p, 'power-domains'):
                t = by_ph.get(ph)
                if t in domains:
                    consumers.append({
                        'path': _rel(root, p),
                        'domain': _rel(root, t),
                        'is_domain': _has(p, '#power-domain-cells'),
                        'available': _available(p),
                        'compatible': comp[:1],
                    })
        if REPORT_COMPAT in comp:
            tgt = [by_ph.get(ph) for ph in refs(p, 'power-domains')]
            if any(t in domains for t in tgt):
                reports.append({'path': _rel(root, p),
                                'label': _str(p, 'label') or os.path.basename(p),
                                'phandle': (_u32s(p, 'phandle') or [None])[0],
                                'domain': _rel(root, next(t for t in tgt if t in domains))})

    # Who points at a GPU report entry, by power-domains or apple,pmp-report-entry.
    for r in reports:
        r['referrers'] = []
        if r['phandle'] is None:
            continue
        for p in nodes:
            pd = _u32s(p, 'power-domains') or []
            ex = _u32s(p, 'apple,pmp-report-entry') or []
            if r['phandle'] in ex or r['phandle'] in pd[:1] or \
               r['phandle'] in refs(p, 'power-domains'):
                r['referrers'].append(_rel(root, p))

    return {
        'gpu': _rel(root, gpu) if gpu else None,
        'gpu_compatible': (_strs(gpu, 'compatible') or []) if gpu else [],
        'gpu_report_entry_prop': bool(gpu) and _has(gpu, 'apple,pmp-report-entry'),
        'domains': [domains[p] for p in order],
        'consumers': consumers,
        'reports': reports,
    }


# ---------------------------------------------------------------- sysfs, /proc

def platform_devices(sysfs=SYS, root=DT):
    """DT path -> platform device name, from each device's of_node link."""
    base = os.path.join(sysfs, 'bus/platform/devices')
    rroot = os.path.realpath(root)
    out = {}
    try:
        names = os.listdir(base)
    except OSError:
        return out
    for n in names:
        link = os.path.join(base, n, 'of_node')
        if not os.path.islink(link):
            continue
        t = os.path.realpath(link)
        if t == rroot or t.startswith(rroot + os.sep):
            out[_rel(rroot, t)] = n
    return out


def device_facts(name, sysfs=SYS):
    d = os.path.join(sysfs, 'bus/platform/devices', name)
    drv = os.path.join(d, 'driver')
    pw = os.path.join(d, 'power')

    def rd(f):
        b = _read(os.path.join(pw, f))
        return b.decode().strip() if b is not None else None

    def num(f):
        v = rd(f)
        return int(v) if v is not None and v.isdigit() else None

    return {
        'name': name,
        'driver': os.path.basename(os.readlink(drv)) if os.path.islink(drv) else None,
        'runtime_status': rd('runtime_status'),
        'runtime_active_ms': num('runtime_active_time'),
        'runtime_suspended_ms': num('runtime_suspended_time'),
    }


def interrupts(path=os.path.join(PROC, 'interrupts')):
    """name -> total count over all CPUs."""
    out = {}
    b = _read(path)
    if b is None:
        return out
    for line in b.decode('ascii', 'replace').splitlines()[1:]:
        tok = line.split()
        if not tok or not tok[0].endswith(':'):
            continue
        total, i = 0, 1
        while i < len(tok) and tok[i].isdigit():
            total += int(tok[i])
            i += 1
        if i < len(tok):
            out[tok[-1]] = out.get(tok[-1], 0) + total
    return out


def uptime(path=os.path.join(PROC, 'uptime')):
    b = _read(path)
    try:
        return float(b.split()[0]) if b else None
    except ValueError:
        return None


def drm_nodes(dev=DEV):
    """'/dev/dri/<node>' -> {'device': platform device, 'kind': card|render}."""
    base = os.path.join(dev, 'dri', 'by-path')
    out = {}
    try:
        names = os.listdir(base)
    except OSError:
        return out
    for n in names:
        m = re.match(r'^platform-(.+)-(card|render)$', n)
        p = os.path.join(base, n)
        if not m or not os.path.islink(p):
            continue
        out['/dev/dri/' + os.path.basename(os.readlink(p))] = {
            'device': m.group(1), 'kind': m.group(2)}
    return out


def drm_holders(nodes, proc=PROC):
    """'/dev/dri/<node>' -> {pid: comm}; symlinks only, nothing is opened but /proc text."""
    out = {}
    try:
        pids = [p for p in os.listdir(proc) if p.isdigit()]
    except OSError:
        return out
    for pid in pids:
        fddir = os.path.join(proc, pid, 'fd')
        try:
            fds = os.listdir(fddir)
        except OSError:
            continue
        comm = None
        for fd in fds:
            try:
                t = os.readlink(os.path.join(fddir, fd))
            except OSError:
                continue
            if t in nodes:
                if comm is None:
                    c = _read(os.path.join(proc, pid, 'comm'))
                    comm = c.decode('ascii', 'replace').strip() if c else '?'
                out.setdefault(t, {})[pid] = comm
    return out


def kernel_log(path=None):
    if path:
        b = _read(path)
        return b.decode('utf-8', 'replace').splitlines() if b is not None else []
    try:
        r = subprocess.run(['journalctl', '-k', '-b', '0', '-o', 'cat', '--no-pager'],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return r.stdout.splitlines() if r.returncode == 0 else []


def parse_klog(lines):
    f = {'off_at_boot': [], 'idle_off_ms': None, 'firmware': None,
         'pmp_warn': [], 'drm': []}
    for line in lines:
        m = KLOG['off_at_boot'].search(line)
        if m and m.group(1) not in f['off_at_boot']:
            f['off_at_boot'].append(m.group(1))
        m = KLOG['idle_off_ms'].search(line)
        if m:
            f['idle_off_ms'] = int(m.group(1))      # the last one wins (re-probe)
        m = KLOG['firmware'].search(line)
        if m:
            f['firmware'] = m.group(1)
        m = KLOG['pmp_warn'].search(line)
        if m:
            f['pmp_warn'].append(m.group(1))
        m = KLOG['drm'].search(line)
        if m:
            f['drm'].append({'driver': m.group(1), 'device': m.group(2),
                             'minor': int(m.group(3))})
    return f


def collect(root=DT, sysfs=SYS, proc=PROC, dev=DEV, klog=None, use_log=True):
    f = collect_dt(root)
    pmap = platform_devices(sysfs, root)
    irq = interrupts(os.path.join(proc, 'interrupts'))
    f['devices'] = {}
    for c in f['consumers']:
        if c['is_domain']:
            continue
        name = pmap.get(c['path'])
        facts = device_facts(name, sysfs) if name else {'name': None}
        if name:
            facts['irq'] = {k: v for k, v in irq.items() if k.startswith(name + '-')}
        f['devices'][c['path']] = facts
    gpu_name = pmap.get(f['gpu']) if f['gpu'] else None
    f['gpu_device'] = gpu_name
    nodes = drm_nodes(dev)
    f['drm_nodes'] = nodes
    f['drm_holders'] = drm_holders(nodes, proc)
    f['uptime_s'] = uptime(os.path.join(proc, 'uptime'))
    f['klog'] = parse_klog(kernel_log(klog)) if use_log else None
    return f


# ---------------------------------------------------------------- verdicts

def _device_in_use(dv):
    if not dv or not dv.get('name'):
        return False, 'no platform device'
    if not dv.get('driver'):
        return False, 'unbound'
    st = dv.get('runtime_status')
    if st == 'suspended':
        return False, 'runtime-suspended'
    if st == 'unsupported':
        return True, 'runtime PM disabled, so genpd counts it in use'
    if st in ('active', 'resuming', 'suspending'):
        return True, 'runtime-' + st
    return True, 'runtime status %s' % st


def floor(d):
    if d['firmware_owned']:
        return 'firmware-owned'
    if d['auto_managed']:
        return 'auto-managed'
    if d['no_auto_pm']:
        return 'auto-PM off: no idle gating'
    if d['min_state'] == 0:
        return 'power-gated (min-state 0, auto-PM)'
    if d['min_state'] is None:
        return 'boot handoff (no min-state)'
    return 'min-state %d' % d['min_state']


def classify(f):
    doms = {d['path']: d for d in f['domains']}
    users = {p: [] for p in doms}
    live = {p: False for p in doms}
    for c in f['consumers']:
        if c['is_domain'] or c['domain'] not in doms:
            continue
        dv = f['devices'].get(c['path'])
        use, why = _device_in_use(dv)
        name = (dv or {}).get('name') or c['path']
        users[c['domain']].append('%s (%s%s)' % (
            name, ((dv or {}).get('driver') or 'no driver') + ', ', why))
        if use:
            live[c['domain']] = True
    # A domain is also held by a live child in the chain (gfx holds afr and gpx).
    changed = True
    while changed:
        changed = False
        for p, d in doms.items():
            for par in d['parents']:
                if par in doms and live[p] and not live[par]:
                    live[par] = True
                    changed = True
    for p, d in doms.items():
        for par in d['parents']:
            if par in doms:
                users[par].append('child domain %s (%s)' % (
                    d['label'], 'live' if live[p] else 'not live'))
    for c in f['consumers']:
        if c['is_domain'] and c['path'] not in doms and c['domain'] in doms:
            users[c['domain']].append('child domain %s (state not visible without debugfs)'
                                      % c['path'].rsplit('/', 1)[-1])

    rows = []
    for p, d in doms.items():
        fl = floor(d)
        if d['status'] not in ('okay', 'ok'):
            verdict = 'disabled'
        elif live[p] and fl.startswith('power-gated'):
            verdict = 'required; hardware may power-gate it when idle'
        elif live[p] and fl.startswith('boot handoff'):
            verdict = 'required; idle floor not set by the DT (root read needed)'
        elif live[p]:
            verdict = 'required; ' + fl
        elif d['always_on']:
            verdict = 'LEAK: held on with no user'
        else:
            verdict = 'no user'
        rows.append({'label': d['label'], 'path': p, 'status': d['status'],
                     'always_on': d['always_on'], 'floor': fl, 'live': live[p],
                     'users': users[p], 'verdict': verdict})

    notes = []
    klog = f.get('klog') or {}
    for lab in klog.get('off_at_boot') or []:
        d = next((d for d in f['domains'] if d['label'] == lab), None)
        if d is not None:
            if floor(d).startswith('power-gated'):
                notes.append('%s was off at boot: the boot chain hands it over lowered; '
                             'probe raises it with auto-PM over a power-gated floor' % lab)
            else:
                notes.append('%s was off at boot and is forced on; floor: %s' % (lab, floor(d)))
    ms = klog.get('idle_off_ms')
    if ms is not None:
        notes.append('GPU cores power off %d ms after the last job%s' % (
            ms, ' (the firmware minimum)' if ms <= FIRMWARE_IDLE_OFF_MS
            else ' (held above the firmware minimum of %d ms)' % FIRMWARE_IDLE_OFF_MS))
    for w in klog.get('pmp_warn') or []:
        notes.append('kernel: ' + w)

    gpu_nodes = {n for n, v in f['drm_nodes'].items() if v['device'] == f.get('gpu_device')}
    disp_nodes = {n for n, v in f['drm_nodes'].items()
                  if v['kind'] == 'card' and v['device'] != f.get('gpu_device')}
    servers = {}
    for n in disp_nodes:
        servers.update(f['drm_holders'].get(n, {}))
    gpu_clients = {}
    for n in gpu_nodes:
        gpu_clients.update(f['drm_holders'].get(n, {}))
    compositor = sorted({c for pid, c in servers.items() if pid in gpu_clients})
    composition = {
        'display_servers': sorted(set(servers.values())),
        'display_servers_on_gpu': compositor,
        'gpu_client_processes': len(gpu_clients),
        'uses_gpu': bool(compositor),
    }

    pmp = []
    for r in f['reports']:
        told = bool(r['referrers']) or f.get('gpu_report_entry_prop')
        pmp.append({'entry': r['label'], 'path': r['path'], 'referrers': r['referrers'],
                    'pmp_told_about_gpu': bool(told)})

    leaks = [r['label'] for r in rows if r['verdict'].startswith('LEAK')]
    unknown = [r['label'] for r in rows if 'root read needed' in r['verdict']]
    return {'domains': rows, 'notes': notes, 'composition': composition,
            'pmp_reports': pmp, 'leaks': leaks, 'floor_unknown': unknown}


# ---------------------------------------------------------------- output

def render(f, c):
    out = []
    out.append('GPU node: %s (%s), device %s' % (
        f.get('gpu'), ', '.join(f.get('gpu_compatible') or []) or '-', f.get('gpu_device')))
    out.append('%-5s %-6s %-9s %-36s %s' % ('dom', 'status', 'always-on', 'idle floor', 'verdict'))
    for r in c['domains']:
        out.append('%-5s %-6s %-9s %-36s %s' % (
            r['label'], r['status'], 'yes' if r['always_on'] else 'no', r['floor'], r['verdict']))
        for u in r['users']:
            out.append('        held by: ' + u)
    comp = c['composition']
    out.append('composition: display servers %s; on the GPU: %s; GPU client processes: %d' % (
        ', '.join(comp['display_servers']) or '-',
        ', '.join(comp['display_servers_on_gpu']) or 'none', comp['gpu_client_processes']))
    for p in c['pmp_reports']:
        out.append('PMP report entry %s: %s' % (
            p['entry'], 'referenced by ' + ', '.join(p['referrers']) if p['pmp_told_about_gpu']
            else 'no referrer, so the PMP is never told about the GPU'))
    for path, dv in sorted(f['devices'].items()):
        if dv.get('irq'):
            out.append('irq %s: %s' % (dv['name'], ', '.join(
                '%s=%d' % (k, v) for k, v in sorted(dv['irq'].items()))))
    for n in c['notes']:
        out.append('note: ' + n)
    out.append('summary: %s' % (
        'LEAK in ' + ', '.join(c['leaks']) if c['leaks'] else
        'no GPU-die domain is held on without a user'
        + ('; idle floor not visible for ' + ', '.join(c['floor_unknown'])
           if c['floor_unknown'] else '')))
    return '\n'.join(out)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = '--json' in argv
    use_log = '--no-log' not in argv
    klog = facts = None
    if '--klog' in argv:
        klog = argv[argv.index('--klog') + 1]
    if '--facts' in argv:
        facts = argv[argv.index('--facts') + 1]
    if facts:
        with open(facts) as fh:
            f = json.load(fh)
        if 'facts' in f and 'verdict' in f:     # a --json snapshot
            f = f['facts']
    else:
        f = collect(root=DT, sysfs=SYS, proc=PROC, dev=DEV, klog=klog, use_log=use_log)
    c = classify(f)
    if as_json:
        json.dump({'facts': f, 'verdict': c}, sys.stdout, indent=1, sort_keys=True)
        sys.stdout.write('\n')
    else:
        print(render(f, c))
    return 1 if c['leaks'] else 0


if __name__ == '__main__':
    sys.exit(main())
