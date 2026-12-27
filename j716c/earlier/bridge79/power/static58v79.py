#!/usr/bin/python3 -IB
"""Offline 58 vs 79 comparison of power domains, clocks, devices, sleep code and kernel config.

  python3 -IB static58v79.py [--out DIR] [--no-live]

Reads the installed 58 and staged 79 module trees, the immutable eye79 bundle, the
build 58 source and pinned 79 upstream files under upstream/. --no-live skips the
running 58 device tree (/sys/firmware/devicetree/base, read-only). Writes only
static-58v79.json and static-58v79.md into --out (default evidence/). No network.
Exit 0 written, 2 an input is missing or does not match its pinned hash.
"""
import fnmatch
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
import dtcompare  # noqa: E402
import fdt  # noqa: E402

SUMMIT = os.path.dirname(os.path.dirname(HERE))
B58 = '84734bd09c79f298a478c7483a1ba611621d6964'
B79 = 'eaa4888ea110be7d054c0d8c04de44b90971fc0d'
GH = 'https://github.com/aurora-silicon/linux/blob/{rev}/{path}#L{a}-L{b}'
M58 = '/usr/lib/modules/7.3.0-1-58-ARCH'
M79 = os.path.join(SUMMIT, 'kernel/bundles/eye79/root/usr/lib/modules/7.3.0-1-79-ARCH')
SRC58 = os.path.join(SUMMIT, 'sleep/upstream/src58/linux-' + B58)
SRC79 = os.path.join(HERE, 'upstream/79-eaa4888')
INPUTS = {
    'pkg58_dtb': (M58 + '/dtbs/t6050-j716c.dtb',
                  '812fc0f71bb0a9f9b9604eef8dd7ea02325576eb55764dc9c1fa593be49b717e'),
    'pkg79_dtb': (M79 + '/dtbs/t6050-j716c.dtb',
                  '3381876363ae3e1d3bc5cd977a963b2e9c6219f0947c2e0610ad5c98dc8d89c4'),
    'boot79_dtb': (os.path.join(SUMMIT, 'kernel/bundles/eye79/efi/aurora/eye79/t6050-j716c-j716s.dtb'),
                   '2a3fdabbe9847d89e1018a1067778240a20bf8d5f4bd8a1190c170974e0d45d6'),
    'config58': (M58 + '/config', '618b0f9b3a695d7c4ddd3813603e37ae77614291edbcd8fa1b1f64880aa7a862'),
    'config79': (M79 + '/config', '410a1bff3f619ef0464e7e1b2b8279246bc6da536eeae5a0b7a1ebc0fc171c38'),
    'modinfo58': (M58 + '/modules.builtin.modinfo', None),
    'modinfo79': (M79 + '/modules.builtin.modinfo', None),
    'alias79': (M79 + '/modules.alias', None),
    'order58': (M58 + '/modules.order', None),
    'order79': (M79 + '/modules.order', None),
    'builtin58': (M58 + '/modules.builtin', None),
    'builtin79': (M79 + '/modules.builtin', None),
    'ancestry': (os.path.join(HERE, 'upstream/compare/ancestry.json'), None),
}
PM_CONFIG = re.compile(r'^CONFIG_(PM|SUSPEND|HIBERNAT|CPU_IDLE|ARM_PSCI_CPUIDLE|APPLE|PCIEASPM|THERMAL|'
                       r'WATCHDOG|RTC|NO_HZ|HZ|WQ_POWER|GENERIC_PM|PM_GENERIC|POWER_SUPPLY|SENSORS_MACSMC|'
                       r'DEVFREQ|ENERGY_MODEL|DPM_WATCHDOG|PSTORE|SCHED_MC|TICK|IRQ_TIME|NVME|USB_DWC3|'
                       r'THUNDERBOLT|BT|BRCM|ARM_APPLE)')
PM_MODULE = re.compile(r'(pmgr|pmp|pmc|sleep|wdt|watchdog|dart|dwc3|thermal|hwmon|macsmc|cpuidle|aspm|'
                       r'pcie|rtkit|power|battery|clk|tps6598|typec)', re.I)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def check_inputs():
    bad = []
    for key, (path, digest) in INPUTS.items():
        if not os.path.isfile(path):
            bad.append(f'{key}: missing {path}')
        elif digest and sha256(path) != digest:
            bad.append(f'{key}: hash mismatch {path}')
    return bad


