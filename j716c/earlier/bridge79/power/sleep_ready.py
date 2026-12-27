#!/usr/bin/python3 -IB
"""Offline sleep-readiness analysis for J716c, 58 vs 79. Never suspends, never reads /sys/power.

  python3 -IB sleep_ready.py [--static FILE] [--probe58 FILE] [--probe79 FILE] [--out DIR]

Inputs: the static58v79 report (default evidence/static-58v79.json), the two kernel
configs, the earlier sleep investigation (summit/sleep, read-only), the candidate
WD2 net port in candidates/ with the pinned 79 sources, and optional probe.py
snapshots. Writes sleep-readiness.json and .md into --out (default evidence/).
Exit 0 written, 2 missing input. The verdict is never "ready": no sleep was run.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SUMMIT = os.path.dirname(os.path.dirname(HERE))
CONFIG = {'58': '/usr/lib/modules/7.3.0-1-58-ARCH/config',
          '79': os.path.join(SUMMIT, 'kernel/bundles/eye79/root/usr/lib/modules/7.3.0-1-79-ARCH/config')}
FINDINGS = os.path.join(SUMMIT, 'sleep/FINDINGS.md')
PMSCAN = os.path.join(SUMMIT, 'sleep/evidence/pmscan-58.txt')
NET58 = os.path.join(SUMMIT, 'sleep/patches/0001-soc-apple-sleep-opt-in-WD2-hang-safety-net-for-s2idl.patch')
NET79 = os.path.join(HERE, 'candidates/0001-79-soc-apple-sleep-WD2-s2idle-net.patch')
SRC79 = os.path.join(HERE, 'upstream/79-eaa4888')
SLEEP_CONFIG = ('CONFIG_SUSPEND', 'CONFIG_HIBERNATION', 'CONFIG_PM_SLEEP', 'CONFIG_PM_DEBUG',
                'CONFIG_PM_SLEEP_DEBUG', 'CONFIG_DPM_WATCHDOG', 'CONFIG_PSTORE', 'CONFIG_PSTORE_RAM',
                'CONFIG_PM_ADVANCED_DEBUG')


def config(path):
    out = {}
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            m = re.match(r'^(CONFIG_[A-Z0-9_]+)=(.*)$', line.strip())
            if m:
                out[m.group(1)] = m.group(2)
            m = re.match(r'^# (CONFIG_[A-Z0-9_]+) is not set$', line.strip())
            if m:
                out[m.group(1)] = 'n'
    return {k: out.get(k, 'absent') for k in SLEEP_CONFIG}


def patch_applies(patch, files):
    """Dry-run a patch against pinned sources inside a private temporary copy."""
    if not shutil.which('patch') or not os.path.isfile(patch):
        return None
    with tempfile.TemporaryDirectory(prefix='sleepready-', dir=os.path.join(HERE, 'scratch')) as tmp:
        for rel in files:
            dst = os.path.join(tmp, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(os.path.join(SRC79, rel), dst)
        res = subprocess.run(['patch', '-p1', '--dry-run', '--force', '-i', patch], cwd=tmp,
                             capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        fuzz = len(re.findall(r'with fuzz', res.stdout))
        failed = len(re.findall(r'Hunk #\d+ FAILED', res.stdout))
        return {'rc': res.returncode, 'fuzz_hunks': fuzz, 'failed_hunks': failed}


def wake_enabled(snap):
    if not snap:
        return None
    return sorted(k for k, v in snap.get('devices', {}).items() if v.get('wakeup') == 'enabled')


def load_json(path):
    if not path:
        return None
    with open(path) as fh:
        return json.load(fh)


def analyze(static, p58, p79):
    items = []

    def add(iid, status, text, evidence):
        items.append({'id': iid, 'status': status, 'detail': text, 'evidence': evidence})

    cfg = {b: config(p) for b, p in CONFIG.items()}
    add('config', 'same' if cfg['58'] == cfg['79'] else 'differs',
        'Sleep-related config is identical on both: s2idle and deep built, hibernation off, '
        'PM debug on, no kernel DPM watchdog, pstore with RAM backend as a module'
        if cfg['58'] == cfg['79'] else json.dumps(cfg), 'kernel configs')
    if cfg['79'].get('CONFIG_HIBERNATION') == 'n':
        add('wdt-hibernation', 'false-positive', '79 adds an apple_wdt hibernation-restore backstop, but '
            'hibernation is not configured on either build: dead code here', 'source:wdt-hibernation')
    if cfg['58'].get('CONFIG_DPM_WATCHDOG') == 'n' and cfg['79'].get('CONFIG_DPM_WATCHDOG') == 'n':
        add('dpm-watchdog', 'blocker', 'Neither build has the kernel DPM watchdog, and apple_wdt stops WD2 in '
            '.suspend on both (apple_wdt.c), so a device callback that hangs after apple_wdt has suspended is '
            'not reset; the console is suspended too, so the hang is silent', 'configs, apple_wdt.c')
    add('dec16-hang', 'blocker', 'The build 58 pm_test=devices freeze of December 16 is unexplained '
        '(sleep/FINDINGS.md: H1 display restore, H2 stalled callback, H3 configuration). '
        'No unattended sleep on either build until the supervised discriminating run.', 'sleep/FINDINGS.md')
    fixes = static['upstream_fixes']['commits']
    applicable = [c for c in fixes if c['applies_j716c'] == 'yes' and c['in79'] and not c['in58']]
    add('upstream-s2idle-fixes', 'improved-in-79', f'{len(applicable)} upstream s2idle fixes that apply to the '
        'J716c device stage are in 79 and not in 58: ' + ', '.join(c['commit'][:12] + ' ' + c['subject'][:60]
                                                                  for c in applicable), 'static:upstream_fixes')
    deep = [c['commit'][:12] for c in fixes if c['applies_j716c'] == 'deep-only' and c['in79']]
    add('deep-only-fixes', 'context', f'{len(deep)} fixes in 79 affect the deep path. '
        'On the full J716c profile, apple_sleep.deep=N does not disable deep sleep. '
        'The saved 58 selection for mem is deep. Check mem_sleep on each new boot. '
        'A freeze test exercises only s2idle. Commits ' + ', '.join(deep),
        'static:upstream_fixes, system/sleepreview/selected-58.txt')
    gfx = static['predicted_live79']['domains'].get('power-management@2300e80000/power-controller@110', {})
    if gfx.get('always-on'):
        add('gfx-always-on', 'false-positive', 'The J716s GFX crash fix (37fc51072) is not needed on J716c: '
            'gfx is always-on in the 58 and 79 J716c trees', 'static:predicted_live79')
    kl = [p for p, f in static['dt']['pkg']['devices']['changed'].items() if 'apple,keep-live-across-sleep' in f]
    add('usb-dart-keep-live', 'improved-in-79', f'{len(kl)} USB DARTs stay live through s2idle on 79 '
        '(963d20abf): closes the forced-suspend-under-live-USB reset found on a J714s; '
        'H2 lead only if USB was in use at the December 16 test', 'source:dart-keep-live')
    prc = [c for c in fixes if c['commit'].startswith('9c9455489067')]
    if prc and not prc[0]['in79']:
        add('pr6580-conditions', 'consistent', 'The same-model s2idle pm_test=devices pass (PR 6580) was the '
            'uncalibrated PRC run; 79 lacks the PRC calibration commit too, so 79 matches that run', 'static')
    add('display-h1', 'unresolved', 'No 79 change targets the s2idle display restore (H1): the DCP fixes in '
        '79 are deep-sleep only', 'static:upstream_fixes')
    net = patch_applies(NET79, ['drivers/soc/apple/sleep.c', 'drivers/soc/apple/sleep-test.c'])
    net58 = patch_applies(NET58, ['drivers/soc/apple/sleep.c', 'drivers/soc/apple/sleep-test.c'])
    if net is not None:
        add('wd2-net-port', 'candidate' if net['rc'] == 0 else 'blocker',
            f"The 58 WD2 s2idle safety net does {'not ' if net58 and net58['rc'] else ''}apply to 79 unchanged "
            f"({net58}); the port in candidates/ applies with {net['failed_hunks']} failed and "
            f"{net['fuzz_hunks']} fuzzed hunks and keeps 79's WD2 deadline in step. Not built or run.",
            'candidates/0001-79-soc-apple-sleep-WD2-s2idle-net.patch')
    nodes = static.get('drivers79_new_nodes') or {}
    unbound = sorted(k.rsplit('/', 1)[-1] for k, v in nodes.items() if not v['drivers'])
    bound = {k.rsplit('/', 1)[-1]: v['drivers'] for k, v in nodes.items() if v['drivers']}
    if nodes:
        add('new-devices', 'unresolved' if bound else 'no-change',
            f'{len(nodes)} nodes are newly enabled on 79. {len(unbound)} match no 79 driver (modules.alias and '
            f'built-in modinfo), so they add no sleep callbacks: {unbound[:3]}... The rest bind and add '
            f'device-stage callbacks no 58 sleep run exercised: {bound}. probe.py on 79 confirms the binding.',
            'static:drivers79_new_nodes')
    else:
        add('new-devices', 'unknown', 'static report has no driver lookup for newly enabled nodes', 'static')
    add('trial-window', 'constraint', 'A guarded 79 boot carries the 900 s watchdog auto-return and AC is '
        'required; never combine a sleep test with the trial boot. Sleep on 79 needs its own owner-present '
        'session with SSH from a second machine (sleep/FINDINGS.md, discriminating run).', 'trial79/RESUME.md')
    w58, w79 = wake_enabled(p58), wake_enabled(p79)
    if w58 is not None:
        add('wake-sources-58', 'context', f'{len(w58)} devices with wakeup enabled on 58: {w58[:12]}', 'probe58')
    if w79 is not None and w58 is not None:
        add('wake-sources-delta', 'context' if set(w58) == set(w79) else 'unknown',
            f'added on 79 {sorted(set(w79) - set(w58))}, removed {sorted(set(w58) - set(w79))}', 'probe79')
    elif w79 is None:
        add('wake-sources-79', 'unknown', 'no 79 snapshot yet: record probe.py on the second trial', 'untested')
    params58 = (p58 or {}).get('context', {}).get('sleep_params')
    if params58:
        add('apple-sleep-params-58', 'context', 'deep=%s untested_commit=%s pmu_notes=%s' % (
            params58.get('deep'), params58.get('untested_commit'), params58.get('pmu_notes')), 'probe58')
    blockers = [i['id'] for i in items if i['status'] == 'blocker']
    return {
        'schema': 'bridge79.power.sleep_ready/1',
        'verdict': 'not-ready' if blockers else 'unverified',
        'blockers': blockers,
        'items': items,
        'next_gate': 'Keep the hold. Review the separate WD2 test kernel and recovery plan with the owner '
                     'before a devices-only freeze test. This cannot qualify deep sleep or lid suspend. '
                     'See system/sleepreview/README.md and sleep/FINDINGS.md.',
        'never_done_here': ['suspend', 'pm_test', '/sys/power read or write', 'watchdog open', 'reboot'],
    }


def write_md(path, rep):
    lines = ['# J716c sleep readiness, 58 vs 79 (offline; generated by sleep_ready.py)', '',
             f"Verdict: **{rep['verdict']}**. Blockers: {', '.join(rep['blockers']) or 'none'}.", '',
             '| item | status | detail | evidence |', '|---|---|---|---|']
    for i in rep['items']:
        lines.append(f"| {i['id']} | {i['status']} | {i['detail']} | {i['evidence']} |")
    lines += ['', f"Next gate: {rep['next_gate']}", '']
    with open(path, 'w') as fh:
        fh.write('\n'.join(lines))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    opts = {'--static': os.path.join(HERE, 'evidence/static-58v79.json'), '--probe58': None,
            '--probe79': None, '--out': os.path.join(HERE, 'evidence')}
    while argv:
        x = argv.pop(0)
        if x in opts and argv:
            opts[x] = argv.pop(0)
        else:
            print(__doc__, file=sys.stderr)
            return 2
    for need in (opts['--static'], FINDINGS, PMSCAN, *CONFIG.values()):
        if not os.path.isfile(need):
            print(json.dumps({'error': 'missing input', 'path': need}))
            return 2
    os.makedirs(os.path.join(HERE, 'scratch'), exist_ok=True)
    rep = analyze(load_json(opts['--static']), load_json(opts['--probe58']), load_json(opts['--probe79']))
    os.makedirs(opts['--out'], exist_ok=True)
    with open(os.path.join(opts['--out'], 'sleep-readiness.json'), 'w') as fh:
        json.dump(rep, fh, indent=1, sort_keys=True)
        fh.write('\n')
    write_md(os.path.join(opts['--out'], 'sleep-readiness.md'), rep)
    print(json.dumps({'verdict': rep['verdict'], 'blockers': rep['blockers'], 'items': len(rep['items'])}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
