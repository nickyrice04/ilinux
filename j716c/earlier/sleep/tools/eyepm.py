#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Operator helper for a supervised J716c device-stage sleep test.

  eyepm.py check            read-only: what the running system has for the test
                            (exit 0 ready, 1 not ready, 2 usage)
  eyepm.py plan             print the steps for a lab operator (changes nothing)
  eyepm.py collect DIR      root: copy what survived a reset into DIR (reads only)
  eyepm.py report DIR       offline: decode a collected DIR (recorder, trace, pstore)

check, plan and report never need root and never write outside stdout.
collect reads debugfs, tracefs and pstore (root-only) and writes only into
DIR, which it creates 0700; it never writes sysfs, debugfs or tracefs.
--root PREFIX makes every /proc and /sys path relative to PREFIX (tests).
"""
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
# Run as root by collect: never leave a root-owned __pycache__ in tools/.
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import pmrec  # noqa: E402

LABELS = {'eyepmwd': '2M:16K', 'eyeoops': '1M:16K', 'eyetrace': '4M:16K'}
TRACE_ARGS = ['trace_instance=eyepm^traceoff@eyetrace', 'trace_instance=eyeprev=eyepm']
EVENTS = ['power/suspend_resume', 'power/device_pm_callback_start',
          'power/device_pm_callback_end', 'printk/console']
RAMOOPS = ('mem_name=eyeoops record_size=0x40000 console_size=0x40000 '
           'pmsg_size=0x10000 max_reason=2 ecc=16')


def _p(root, path):
    return os.path.join(root, path.lstrip('/')) if root else path


def _read(root, path):
    try:
        with open(_p(root, path), encoding='utf-8', errors='replace') as f:
            return f.read().strip()
    except PermissionError:
        return '<root only>'
    except OSError:
        return None


def cmdline_args(root):
    return (_read(root, '/proc/cmdline') or '').split()


def check(root=''):
    """Return (rows, ready) where rows are (item, value, ok or None)."""
    args = cmdline_args(root)
    get = {}
    for a in args:
        k, _, v = a.partition('=')
        get.setdefault(k, []).append(v)
    rows = []
    rel = _read(root, '/proc/sys/kernel/osrelease')
    rows.append(('kernel', rel or '?', None))
    for label, spec in LABELS.items():
        have = [v for v in get.get('reserve_mem', []) if v.endswith(':' + label)]
        rows.append((f'reserve_mem {label}', have[0] if have else f'missing (want {spec}:{label})',
                     bool(have)))
    for t in TRACE_ARGS:
        rows.append((t, 'present' if t in args else 'missing', t in args))
    wd = (get.get('apple_sleep.s2idle_wdt_secs') or ['0'])[-1]
    param = _read(root, '/sys/module/apple_sleep/parameters/s2idle_wdt_secs')
    rows.append(('apple_sleep.s2idle_wdt_secs (cmdline)', wd, wd not in ('', '0')))
    rows.append(('opt-in WD2 patch in this kernel',
                 'yes' if param is not None else 'no (parameter absent)', param is not None))
    ncs = 'no_console_suspend' in args
    rows.append(('no_console_suspend', 'present' if ncs else 'absent', ncs))
    rows.append(('panic', (get.get('panic') or ['(default)'])[-1], None))
    rows.append(('pm_test', _read(root, '/sys/power/pm_test') or '?', None))
    rows.append(('mem_sleep', _read(root, '/sys/power/mem_sleep') or '?', None))
    rows.append(('console_suspend', _read(root, '/sys/module/printk/parameters/console_suspend')
                 or '?', None))
    loaded = os.path.isdir(_p(root, '/sys/module/eyepmwd'))
    rows.append(('eyepmwd loaded', 'yes' if loaded else 'no', loaded))
    backend = _read(root, '/sys/module/pstore/parameters/backend')
    rows.append(('pstore backend', backend or '(none)',
                 bool(backend) and backend not in ('(null)', '<root only>')))
    inst = _p(root, '/sys/kernel/tracing/instances/eyeprev')
    try:
        os.listdir(inst)
        rows.append(('trace instance eyeprev', 'present', True))
    except PermissionError:
        rows.append(('trace instance eyeprev', '<root only>', None))
    except OSError:
        rows.append(('trace instance eyeprev', 'absent', False))
    must = ['reserve_mem eyepmwd', 'apple_sleep.s2idle_wdt_secs (cmdline)',
            'opt-in WD2 patch in this kernel']
    ready = all(ok for item, _, ok in rows if item in must)
    return rows, ready


PLAN = """\
Supervised device-stage test, for a lab operator (nothing here was run by summit/sleep).
Only with the coordinator's approval, on AC, on a ventilated desk, with the lid open.

0. Ask first, no device action: black panel or frozen frame last time? Caps Lock light?
   Anything on USB-C at 15:01? How long before the restart?
1. Kernel: a build with patches/0001-soc-apple-sleep-opt-in-WD2-hang-safety-net-for-s2idl.patch.
   The default build stays without it.
2. Retention check first (no PM test): boot with
     {reserve}
     {trace}
   then: insmod eyepmwd.ko region=eyepmwd record=1, write a note
   (echo stage0 > /sys/kernel/debug/eyepmwd/note), then a plain reboot. On the next boot load
   eyepmwd region=eyepmwd record=0 and check its "previous" report. Valid record = RAM
   survives a watchdog reboot. Zero-filled or garbage = do not rely on RAM; use SSH only.