def dtb(key):
    with open(INPUTS[key][0], 'rb') as fh:
        return fdt.scrub(fdt.parse_dtb(fh.read())[0])


def config(path):
    out = {}
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            line = line.strip()
            m = re.match(r'^(CONFIG_[A-Za-z0-9_]+)=(.*)$', line)
            if m:
                out[m.group(1)] = m.group(2)
            m = re.match(r'^# (CONFIG_[A-Za-z0-9_]+) is not set$', line)
            if m:
                out[m.group(1)] = 'n'
    return out


def config_diff(a, b):
    changed = {k: [a.get(k), b.get(k)] for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)}
    pm = {k: v for k, v in changed.items() if PM_CONFIG.match(k)}
    return {'changed_total': len(changed), 'pm_relevant': pm}


def builtin_params(path):
    out = {}
    with open(path, 'rb') as fh:
        for rec in fh.read().split(b'\0'):
            m = re.match(rb'^([A-Za-z0-9_]+)\.parm=([A-Za-z0-9_]+):', rec)
            if m:
                out.setdefault(m.group(1).decode(), set()).add(m.group(2).decode())
    return out


def param_diff(a, b):
    out = {}
    for mod in sorted(set(a) | set(b)):
        x, y = a.get(mod, set()), b.get(mod, set())
        if x != y:
            out[mod] = {'removed': sorted(x - y), 'added': sorted(y - x)}
    return out


def of_alias_patterns(alias_path, modinfo_path):
    """(glob, module) pairs for device-tree matches: modules.alias plus built-in modinfo."""
    pats = []
    with open(alias_path) as fh:
        for line in fh:
            parts = line.split()
            if len(parts) == 3 and parts[0] == 'alias' and parts[1].startswith('of:'):
                pats.append((parts[1], parts[2]))
    with open(modinfo_path, 'rb') as fh:
        for rec in fh.read().split(b'\0'):
            m = re.match(rb'^([A-Za-z0-9_]+)\.alias=(of:.*)$', rec)
            if m:
                pats.append((m.group(2).decode(errors='replace'), m.group(1).decode() + ' (built-in)'))
    return pats


def drivers_for(node_path, node, pats):
    """Modules whose of: alias matches this node's modalias (of:N<name>T<type>C<compat>...)."""
    compats = fdt.strings(node.get('compatible', b''))
    name = node_path.rsplit('/', 1)[-1].split('@', 1)[0]
    modalias = f'of:N{name}T' + ''.join('C' + c for c in compats)
    return sorted({mod for pat, mod in pats if fnmatch.fnmatchcase(modalias, pat)}), compats


def module_set(order, builtin):
    names = set()
    for path in (order, builtin):
        with open(path) as fh:
            for line in fh:
                line = line.strip()
                if line:
                    names.add(os.path.basename(line).rsplit('.ko', 1)[0].replace('-', '_'))
    return names


def module_diff(a, b):
    only58, only79 = sorted(a - b), sorted(b - a)
    return {'only58': only58, 'only79': only79,
            'pm_only58': [m for m in only58 if PM_MODULE.search(m)],
            'pm_only79': [m for m in only79 if PM_MODULE.search(m)]}


def domain_table(nodes):
    return dtcompare.Tree(nodes).domains()


def apply_delta(live58, pkg58, pkg79):
    """Predict the live 79 domain table: the running 58 table plus the upstream 58->79 package delta.

    The boot loader's runtime fixups (GPU, DCP, ISP, SEP enables and three firmware-owned PCIe
    and fabric domains on 58) are kept, because they are applied to any kernel's tree.
    """
    pred = {k: dict(v) for k, v in live58.items()}
    delta = dtcompare.dict_diff(pkg58, pkg79)
    for key in delta['added']:
        pred[key] = dict(pkg79[key])
    for key in delta['removed']:
        pred.pop(key, None)
    for key, fields in delta['changed'].items():
        for f, (old, new) in fields.items():
            if key not in pred:
                continue
            if new is None:
                pred[key].pop(f, None)
            else:
                pred[key][f] = new
    return pred, delta


