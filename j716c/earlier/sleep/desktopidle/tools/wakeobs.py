#!/usr/bin/env python3
"""wakeobs: an on-demand, unprivileged, aggregate observer of desktop GPU and
display wakes on Apple silicon Linux.

What it reads (all of it read-only, as an ordinary user):
  /proc/interrupts   receive counts of every coprocessor mailbox, summed by
                     the role of the device that owns the mailbox:
                     gpu, dcp (internal display), dcpext (external display
                     coprocessors), other
  /proc/stat         all interrupts and context switches
  /proc/uptime       the clock that turns two snapshots into rates
  /sys/firmware/devicetree/base
                     static: which device owns which mailbox (mboxes phandles)
Only with --clients: the standard DRM usage keys (drm-client-id,
drm-engine-*) in /proc/<pid>/fdinfo for the user's own /dev/dri descriptors,
summed into four roles (compositor, shell, xwayland, other).

What it never does: open a device, write sysfs, trace, poll in a loop, or
print a process name, process id, command line, window title, mailbox
address, display name or network name.  `run` waits exactly once.

Usage:
  wakeobs.py snap [--clients] [--out FILE]
  wakeobs.py diff A.json B.json [--json]
  wakeobs.py run --seconds N [--clients] [--out-dir DIR] [--json]
"""

import argparse
import json
import os
import re
import struct
import sys
import time

DT = '/sys/firmware/devicetree/base'
PROC = '/proc'
SCHEMA = 1
ROLES = ('gpu', 'dcp', 'dcpext', 'other')
ROLE_LABEL = {
    'gpu': 'GPU firmware mailboxes',
    'dcp': 'internal display coprocessor (dcp)',
    'dcpext': 'external display coprocessors (dcpext)',
    'other': 'other coprocessors',
}
# First match wins; dcpext is tested before dcp.
ROLE_RULES = (
    (re.compile(r'^apple,agx-'), 'gpu'),
    (re.compile(r'^apple,(t[0-9]+-)?dcpext[0-9]*$'), 'dcpext'),
    (re.compile(r'^apple,(t[0-9]+-)?dcp$'), 'dcp'),
)
# Process names are used only to pick a role; they are never stored.
COMM_ROLES = {
    'Hyprland': 'compositor',
    'quickshell': 'shell',
    'qs': 'shell',
    'Xwayland': 'xwayland',
}
CLIENT_ROLES = ('compositor', 'shell', 'xwayland', 'other')
MBOX_IRQ = re.compile(r'^([0-9a-f]+)\.([A-Za-z0-9_,+-]+?)-recv$')
MIN_SECONDS, MAX_SECONDS = 1.0, 3600.0


def _read(path):
    try:
        with open(path, 'rb') as f:
            return f.read()
    except OSError:
        return None


def _cells(raw):
    if not raw:
        return []
    n = len(raw) // 4
    return list(struct.unpack('>%dI' % n, raw[:n * 4]))


def _node_key(name):
    """'mailbox@2302600000' -> ('mailbox', 0x2302600000)."""
    base, sep, unit = name.partition('@')
    if not sep:
        return None
    unit = unit.split(',')[0]
    try:
        return (base, int(unit, 16))
    except ValueError:
        return None


def role_of(compatible):
    for c in compatible:
        for rx, role in ROLE_RULES:
            if rx.search(c):
                return role
    return 'other'


def mailbox_roles(dt=None, max_depth=4):
    """Map each mailbox node (name, unit address) to its consumer's role."""
    dt = (dt or DT).rstrip('/')
    base_depth = dt.count('/')
    phandles, consumers = {}, []
    for root, dirs, files in os.walk(dt):
        dirs.sort()
        if root.count('/') - base_depth >= max_depth:
            dirs[:] = []
        if 'phandle' in files:
            v = _cells(_read(os.path.join(root, 'phandle')))
            if v:
                phandles[v[0]] = root
        if 'mboxes' in files:
            consumers.append(root)
    roles = {}
    for c in sorted(consumers):
        raw = _read(os.path.join(c, 'compatible')) or b''
        comp = [s.decode('ascii', 'replace') for s in raw.split(b'\0') if s]
        role = role_of(comp)
        cells = _cells(_read(os.path.join(c, 'mboxes')))
        i = 0
        while i < len(cells):
            target = phandles.get(cells[i])
            if target is None:
                break
            n = _cells(_read(os.path.join(target, '#mbox-cells')))
            i += 1 + (n[0] if n else 0)
            key = _node_key(os.path.basename(target))
            if key is None:
                continue
            old = roles.get(key)
            if old is None or old == 'other':
                roles[key] = role
    return roles