3. Test boot: the line above plus apple_sleep.s2idle_wdt_secs=60 no_console_suspend.
   Load ramoops ({ramoops}) and eyepmwd region=eyepmwd warn_ms=5000 stall_ms=20000.
   Enable the events {events} in instances/eyepm, then tracing_on=1 there.
   Then run `eyepm.py check`: go on only if it exits 0 (ready).
4. From a second machine: ssh in and keep `dmesg -w` running.
5. On the J716c: echo devices > /sys/power/pm_test; echo freeze > /sys/power/state
6. Read the outcome:
   - panel back, prompt back: no hang; run `eyepm.py collect` anyway for the timings.
   - panel dark, SSH alive (H1): save dmesg over SSH first; the DCP/DRM error names the call.
   - SSH dead, then a reset about 60 s after .begin (H2): after reboot run
     `sudo eyepm.py collect DIR` then `eyepm.py report DIR`: the open callback is the culprit.
   - SSH dead, no reset in 3 min: hold the power button; only the SSH-side dmesg remains.
7. Afterwards: echo none > /sys/power/pm_test; boot without the extra parameters (rollback).
"""


def plan():
    return PLAN.format(reserve=' '.join(f'reserve_mem={s}:{l}' for l, s in LABELS.items()),
                       trace=' '.join(TRACE_ARGS), ramoops=RAMOOPS, events=', '.join(EVENTS))


def collect(outdir, root=''):
    if os.geteuid() != 0 and not root:
        print('collect needs root (it reads debugfs, tracefs and pstore)', file=sys.stderr)
        return 2
    os.makedirs(outdir, mode=0o700, exist_ok=False)
    meta = {'time': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
            'release': _read(root, '/proc/sys/kernel/osrelease'),
            'cmdline': _read(root, '/proc/cmdline'), 'files': {}}

    def copy(src, name):
        try:
            shutil.copyfile(_p(root, src), os.path.join(outdir, name))
            meta['files'][name] = src
        except OSError as e:
            meta['files'][name] = f'{src}: {e.strerror}'

    copy('/sys/kernel/debug/eyepmwd/previous', 'recorder.bin')
    copy('/sys/kernel/debug/eyepmwd/status', 'eyepmwd-status.txt')
    copy('/sys/kernel/tracing/instances/eyeprev/trace', 'trace.txt')
    copy('/sys/kernel/tracing/instances/eyeprev/last_boot_info', 'last_boot_info.txt')
    pdir = _p(root, '/sys/fs/pstore')
    try:
        names = sorted(os.listdir(pdir))
    except OSError:
        names = []
    if names:
        os.makedirs(os.path.join(outdir, 'pstore'), mode=0o700)
        for n in names:
            copy(f'/sys/fs/pstore/{n}', os.path.join('pstore', n))
    if not root:
        r = subprocess.run(['dmesg'], capture_output=True, text=True, check=False)
        with open(os.path.join(outdir, 'dmesg.txt'), 'w') as f:
            f.write(r.stdout)
    with open(os.path.join(outdir, 'meta.json'), 'w') as f:
        json.dump(meta, f, indent=1)
    print(f'collected into {outdir}; it is private (device names, PIDs, kernel messages)')
    return 0


def report(indir):
    out = {'dir': indir}
    rec = os.path.join(indir, 'recorder.bin')
    if os.path.exists(rec):
        with open(rec, 'rb') as f:
            s = pmrec.summarize(pmrec.parse(f.read()))
        out['recorder'] = {k: s.get(k) for k in ('classification', 'valid', 'state', 'note',
                                                 'last_phase', 'open')}
    trace = os.path.join(indir, 'trace.txt')
    if os.path.exists(trace):
        r = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'pmtrace.py'), '--json',
                            trace], capture_output=True, text=True, check=False)
        try:
            t = json.loads(r.stdout)
            out['trace'] = {'open_phases': t['open_phases'], 'open_callbacks': t['open_callbacks'],
                            'console_tail': t['console_tail'][-8:]}
        except (ValueError, KeyError):
            out['trace'] = {'error': (r.stderr or r.stdout)[:200]}
    pdir = os.path.join(indir, 'pstore')
    out['pstore'] = sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []
    culprits = set()
    for o in (out.get('recorder') or {}).get('open') or []:
        culprits.add((o['dev'], o['phase'], o['verb']))
    for o in (out.get('trace') or {}).get('open_callbacks') or []:
        culprits.add((o['dev'], o['phase'], o['verb']))
    out['verdict'] = ([f'{d} {p} {v}: started, never returned' for d, p, v in sorted(culprits)]
                      or ['no callback left open in what survived'])
    return out


def main(argv):
    root = ''
    if '--root' in argv:
        i = argv.index('--root')
        if i + 1 >= len(argv):
            print(__doc__, file=sys.stderr)
            return 2
        root = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    cmd = argv[1] if len(argv) > 1 else 'check'
    if cmd == 'check':
        rows, ready = check(root)
        for item, val, ok in rows:
            mark = ' ' if ok is None else ('+' if ok else '-')
            print(f'{mark} {item:40} {val}')
        print('ready for the instrumented run' if ready else
              'not ready: see `eyepm.py plan` (missing items are marked -)')
        return 0 if ready else 1
    if cmd == 'plan':
        print(plan(), end='')
        return 0
    if cmd == 'collect' and len(argv) == 3:
        return collect(argv[2], root)
    if cmd == 'report' and len(argv) == 3:
        print(json.dumps(report(argv[2]), indent=1))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
