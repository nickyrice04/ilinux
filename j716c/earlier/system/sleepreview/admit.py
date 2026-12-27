#!/usr/bin/python3 -IB
"""Offline admission check for a supervised sleep test on J716c.

  admit.py static                 what each signed build (58, 79, 84) does and lacks
  admit.py static --json          the same as JSON
  admit.py gate CAPTURE PLAN      judge a saved capture against PLAN (exit 0 admit, 1 refuse)

PLAN is "freeze" (suspend-to-idle) or "mem". CAPTURE is a directory that mirrors the few
/proc, /sys and /etc files listed in FILES. This tool never reads the running machine:
"/" and anything under /proc, /sys or /dev is refused. It writes nothing except a private
temporary directory for the patch dry runs.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
SUMMIT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(SUMMIT, 'bridge79/power/lib'))
import fdt  # noqa: E402
import pins  # noqa: E402

TREES = {
    '58': '/usr/lib/modules/7.3.0-1-58-ARCH',
    '79': os.path.join(SUMMIT, 'kernel/bundles/eye79/root/usr/lib/modules/7.3.0-1-79-ARCH'),
    '84': os.path.join(SUMMIT, 'kernel/upstream/pkg-84/root/usr/lib/modules/7.3.0-1-84-ARCH'),
}
NETS = {
    '58': os.path.join(SUMMIT, 'sleep/patches/'
                       '0001-soc-apple-sleep-opt-in-WD2-hang-safety-net-for-s2idl.patch'),
    '79': os.path.join(SUMMIT, 'bridge79/power/candidates/'
                       '0001-79-soc-apple-sleep-WD2-s2idle-net.patch'),
    '84': os.path.join(HERE, 'candidates/0001-84-soc-apple-sleep-WD2-s2idle-net.patch'),
}
PMSCAN = os.path.join(SUMMIT, 'sleep/evidence/pmscan-58.txt')
SLEEP_C = 'drivers/soc/apple/sleep.c'
NET_PARAM = 's2idle_wdt_secs'
# The net clamps to these (sleep-s2idle-wdt.h). The floor is this tool's own policy: pm_test
# waits 5 s, so a net close to 10 s could reset a healthy but slow resume.
NET_MIN, NET_MAX, NET_FLOOR = 10, 178, 30


def read(path, binary=False):
    with open(path, 'rb') as fh:
        data = fh.read()
    return data if binary else data.decode('utf-8', 'replace')


# --- static: one build ---------------------------------------------------------------------

def dt_facts(tree):
    nodes, _ = fdt.parse_dtb(read(os.path.join(tree, 'dtbs/t6050-j716c.dtb'), True))
    cpus = [p for p, v in nodes.items() if fdt.strings(v.get('device_type', b'')) == ['cpu']]
    ctl = [v for p, v in nodes.items() if p.rsplit('/', 1)[-1].startswith('sleep-controller@')]
    if len(ctl) != 1:
        raise ValueError(f'{len(ctl)} sleep controllers in the device tree')
    status = fdt.strings(ctl[0].get('status', b'')) or ['okay']
    return {'cpus': len(cpus), 'compatible': fdt.strings(ctl[0]['compatible']),
            'enabled': status[0] in ('okay', 'ok')}


def profile(header, name):
    m = re.search(r'^static const struct apple_sleep_soc %s = \{\n(.*?)^\};' % re.escape(name),
                  header, re.S | re.M)
    if not m:
        raise ValueError(f'no profile {name}')
    body = m.group(1)
    count = re.search(r'^\t\.cpu_count = (\d+),', body, re.M)
    return {'untested': '.untested = true' in body, 'derived': '.derived = true' in body,
            'cpu_count': int(count.group(1)) if count else None,
            's2idle_words': bool(re.search(r'^\t\.s2idle_', body, re.M))}


def mem_default(sleep_c, header, dt):
    """What an ordinary "mem" resolves to with no mem_sleep_default= and no mem_sleep write."""
    match = dict(re.findall(r'\{ \.compatible = "([^"]+)", \.data = &(\w+) \}', sleep_c))
    name = next((match[c] for c in dt['compatible'] if c in match), None)
    if not name or not dt['enabled']:
        return 's2idle', 'no sleep profile binds', None
    prof = profile(header, name)
    if prof['untested']:
        return 's2idle', f'{name} is marked untested', prof
    if dt['cpus'] < (prof['cpu_count'] or 0) and '!apple_sleep->fewer_cpus' in sleep_c:
        return 's2idle', f"{dt['cpus']} of {prof['cpu_count']} CPUs", prof
    return 'deep', (f"{name}: not untested, {dt['cpus']} of {prof['cpu_count']} CPUs; "
                    'apple_sleep.deep only matters to untested or binned parts'), prof


def net_applies(build, patch):
    """Dry-run a net patch with no fuzz on this build's pinned files, in a private directory."""
    work = tempfile.mkdtemp(prefix='admit-')
    try:
        os.makedirs(os.path.join(work, 'drivers/soc/apple'))
        for name in (SLEEP_C, 'drivers/soc/apple/sleep-test.c'):
            with open(os.path.join(work, name), 'w', encoding='utf-8') as fh:
                fh.write(pins.load(build, name)[0])
        res = subprocess.run(['patch', '-p1', '--dry-run', '--fuzz=0', '--batch', '-d', work,
                              '-i', patch], capture_output=True, text=True, timeout=30,
                             stdin=subprocess.DEVNULL, env={'PATH': '/usr/bin', 'LC_ALL': 'C'})
        return res.returncode == 0
    finally:
        shutil.rmtree(work)