def read_interrupts(proc=None):
    """{line name: count summed over CPUs} from /proc/interrupts."""
    raw = _read(os.path.join(proc or PROC, 'interrupts'))
    out = {}
    if not raw:
        return out
    for line in raw.decode('ascii', 'replace').splitlines()[1:]:
        parts = line.split()
        if len(parts) < 2 or not parts[0].endswith(':'):
            continue
        total = 0
        for tok in parts[1:]:
            if not tok.isdigit():
                break
            total += int(tok)
        name = parts[-1]
        out[name] = out.get(name, 0) + total
    return out


def mailbox_totals(irqs, roles):
    totals = dict.fromkeys(ROLES, 0)
    lines = dict.fromkeys(ROLES, 0)
    unmapped = 0
    for name, count in sorted(irqs.items()):
        m = MBOX_IRQ.match(name)
        if not m:
            continue
        role = roles.get((m.group(2), int(m.group(1), 16)))
        if role is None:
            role = 'other'
            unmapped += 1
        totals[role] += count
        lines[role] += 1
    return totals, lines, unmapped


def read_stat(proc=None):
    raw = _read(os.path.join(proc or PROC, 'stat'))
    out = {}
    for line in (raw or b'').decode('ascii', 'replace').splitlines():
        p = line.split()
        if len(p) > 1 and p[0] in ('intr', 'ctxt') and p[1].isdigit():
            out[p[0]] = int(p[1])
    return out


def read_uptime(proc=None):
    raw = _read(os.path.join(proc or PROC, 'uptime'))
    try:
        return float(raw.split()[0])
    except (AttributeError, IndexError, ValueError):
        return None


def parse_fdinfo(raw):
    kv = {}
    for line in raw.decode('utf-8', 'replace').splitlines():
        k, sep, v = line.partition(':')
        if sep:
            kv[k.strip()] = v.strip()
    return kv


def _ns(value):
    p = value.split()
    if len(p) == 2 and p[1] == 'ns' and p[0].isdigit():
        return int(p[0])
    return None


def drm_clients(proc=None, dev_prefix='/dev/dri/'):
    """One entry per DRM client (driver, client id), owned by the lowest pid
    that holds it, with its role and summed engine busy time in ns."""
    proc = proc or PROC
    clients = {}
    try:
        pids = sorted((d for d in os.listdir(proc) if d.isdigit()), key=int)
    except OSError:
        return []
    for pid in pids:
        fddir = os.path.join(proc, pid, 'fd')
        try:
            fds = sorted(os.listdir(fddir), key=lambda s: int(s) if s.isdigit() else -1)
        except OSError:
            continue
        role = None
        for fd in fds:
            try:
                target = os.readlink(os.path.join(fddir, fd))
            except OSError:
                continue
            if not target.startswith(dev_prefix):
                continue
            raw = _read(os.path.join(proc, pid, 'fdinfo', fd))
            if not raw:
                continue
            kv = parse_fdinfo(raw)
            cid = kv.get('drm-client-id')
            if cid is None:
                continue
            ident = kv.get('drm-driver', '?') + ':' + cid
            if ident in clients:
                continue
            if role is None:
                comm = (_read(os.path.join(proc, pid, 'comm')) or b'').decode('utf-8', 'replace').strip()
                role = COMM_ROLES.get(comm, 'other')
            engines = {}
            for k, v in kv.items():
                if k.startswith('drm-engine-'):   # capacity keys carry no ns unit
                    ns = _ns(v)
                    if ns is not None:
                        engines[k[len('drm-engine-'):]] = ns
            clients[ident] = {'role': role, 'engines': engines}
    return [dict(id=k, **v) for k, v in sorted(clients.items())]


def snapshot(clients=False, dt=None, proc=None):
    up = read_uptime(proc)
    totals, lines, unmapped = mailbox_totals(read_interrupts(proc), mailbox_roles(dt))
    snap = {
        'schema': SCHEMA,
        'uptime': up,
        'mailbox': totals,
        'mailbox_lines': lines,
        'unmapped_mailbox_lines': unmapped,
        'stat': read_stat(proc),
    }
    if clients:
        snap['clients'] = drm_clients(proc)
    return snap