def src_line(path, pattern, base):
    """First line matching pattern in a source file: (line, text) or (None, None)."""
    full = os.path.join(base, path)
    try:
        with open(full, encoding='utf-8', errors='replace') as fh:
            for i, line in enumerate(fh, 1):
                if re.search(pattern, line):
                    return i, line.strip()
    except OSError:
        pass
    return None, None


def source_evidence():
    """Line-level anchors for each claim; a missing anchor makes the claim unverified."""
    claims = [
        ('dart-keep-live', 'drivers/iommu/apple-dart.c', r'keep-live-across-sleep', None,
         'DART stays awake through s2idle when its consumer is a live USB controller (963d20abf)'),
        ('dart-keep-live-suspend', 'drivers/iommu/apple-dart.c', r'if \(!dart->keep_live \|\| pm_suspend_via_firmware',
         None, 'suspend skips the DART save and marks the awake path; firmware sleep keeps the old path'),
        ('scaler-autosuspend', 'drivers/media/platform/apple/scaler/apple-scaler-drv.c',
         r'pm_runtime_set_autosuspend_delay\(dev, MSR23_AUTOSUSPEND_MS\)', 'pm_runtime_resume_and_get\\(dev\\);',
         'MSR23 scaler: 79 autosuspends after 1 s; 58 keeps the probe reference, so msr0/msr1 stay on'),
        ('scaler-put-after-probe', 'drivers/media/platform/apple/scaler/apple-scaler-drv.c',
         r'm->probed = true;', None, '79 drops the probe-time runtime-PM reference'),
        ('pmc-floor-name', 'drivers/pmdomain/apple/pmc.c', r'kasprintf\(GFP_KERNEL, "pmc-%s", label\)', None,
         'PMC floor domains register as pmc-<label>: soc-vmax appears as provider pmc-soc-vmax'),
        ('pmc-floor-add', 'drivers/pmdomain/apple/pmc.c', r'static int apple_pmc_floor_add', None,
         'a rail floor holds the SoC rail at a level while any device in it is powered'),
        ('auss-gated', 'arch/arm64/boot/dts/apple/t6050-die0.dtsi', r'genpd powers\s*$|it on only while a USB4 router',
         None, 'AUSS: boot loader leaves it gated; genpd powers it only while a USB4 router is active'),
        ('wdt-hibernation', 'drivers/watchdog/apple_wdt.c', r'hibernation_restore_timeout', None,
         'new watchdog backstop parameter for hibernation restore'),
        ('pwrstate-firmware-owned', 'drivers/pmdomain/apple/pmgr-pwrstate.c', r'bool firmware_owned;', None,
         'firmware-owned domains are never powered off or on by Linux'),
    ]
    out = []
    for cid, path, pat79, pat58, text in claims:
        l79, t79 = src_line(path, pat79, SRC79)
        rec = {'id': cid, 'claim': text, 'path': path, 'line79': l79,
               'link79': GH.format(rev=B79, path=path, a=l79, b=l79 + 2) if l79 else None,
               'verified79': l79 is not None}
        l58, _ = src_line(path, pat79, SRC58)
        rec['in58'] = l58 is not None
        if pat58:
            l58b, _ = src_line(path, pat58, SRC58)
            rec['line58_ref'] = l58b
            rec['link58'] = GH.format(rev=B58, path=path, a=l58b, b=l58b + 2) if l58b else None
        out.append(rec)
    return out