def build_facts(build):
    tree = TREES[build]
    sleep_c, sleep_blob, _ = pins.load(build, SLEEP_C)
    header, _, _ = pins.load(build, 'drivers/soc/apple/sleep-t6050.h')
    wdt, _, _ = pins.load(build, 'drivers/watchdog/apple_wdt.c')
    config = set(read(os.path.join(tree, 'config')).splitlines())
    builtin = read(os.path.join(tree, 'modules.builtin.modinfo'), True).split(b'\0')
    gpu = sorted({ln.split()[2] for ln in read(os.path.join(tree, 'modules.alias')).splitlines()
                  if ln.startswith('alias of:') and ln.split()[1].endswith('Capple,agx-g17s')})
    state, why, prof = mem_default(sleep_c, header, dt_facts(tree))
    arm = sleep_c[sleep_c.index('static void apple_sleep_set_wd2('):]
    arm = arm[:arm.index('\n}\n')]
    suspend = wdt[wdt.index('static int apple_wdt_suspend('):]
    return {
        'commit': pins.COMMITS[build], 'sleep.c': sleep_blob,
        'mem_resolves_to': state, 'mem_why': why,
        's2idle_platform_words': prof['s2idle_words'] if prof else None,
        'dpm_watchdog': 'CONFIG_DPM_WATCHDOG=y' in config,
        's2idle_net_in_signed_build': any(
            x.startswith(b'apple_sleep.parm=' + NET_PARAM.encode()) for x in builtin),
        's2idle_net_patches_that_apply': [b for b, p in NETS.items() if net_applies(build, p)],
        'apple_wdt_stops_in_suspend': 'apple_wdt_stop(' in suspend[:suspend.index('\n}\n')],
        'deep_net_sets_reset_route': 'AON_WDT_SLEEP' in arm,
        'gpu_module': gpu,
    }


def rust_gap():
    """Bound drivers the C-only callback scan printed as having no callbacks and no source."""
    names = []
    for line in read(PMSCAN).splitlines():
        f = line.split()
        if len(f) == 4 and f[0] == '-' and f[2] == f[3] == '-':
            names.append(f[1])
    return names


def static():
    return {'builds': {b: build_facts(b) for b in TREES}, 'scan_rows_without_source': rust_gap()}


# --- gate: one capture ---------------------------------------------------------------------

FILES = {
    'release': 'proc/sys/kernel/osrelease',
    'cmdline': 'proc/cmdline',
    'mem_sleep': 'sys/power/mem_sleep',
    'pm_test': 'sys/power/pm_test',
    'net': 'sys/module/apple_sleep/parameters/' + NET_PARAM,
    'console': 'sys/module/printk/parameters/console_suspend',
    'open_timeout': 'sys/module/watchdog/parameters/open_timeout',
    'trial': 'proc/device-tree/chosen/aurora,trial',
}


def selected(text):
    m = re.fullmatch(r'(?:\S+ )*\[(\S+)\](?: \S+)*', (text or '').strip())
    return m.group(1) if m else None


def sleep_conf(root):
    """The [Sleep] values systemd would use, main file first and drop-ins in name order."""
    names = [os.path.join(root, 'etc/systemd/sleep.conf')]
    drop = os.path.join(root, 'etc/systemd/sleep.conf.d')
    if os.path.isdir(drop):
        names += [os.path.join(drop, n) for n in sorted(os.listdir(drop)) if n.endswith('.conf')]
    out = {}
    for name in names:
        if os.path.isfile(name):
            for line in read(name).splitlines():
                m = re.match(r'\s*(\w+)\s*=\s*(.*?)\s*$', line)
                if m:
                    out[m.group(1)] = m.group(2)
    return out


def ordinary_state(mem_sleep, conf):
    """What systemctl suspend, a menu or the lid would reach. None: suspend is held."""
    if conf.get('AllowSuspend', 'yes').lower() in ('no', 'false', '0', 'off'):
        return None
    first = (conf.get('SuspendState') or 'mem standby freeze').split()[0]
    if first != 'mem':
        return {'freeze': 's2idle', 'standby': 'shallow'}.get(first, 'unknown')
    mode = (conf.get('MemorySleepMode') or '').split()
    return mode[0] if mode else (mem_sleep or 'unknown')