def diff(a, b):
    for s in (a, b):
        if s.get('schema') != SCHEMA:
            raise ValueError('unknown snapshot schema')
        if s.get('uptime') is None:
            raise ValueError('snapshot has no uptime')
    secs = b['uptime'] - a['uptime']
    if secs <= 0:
        raise ValueError('the second snapshot must be later and from the same boot')
    rates = {}
    for role in ROLES:
        d = b['mailbox'].get(role, 0) - a['mailbox'].get(role, 0)
        if d < 0:
            raise ValueError('a mailbox counter went backwards: not the same boot')
        rates[role] = d / secs
    stat = {}
    for k in ('intr', 'ctxt'):
        if k in a['stat'] and k in b['stat']:
            stat[k] = (b['stat'][k] - a['stat'][k]) / secs
    notes = []
    if a.get('mailbox_lines') != b.get('mailbox_lines'):
        notes.append('the set of mailbox lines changed between the snapshots')
    if b.get('unmapped_mailbox_lines'):
        notes.append('%d mailbox lines have no device-tree owner and count as other'
                     % b['unmapped_mailbox_lines'])
    disp = rates['dcp'] + rates['dcpext']
    out = {
        'seconds': secs,
        'mailbox_per_s': rates,
        'stat_per_s': stat,
        'gpu_per_display_message': (rates['gpu'] / disp) if disp > 0 else None,
        'notes': notes,
    }
    if 'clients' in a and 'clients' in b:
        before = {c['id']: c for c in a['clients']}
        after = {c['id']: c for c in b['clients']}
        roles = {r: {'clients': 0, 'busy_ms_per_s': {}} for r in CLIENT_ROLES}
        for cid in sorted(set(before) & set(after)):
            r = roles[after[cid]['role']]
            r['clients'] += 1
            for eng, ns in after[cid]['engines'].items():
                d = ns - before[cid]['engines'].get(eng, 0)
                if d < 0:
                    continue
                r['busy_ms_per_s'][eng] = r['busy_ms_per_s'].get(eng, 0.0) + d / 1e6 / secs
        out['clients'] = roles
        out['clients_started'] = len(set(after) - set(before))
        out['clients_ended'] = len(set(before) - set(after))
        if not before and not after:
            notes.append('no DRM client reported usage keys in fdinfo')
    return out


def render(d):
    lines = ['wakeobs: %.1f s window' % d['seconds']]
    for role in ROLES:
        lines.append('  %-40s %9.1f /s' % (ROLE_LABEL[role], d['mailbox_per_s'][role]))
    if 'intr' in d['stat_per_s']:
        lines.append('  %-40s %9.1f /s' % ('all interrupts', d['stat_per_s']['intr']))
    if 'ctxt' in d['stat_per_s']:
        lines.append('  %-40s %9.1f /s' % ('context switches', d['stat_per_s']['ctxt']))
    g = d['gpu_per_display_message']
    lines.append('  %-40s %9s' % ('GPU messages per display message',
                                  '%.2f' % g if g is not None else 'n/a'))
    if 'clients' in d:
        lines.append('  DRM clients present in both snapshots (busy ms per s):')
        for role in CLIENT_ROLES:
            r = d['clients'][role]
            busy = ', '.join('%s %.2f' % (e, v) for e, v in sorted(r['busy_ms_per_s'].items())) or '-'
            lines.append('    %-11s %3d  %s' % (role, r['clients'], busy))
        lines.append('    started %d, ended %d during the window'
                     % (d['clients_started'], d['clients_ended']))
    for n in d['notes']:
        lines.append('  note: ' + n)
    return '\n'.join(lines)


def _dump(obj, path):
    with open(path, 'w') as f:
        json.dump(obj, f, indent=1, sort_keys=True)
        f.write('\n')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='wakeobs', description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('snap', help='print or save one snapshot')
    s.add_argument('--clients', action='store_true', help='also sum DRM fdinfo usage by role')
    s.add_argument('--out', help='write the snapshot to this file')
    d = sub.add_parser('diff', help='rates between two snapshots')
    d.add_argument('a')
    d.add_argument('b')
    d.add_argument('--json', action='store_true')
    r = sub.add_parser('run', help='snapshot, wait once, snapshot, print rates')
    r.add_argument('--seconds', type=float, required=True)
    r.add_argument('--clients', action='store_true')
    r.add_argument('--out-dir', help='existing directory for the two snapshots and the rates')
    r.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)

    if args.cmd == 'snap':
        snap = snapshot(clients=args.clients)
        if args.out:
            _dump(snap, args.out)
        else:
            json.dump(snap, sys.stdout, indent=1, sort_keys=True)
            print()
        return 0
    if args.cmd == 'diff':
        with open(args.a) as fa, open(args.b) as fb:
            res = diff(json.load(fa), json.load(fb))
        print(json.dumps(res, indent=1, sort_keys=True) if args.json else render(res))
        return 0
    # run
    if not MIN_SECONDS <= args.seconds <= MAX_SECONDS:
        ap.error('--seconds must be between %g and %g' % (MIN_SECONDS, MAX_SECONDS))
    if args.out_dir and not os.path.isdir(args.out_dir):
        ap.error('--out-dir must be an existing directory')
    a = snapshot(clients=args.clients)
    time.sleep(args.seconds)
    b = snapshot(clients=args.clients)
    res = diff(a, b)
    if args.out_dir:
        stamp = time.strftime('%Y%m%d-%H%M%S')
        _dump(a, os.path.join(args.out_dir, 'wakeobs-%s-a.json' % stamp))
        _dump(b, os.path.join(args.out_dir, 'wakeobs-%s-b.json' % stamp))
        _dump(res, os.path.join(args.out_dir, 'wakeobs-%s-rates.json' % stamp))
    print(json.dumps(res, indent=1, sort_keys=True) if args.json else render(res))
    return 0


if __name__ == '__main__':
    sys.exit(main())