FIX_APPLICABILITY = {
    # commit -> (applies to J716c?, reason). Decided from the J716c trees, not from the subject line.
    '963d20abf11b700c03a53c92f143dbb81bc55d16': ('yes', 'J716c left-usb4 DARTs gain apple,keep-live-across-sleep '
                                                 'in the 79 tree (six DARTs, see dt.pkg)'),
    '37fc510729200189382ceb5b8c477137992ed2bc': ('no', 'J716s only; the J716c gfx domain is always-on in 58 '
                                                 'and 79 already, so the GPU crash path is closed on both'),
    '02e75d85ed95e4c1eeffb7db071cf89175228640': ('deep-only', 'reached only through dcp_s2r_quiesce (firmware sleep)'),
    'f2971b774b6f0f25c562c3c608fdbc2507719c36': ('yes', 'Centauri T6050 Bluetooth host sleep across s2idle'),
    '4a211269e72a48b32c3c68115a684a56a7419cdb': ('yes', 'Thunderbolt CIO sleep plan for s2idle'),
    '7f674cf7d5a872e892e60dfdab867b3dcd372372': ('dock-only', 'needs a live PCIe tunnel (dock)'),
    '512c290115c97b20570a09271456a2687a70e3a3': ('noirq', 'external display crossbar after an s2idle power-off'),
    '88cd36fc6c5fb30215d254117843581b2fef7bb7': ('deep-only', 'RTKit polled idle'),
    'e227a10d3a050c5e79d500c7aa22196239016f6f': ('deep-only', 'DCP after deep sleep'),
    'a2ab157de6ed68c9f9ebd7c83d7250fbca599e2f': ('deep-only', 'external DCPs across deep sleep'),
    '6329bedec8e5174f5fe17dfd5cdf64dfca1011b3': ('yes', 'T6050 dispext ADMA restore skip'),
    '7476c15f93eb939ca650c3bd7c7b6a87938a6b5b': ('deep-only', 'DCP run bit after deep sleep'),
    '520e173f368e80beb41bb8b67224023aac7aa7f8': ('candidate', 'CLKREQ L1 substates: not in 79; staged as clk79'),
    '9c945548906709db139c9449adb1184dc5d092cd': ('no', 'PRC calibration head of PR 6580; its s2idle device pass '
                                                 'was the uncalibrated run, so 79 lacking it matches that run'),
}


def upstream_fixes():
    with open(INPUTS['ancestry'][0]) as fh:
        data = json.load(fh)
    out = []
    for sha, rec in sorted(data['commits'].items()):
        app, why = FIX_APPLICABILITY.get(sha, ('unknown', ''))
        out.append({'commit': sha, 'subject': rec['subject'], 'in58': rec['in58'], 'in79': rec['in79'],
                    'applies_j716c': app, 'why': why,
                    'link': f'https://github.com/aurora-silicon/linux/commit/{sha}'})
    return {'method': data['source'], 'fetched': data['fetched'], 'commits': out}