def gate(root, plan):
    """[(item, ok, detail)]. Everything must be ok to admit."""
    got = {}
    for key, path in FILES.items():
        try:
            got[key] = read(os.path.join(root, path)).strip()
        except OSError:
            got[key] = None
    args = (got['cmdline'] or '').split()
    asked = [a.split('=', 1)[1] for a in args if a.startswith(f'apple_sleep.{NET_PARAM}=')]
    deflt = selected(got['mem_sleep'])
    target = 's2idle' if plan == 'freeze' else deflt
    rows = []

    def add(item, ok, detail):
        rows.append((item, bool(ok), detail))

    m = re.fullmatch(r'7\.3\.0-1-(\d+)-ARCH\S*', got['release'] or '')
    build = m.group(1) if m else None
    add('known build', build in TREES, got['release'] or 'missing')
    add('no test left selected', selected(got['pm_test']) == 'none', got['pm_test'] or 'missing')
    # Deep has its own path, callbacks and wake. No pass on this Mac covers it.
    add('target is the qualified path', target == 's2idle',
        's2idle' if target == 's2idle' else f'{plan} reaches {target}, a separate qualification')
    user = ordinary_state(deflt, sleep_conf(root))
    add('ordinary suspend held or on the same path', user is None or user == target,
        'held (AllowSuspend=no)' if user is None else f'systemctl suspend reaches {user}')

    live = got['net'] or ''
    secs = int(live) if re.fullmatch(r'[0-9]{1,9}', live) else None
    add('hang net built in', got['net'] is not None,
        f'{NET_PARAM} {"present" if got["net"] is not None else "absent"}')
    add('hang net on, in range', secs is not None and NET_FLOOR <= secs <= NET_MAX,
        f'{live or "none"} s (kernel clamps to {NET_MIN}-{NET_MAX}; this tool wants '
        f'{NET_FLOOR} or more)')
    add('command line agrees with the kernel', asked[-1:] == [live] and secs is not None,
        f'asked {asked[-1:] or "nothing"}, running {live or "nothing"}')
    add('console stays on', 'no_console_suspend' in args or got['console'] == 'N',
        got['console'] or 'missing')
    # The net ends at .end. Only a loader-armed watchdog the kernel stops feeding covers a
    # machine that resumed without display, network or storage. A Stage 1 trial arms one. A
    # "kernel;dtb;initramfs" value is Aura b20's other kind of trial, which arms none.
    trial = (got['trial'] or '').strip('\0')
    add('something covers a resume with no display, network or disk',
        re.fullmatch(r'[1-9]\d*', got['open_timeout'] or '') and trial and ';' not in trial,
        f"open_timeout={got['open_timeout']}, {'trial' if trial else 'plain'} start")
    return rows


OPERATOR = ('nothing on USB-C and no SD card', 'someone present, on AC, lid open',
            'an SSH session on a second machine running dmesg -w before the test',
            'the panel lit when the test starts, as in the December 16 failure')


def refuse_live(root):
    real = os.path.realpath(root)
    return real == '/' or any(real == p or real.startswith(p + '/')
                              for p in ('/proc', '/sys', '/dev', '/etc', '/run', '/boot'))


def main(argv):
    if argv[:1] == ['static'] and argv[1:] in ([], ['--json']):
        facts = static()
        if argv[1:]:
            print(json.dumps(facts, indent=1, sort_keys=True))
            return 0
        keys = [k for k in facts['builds']['58'] if k not in ('commit', 'sleep.c')]
        print('| fact | ' + ' | '.join(facts['builds']) + ' |')
        print('|---' * (len(facts['builds']) + 1) + '|')
        for k in keys:
            print(f'| {k} | ' + ' | '.join(
                ', '.join(v) or 'none' if isinstance(v, list) else str(v)
                for v in (f[k] for f in facts['builds'].values())) + ' |')
        print('\nBound drivers the C-only scan has no source for: '
              + ', '.join(facts['scan_rows_without_source']))
        return 0
    if len(argv) == 3 and argv[0] == 'gate' and argv[2] in ('freeze', 'mem'):
        if refuse_live(argv[1]) or not os.path.isdir(argv[1]):
            print('gate reads a saved capture directory only', file=sys.stderr)
            return 2
        rows = gate(argv[1], argv[2])
        for item, ok, detail in rows:
            print(f"{'ok    ' if ok else 'REFUSE'} {item}: {detail}")
        print('A person must still confirm: ' + '; '.join(OPERATOR) + '.')
        return 0 if all(ok for _, ok, _ in rows) else 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