def classify(dt_pkg, fixups58, transform79, predicted, live58, drivers79=None):
    """Turn raw differences into improvement / unresolved-risk / false-positive rows."""
    rows = []

    def row(kind, subject, detail, evidence):
        rows.append({'class': kind, 'subject': subject, 'detail': detail, 'evidence': evidence})

    noise = dt_pkg['phandle_noise']
    row('false-positive', 'phandle renumbering',
        f"{noise['raw_reference_changes']} byte-level reference changes reduce to "
        f"{noise['semantic_reference_changes']} after resolving phandles", 'dt.pkg.phandle_noise')
    for key, fields in dt_pkg['domains']['changed'].items():
        if key in fixups58['domains']['changed'] and all(
                fixups58['domains']['changed'][key].get(f, [None, None])[1] == v[1] for f, v in fields.items()):
            row('false-positive', key, 'package change already applied to running 58 by the boot loader: '
                + ', '.join(fields), 'dt.fixups58')
    auss = [k for k, v in dt_pkg['domains']['changed'].items() if 'always-on' in v]
    for k in auss:
        row('improvement-predicted', k, 'always-on removed: domain may power down when no USB4 router is active; '
            'confirm with probe domain-releasable on 79', 'source:auss-gated')
        row('unresolved-risk', k, 'USB4/Thunderbolt hotplug must power the domain on; untested on J716c', 'untested')
    for path, fields in dt_pkg['devices']['changed'].items():
        if 'apple,keep-live-across-sleep' in fields:
            row('sleep-readiness', path, 'DART kept live through s2idle (963d20abf); costs idle power only '
                'while suspended with a live USB controller', 'source:dart-keep-live')
        if 'power-domains' in fields and any('soc-vmax' in x for x in (fields['power-domains'][1] or [])):
            row('unresolved-risk', path, 'gains the soc-vmax rail floor: SoC rail held at level 2 while this '
                'media block is powered (higher power during media use, none when idle)', 'source:pmc-floor-add')
        if fields.get('enabled') == [False, True]:
            mods, compats = (drivers79 or {}).get(path, (None, []))
            if mods == []:
                row('context', path, f"newly enabled in 79, but no 79 module or built-in driver matches "
                    f"{compats}: an unbound platform device with no runtime PM or sleep callbacks", 'alias79')
            elif mods:
                row('unresolved-risk', path, f"newly enabled in 79 and bound by {', '.join(mods)}: needs "
                    'runtime suspend and adds device-stage sleep callbacks', 'alias79')
            else:
                row('unresolved-risk', path, 'newly enabled in 79; needs a bound driver and runtime suspend',
                    'dt.pkg')
    for path in dt_pkg['thermal']['added']:
        if path.count('/') == 2:
            row('context', path, 'new kernel thermal zone with a 100 °C passive trip on CPU cooling devices '
                '(CPU worker owns the policy); probe must not treat the extra zone as a regression', 'dt.pkg.thermal')
    if dt_pkg['hwmon']['changed']:
        row('false-positive', 'SMC hwmon node names',
            f"{len(dt_pkg['hwmon']['changed'])} sensor nodes renamed to lower case; labels unchanged, so "
            'read sensors by label, never by hwmon index', 'dt.pkg.hwmon')
    for path in dt_pkg['floors']['added']:
        row('context', path, 'new PMC rail floor domain; registers as pmc-<label>', 'source:pmc-floor-name')
    tr = transform79['devices']['changed']
    row('context', 'boot tree transform (79)',
        f'{len(tr)} device nodes changed by the v10 j716s transform; the same transform is applied on 58',
        'dt.transform79')
    return rows


def write_md(path, rep):
    lines = ['# Static 58 vs 79 comparison (generated by static58v79.py)', '',
             f"Build 58 `{B58[:12]}`, build 79 `{B79[:12]}`. Inputs are pinned by sha256 in the script.", '',
             '## Classified differences', '', '| class | subject | detail | evidence |', '|---|---|---|---|']
    for r in rep['classified']:
        lines.append(f"| {r['class']} | `{r['subject']}` | {r['detail']} | {r['evidence']} |")
    lines += ['', '## Upstream fixes (ancestry from the GitHub compare API)', '',
              '| commit | in 58 | in 79 | applies to J716c | subject |', '|---|---|---|---|---|']
    for c in rep['upstream_fixes']['commits']:
        lines.append(f"| [{c['commit'][:12]}]({c['link']}) | {c['in58']} | {c['in79']} | "
                     f"{c['applies_j716c']}: {c['why']} | {c['subject']} |")
    lines += ['', '## Source anchors at 79', '']
    for s in rep['source_evidence']:
        state = 'verified' if s['verified79'] else 'NOT FOUND'
        link = f"[{s['path']}:{s['line79']}]({s['link79']})" if s['link79'] else s['path']
        lines.append(f"- {s['id']} ({state}, in 58: {s['in58']}): {s['claim']}. {link}")
    lines += ['', '## Kernel configuration', '',
              f"{rep['config']['changed_total']} symbols differ; PM-relevant:", '']
    for k, (a, b) in rep['config']['pm_relevant'].items():
        lines.append(f'- `{k}`: {a} -> {b}')
    lines += ['', '## Built-in module parameters', '']
    for m, d in rep['builtin_params'].items():
        lines.append(f"- `{m}`: added {d['added']}, removed {d['removed']}")
    lines += ['', '## Predicted live 79 power domains', '',
              'Running 58 table plus the 58->79 package delta, listed as running 58 -> predicted 79. '
              'Package changes the 58 boot loader already applies are left out. `probe.py` on 79 checks '
              'this prediction.', '']
    for k, v in rep['predicted_live79']['changes'].items():
        lines.append(f'- `{k}`: {v}')
    with open(path, 'w') as fh:
        fh.write('\n'.join(lines) + '\n')


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    out_dir = os.path.join(HERE, 'evidence')
    live = True
    while argv:
        a = argv.pop(0)
        if a == '--out' and argv:
            out_dir = argv.pop(0)
        elif a == '--no-live':
            live = False
        else:
            print(__doc__, file=sys.stderr)
            return 2
    bad = check_inputs()
    if bad:
        print(json.dumps({'error': 'inputs', 'detail': bad}))
        return 2
    pkg58, pkg79, boot79 = dtb('pkg58_dtb'), dtb('pkg79_dtb'), dtb('boot79_dtb')
    rep = {'schema': 'bridge79.power.static/1', 'build58': B58, 'build79': B79,
           'inputs': {k: {'path': v[0], 'sha256': v[1] or sha256(v[0])} for k, v in INPUTS.items()}}
    dt_pkg = dtcompare.compare(pkg58, pkg79)
    transform79 = dtcompare.compare(pkg79, boot79)
    rep['dt'] = {'pkg': dt_pkg, 'transform79': transform79}
    if live:
        live58 = fdt.scrub(fdt.read_fs_tree('/sys/firmware/devicetree/base')[0])
        fixups58 = dtcompare.compare(pkg58, live58)
        rep['dt']['fixups58'] = fixups58
        d_live58 = domain_table(live58)
    else:
        fixups58 = {'domains': {'changed': {}}, 'devices': {'changed': {}}}
        d_live58 = domain_table(pkg58)
    pred, delta = apply_delta(d_live58, domain_table(pkg58), domain_table(pkg79))
    rep['predicted_live79'] = {
        'basis': 'live58' if live else 'pkg58',
        'domains': pred,
        'package_delta': {k: v for k, v in delta['changed'].items()},
        # what 79 should change on this machine: the package delta minus what the 58 boot
        # loader already applies (apcie-gp, fab6-soc, apcie-sys-gp)
        'changes': {k: {f: [d_live58.get(k, {}).get(f), pred.get(k, {}).get(f)]
                        for f in set(d_live58.get(k, {})) | set(pred.get(k, {}))
                        if d_live58.get(k, {}).get(f) != pred.get(k, {}).get(f)}
                    for k in set(d_live58) | set(pred) if d_live58.get(k) != pred.get(k)},
        'added': delta['added'], 'removed': delta['removed'],
        'expected_new_providers': ['pmc-' + v['label'] for k, v in dtcompare.Tree(pkg79).floors().items()
                                   if k not in dtcompare.Tree(pkg58).floors()],
    }
    rep['config'] = config_diff(config(INPUTS['config58'][0]), config(INPUTS['config79'][0]))
    rep['builtin_params'] = param_diff(builtin_params(INPUTS['modinfo58'][0]), builtin_params(INPUTS['modinfo79'][0]))
    rep['modules'] = module_diff(module_set(INPUTS['order58'][0], INPUTS['builtin58'][0]),
                                 module_set(INPUTS['order79'][0], INPUTS['builtin79'][0]))
    rep['upstream_fixes'] = upstream_fixes()
    rep['source_evidence'] = source_evidence()
    pats79 = of_alias_patterns(INPUTS['alias79'][0], INPUTS['modinfo79'][0])
    drivers79 = {path: drivers_for(path, pkg79[path], pats79)
                 for path, f in dt_pkg['devices']['changed'].items()
                 if f.get('enabled') == [False, True] and path in pkg79}
    rep['drivers79_new_nodes'] = {k: {'compatible': c, 'drivers': m} for k, (m, c) in drivers79.items()}
    rep['classified'] = classify(dt_pkg, fixups58, transform79, pred, d_live58, drivers79)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, 'static-58v79.json'), 'w') as fh:
        json.dump(rep, fh, indent=1, sort_keys=True, default=sorted)
        fh.write('\n')
    write_md(os.path.join(out_dir, 'static-58v79.md'), rep)
    print(json.dumps({'written': [os.path.join(out_dir, 'static-58v79.json'),
                                  os.path.join(out_dir, 'static-58v79.md')],
                      'classified': len(rep['classified']),
                      'unverified_sources': [s['id'] for s in rep['source_evidence'] if not s['verified79']]}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
