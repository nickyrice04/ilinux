"""CPU fixtures for qual.py (`qual.py cpu [--record]`): no GPU device, no shared lock, one thread at nice 19.

Every fixture states what it expects; positive fixtures must pass and negative ones must be caught. Groups:
  A  the real harness path (lab sandbox, mapping check, evaluator) on lavapipe: positives, injected corruption,
     dropped submissions, a missing barrier (results blind, sync validation not), crash, hang, silent exit,
     wrong driver, truncated output, reference mismatch, and drmparams without a render node
  B  evaluators on synthetic data: drmparams 58 -> 79 rule, glmatrix against the 58 reference, application pixel
     digests on a real 58 proof image, kernel stop lines, x86 TSO litmus, verdict precedence
  C  probe.py on fake sysfs trees, mutated pins, other releases and synthetic evidence
  D  tools/uapi_abi.py on mutated headers
  E  glmatrix on Zink over lavapipe (subset) and its --corrupt control
  F  tso-probe (this process only), G the S2-d14 guard on the real library and on fakes, H plan bounds and CLI
     refusals, I compare re-evaluation of this run
"""
import contextlib
import copy
import io
import json
import os
import shutil
import sys
import tempfile
import time
import zlib
from pathlib import Path


class Fx:
    def __init__(self):
        self.rows = []

    def check(self, name, ok, expect, detail=''):
        self.rows.append({'name': name, 'ok': bool(ok), 'expect': expect, 'detail': str(detail)[:400]})
        print(f'{"ok  " if ok else "FAIL"} {name:46s} {expect:30s} {str(detail)[:120]}', flush=True)


def fails(step):
    return sorted(s for s, v in (step.get('scenes') or {}).items() if v.get('status') != 'pass')


def group_a(q, ctx, fx, record):
    lvp = ctx.drv['lvp']
    s = q.run_vkqual(ctx, 'A1-pos-cpu', 'lvp', 'cpu')
    fx.check('A1 vkqual cpu size on lavapipe', s['status'] == 'pass' and len(s['scenes']) == 9, 'pass, 9 scenes',
             s['problems'] or s['trial'].get('mapping'))
    s2 = q.run_vkqual(ctx, 'A2-pos-smoke', 'lvp', 'smoke')
    fx.check('A2 vkqual smoke size on lavapipe', s2['status'] == 'pass', 'pass', s2['problems'])
    refp = q.REFS / 'lvp-vkqual.json'
    now = {'cpu': s['hashes'], 'smoke': s2['hashes'], 'driver_info': (s2.get('device') or {}).get('driver_info')}
    old = q.load_json(refp)
    if record or old is None:
        q.dump(refp, now)
        fx.check('A1/A2 lavapipe hashes recorded', True, 'recorded', refp.name)
    else:
        same = old.get('cpu') == now['cpu'] and old.get('smoke') == now['smoke']
        fx.check('A1/A2 hashes equal to refs/lvp-vkqual.json', same, 'deterministic',
                 '' if same else {k: (old.get(k), now.get(k)) for k in ('cpu', 'smoke')})
    for inj in ('flip', 'drop'):
        r = q.run_vkqual(ctx, f'A3-{inj}', 'lvp', 'cpu', extra=('--inject', inj))
        fx.check(f'A3 --inject {inj}: every scene caught', r['status'] == 'regression' and len(fails(r)) == 9,
                 'regression, 9 of 9 scenes', fails(r))
    r = q.run_vkqual(ctx, 'A4-nobarrier', 'lvp', 'cpu', extra=('--inject', 'nobarrier'))
    fx.check('A4 missing barrier, results only', not fails(r), 'scenes pass (known limit)',
             'serial lavapipe hides the race; only validation or a GPU can show it')
    r = q.run_vkqual(ctx, 'A5-nobarrier-validation', 'lvp', 'cpu', validation=True, extra=('--inject', 'nobarrier'))
    vv = [p for p in r['problems'] if p.startswith('validation layer')]
    fx.check('A5 missing barrier under sync validation', r['status'] == 'regression' and vv, 'regression', vv)
    r = q.run_vkqual(ctx, 'A6-validation', 'lvp', 'cpu', validation=True)
    m = (r['trial'].get('mapping') or {}).get('layer', {}) if isinstance(r['trial'].get('mapping'), dict) else {}
    fx.check('A6 clean run under validation, layer mapped', r['status'] == 'pass' and m.get('mapped'), 'pass',
             r['problems'] or 'layer mapped')
    r = q.run_vkqual(ctx, 'A7-crash', 'lvp', 'cpu', extra=('--selftest', 'crash'))
    fx.check('A7 crash after the device line', r['status'] == 'regression', 'regression',
             [p for p in r['problems'] if 'exit' in p or 'missing' in p][:2])
    r = q.run_vkqual(ctx, 'A8-hang', 'lvp', 'cpu', extra=('--selftest', 'hang'), timeout=6)
    fx.check('A8 hang', r['status'] == 'safety-stop' and r.get('safety_kind') == 'timeout',
             'safety-stop (timeout)', r['problems'][:1])
    r = q.run_vkqual(ctx, 'A9-silent', 'lvp', 'cpu', extra=('--selftest', 'silent'))
    fx.check('A9 exit 0 without output', r['status'] == 'regression' and r['trial'].get('rc') == 0,
             'regression despite exit 0', r['problems'][:1])
    r = q.run_vkqual(ctx, 'A10-wrong-driver', 'lvp', 'cpu', as_driver='sys')
    ident = [p for p in r['problems'] if 'driver_info' in p or 'not mapped' in p or p.startswith('device ')]
    fx.check('A10 lavapipe answering for the system driver', r['status'] == 'regression' and len(ident) == 3,
             'regression (3 identity checks)', ident)
    r = q.run_vkqual(ctx, 'A10-wrong-driver-d14', 'lvp', 'cpu', as_driver='d14')
    ident = [p for p in r['problems'] if 'driver_info' in p or 'not mapped' in p or p.startswith('device ')]
    fx.check('A10 lavapipe (same Mesa revision) answering for d14', r['status'] == 'regression' and len(ident) == 2 and
             not any('driver_info' in p for p in ident), 'regression (device and mapping)', ident)
    s1 = q.run_s1(ctx, 'A11-drmparams-no-device')
    fx.check('A11 drmparams without a render node', s1['status'] == 'unavailable' and 'open' in str(s1['problems']),
             'unavailable (no device opened)', s1['problems'])
    text = (ctx.out / 'A2-pos-smoke/stdout.txt').read_text()
    cut = '\n'.join(text.splitlines()[:-2]) + '\n'
    e = q.eval_vkqual(cut, None, lvp, 'smoke')
    fx.check('A12 truncated output', e['status'] == 'regression' and sum('missing' in p for p in e['problems']) == 2,
             'regression, 2 missing', e['problems'])
    ref = {'run': 'fixture', 'build': '58', 'hashes': dict(s2['hashes']), 'statuses': dict(s2['statuses'])}
    e = q.eval_vkqual(text, None, lvp, 'smoke', ref=ref)
    fx.check('A13 equal to its reference', e['status'] == 'pass' and e['reference']['match'], 'pass', e['problems'])
    bad = copy.deepcopy(ref)
    bad['hashes']['render_rects'] = '0' * 16
    e = q.eval_vkqual(text, None, lvp, 'smoke', ref=bad)
    fx.check('A13 one scene hash differs from its reference', e['status'] == 'regression' and
             not e['reference']['match'], 'regression', e['problems'])
    return s2


def drm_base(features):
    return {'tool': 'drmparams', 'driver': 'aurora', 'version': [1, 0, 0], 'date': '0', 'features': f'{features:#018x}',
            'feature_bits': [], 'gpu_generation': 17, 'gpu_variant': 'C', 'gpu_revision': '0x11',
            'chip_id': '0x6050', 'num_dies': 1, 'num_clusters_total': 10, 'num_cores_per_cluster': 4,
            'clusters_with_cores': 10, 'cores_enabled': 40, 'max_frequency_khz': 1600000, 'vm_start': '0x4000',
            'vm_end': '0x7fffffffc000', 'vm_kernel_min_size': 1 << 32, 'max_commands_per_submission': 64,
            'max_attachments': 16, 'command_timestamp_frequency_hz': 24000000, 'usc_generation': 17,
            'gpu_hal_generation': 300, 'memory_limit': 1 << 37, 'client_memory_limit': 1 << 36,
            'max_mesh_workgroups': 0}


def group_b(q, fx):
    f58 = 0x3FFF7FCF & ~0x30
    assert not f58 & (1 << 15)          # the added-bit case below needs a bit that 58 does not set
    r58 = drm_base(f58)
    cases = [
        ('B1 drmparams 79 = 58 + bits 4,5', drm_base(f58 | 0x30), r58, '79', 'pass'),
        ('B1 drmparams 79 without bits 4,5', drm_base(f58), r58, '79', 'regression'),
        ('B1 drmparams 79 also sets bit 15 (RENDER_RAY_QUERY)', drm_base(f58 | 0x30 | 1 << 15), r58, '79', 'regression'),
        ('B1 drmparams 79 max_attachments changed', dict(drm_base(f58 | 0x30), max_attachments=8), r58, '79',
         'regression'),
        ('B1 drmparams 79 driver version 1.1.0', dict(drm_base(f58 | 0x30), version=[1, 1, 0]), r58, '79',
         'regression'),
        ('B1 drmparams 58 repeat', drm_base(f58), r58, '58', 'pass'),
        ('B1 drmparams on another GPU', dict(drm_base(f58), chip_id='0x6041'), None, '58', 'regression'),
        ('B1 drmparams ioctl error', {'tool': 'drmparams', 'error': 'open', 'strerror': 'x'}, None, '58', 'unavailable'),
    ]
    for name, cur, ref, b, want in cases:
        e = q.eval_drmparams(cur, ref, b, '58' if ref else None)
        fx.check(name, e['status'] == want, want, e['problems'][:2])
    e = q.eval_drmparams(drm_base(f58 | 0x30), None, '58')
    fx.check('B1 drmparams 58 with bits 4,5 (source mismatch)', e['status'] == 'pass' and e['warnings'],
             'pass with a warning', e['warnings'])

    g = q.ref58()['glmatrix']
    heads = {'native': 'Apple M5 Max (G17C B1)', 'zink': 'zink Vulkan 1.4(Apple M5 Max (G17C B1) (AURORA_BOREALIS))'}

    def synth(kind, mutate=None, renderer=None, drop=None):
        sc = copy.deepcopy(g[kind]['scenes'])
        if mutate:
            mutate(sc)
        lines = [json.dumps({'glmatrix': '1.0', 'renderer': renderer or heads[kind]})]
        lines += [json.dumps(dict(v, scene=k)) for k, v in sc.items() if k != drop]
        return '\n'.join(lines) + '\n'
    ok_res = {'status': 'ok', 'rc': 1, 'mesa': {}, 'kernel_new_lines': 0}
    first_pass = next(k for k, v in g['native']['scenes'].items() if v['status'] == 'pass' and v.get('sha256'))
    known = next(k for k, v in g['native']['scenes'].items() if v['status'] != 'pass')

    def chg(sc):
        sc[first_pass]['sha256'] = '0' * 64

    def fixed(sc):
        sc[known]['status'] = 'pass'
    for name, text, kind, res, want in [
        ('B2 glmatrix native equal to 58', synth('native'), 'native', ok_res, 'pass'),
        ('B2 glmatrix zink equal to 58', synth('zink'), 'zink', dict(ok_res, rc=0), 'pass'),
        (f'B2 glmatrix {first_pass} image changed', synth('native', chg), 'native', ok_res, 'regression'),
        (f'B2 glmatrix {first_pass} missing', synth('native', drop=first_pass), 'native', ok_res, 'regression'),
        ('B2 glmatrix on llvmpipe claimed as native', synth('native', renderer='llvmpipe (LLVM 23)'), 'native', ok_res,
         'regression'),
        ('B2 glmatrix native output claimed as zink', synth('native'), 'zink', ok_res, 'regression'),
        ('B2 glmatrix crashed (rc -11)', synth('native'), 'native', dict(ok_res, rc=-11), 'regression'),
    ]:
        e = q.eval_glmatrix(text, res, kind, g[kind])
        fx.check(name, e['status'] == want, want, e['problems'][:2] or f'known {len(e["known_failures"])}')
    e = q.eval_glmatrix(synth('native', fixed), ok_res, 'native', g['native'])
    fx.check(f'B2 glmatrix known failure {known} now passes', e['status'] == 'pass' and e['warnings'],
             'pass with a warning', e['warnings'])

    apps = q.ref58()['apps']
    cfg = 'blender:sys:vulkan'
    proof = q.LAB / 'runs' / apps[cfg]['example_runs'][0] / 'proof.png'
    dig = q.pixel_digest(proof)
    good = {'status': 'ok', 'verdict': 'ok', 'blender': {'digest': apps[cfg]['blender_digest_16'][0] + 'f' * 48},
            'mapping': {'vulkan': {'mapped': True, 'other': [], 'want': '/usr/lib/libvulkan_asahi.so'}}}
    e = q.eval_app(good, apps[cfg], dig, uses=('vulkan',))
    fx.check('B3 Blender 58 proof image against the 58 set', e['status'] == 'pass', 'pass', dig)
    q.lab_path()
    import png
    w, h, px = png.read(proof)[:3]
    px = bytearray(px)
    px[len(px) // 2] ^= 1
    import hashlib
    d2 = hashlib.sha256(b'%dx%d:' % (w, h) + bytes(px)).hexdigest()[:16]
    e = q.eval_app(good, apps[cfg], d2, uses=('vulkan',))
    fx.check('B3 one pixel channel changed by 1', e['status'] == 'regression', 'regression', e['problems'][:1])
    e = q.eval_app(dict(good, verdict='fail'), apps[cfg], dig, uses=('vulkan',))
    fx.check('B3 flat image or bad result line', e['status'] == 'regression', 'regression', e['problems'][:1])
    e = q.eval_app(dict(good, blender={'digest': '1' * 64}), apps[cfg], dig, uses=('vulkan',))
    fx.check('B3 Blender render digest differs', e['status'] == 'regression', 'regression', e['problems'][:1])
    e = q.eval_app(dict(good, mapping={'vulkan': {'mapped': False, 'other': ['/x/libvulkan_aurora.so'], 'want': 'y'}}),
                   apps[cfg], dig, uses=('vulkan',))
    fx.check('B3 another Vulkan driver loaded', e['status'] == 'regression', 'regression', e['problems'][:2])

    stop = ['aurora 2302600000.gpu: GPU fault at 0x0000001500000000', 'apple-dart 2302f0000.iommu: DART fault',
            'apple-rtkit 2302400000.asc: firmware crashed', 'Kernel panic - not syncing: Fatal exception',
            'watchdog: BUG: soft lockup - CPU#3 stuck for 22s!', 'aurora: job timed out on queue 3',
            '[drm:drm_atomic_helper_wait_for_flip_done] *ERROR* flip_done timed out']
    calm = ['usb 3-1: new high-speed USB device number 4 using xhci-hcd', 'wlan0: associated',
            'audit: type=1130 audit(0.0:1): pid=1 uid=0 msg=unit=foo']
    fx.check('B4 kernel stop lines', all(q.kernel_line_stops(l) for l in stop), 'all 7 stop',
             [l for l in stop if not q.kernel_line_stops(l)])
    fx.check('B4 unrelated kernel lines', not any(q.kernel_line_stops(l) for l in calm), 'none stops',
             [l for l in calm if q.kernel_line_stops(l)])
    fx.check('B4 any error-level kernel line', q.kernel_line_stops('something odd', 3), 'stops')
    pmp = 'apple_pmp 284500000.pmp: RTKit: refused auxiliary buffer request 0080000c00001800'
    fx.check('B4 recurring PMP buffer refusal (not the GPU)', not q.kernel_line_stops(pmp, 3), 'does not stop')
    for l in ('apple_pmp 284500000.pmp: RTKit: firmware crashed', pmp + ' and more',
              'aurora 2302600000.gpu: RTKit: refused auxiliary buffer request 0080000c00001800'):
        fx.check(f'B4 near miss stops: {l[:34]}', q.kernel_line_stops(l, 3), 'stops')
    fx.check('B4 scrub serials and MACs', '<redacted>' in q.scrub('usb 1-1: SerialNumber: ABC123') and
             '<mac>' in q.scrub('wlan0: 00:11:22:aa:bb:cc'), 'scrubbed')

    probe_ok = {'get': 0, 'set_tso': 0, 'get_after': 1}
    mp_ok, mp_ctl = {'violations': 0, 'samples': 10 ** 8}, {'violations': 6 * 10 ** 7, 'samples': 3 * 10 ** 8}
    for name, args, want in [
        ('B5 TSO on, litmus clean, control reorders', (probe_ok, mp_ok, mp_ctl), 'pass'),
        ('B5 reorderings with TSO', (probe_ok, dict(mp_ok, violations=3), mp_ctl), 'regression'),
        ('B5 control without reorderings', (probe_ok, mp_ok, dict(mp_ctl, violations=0)), 'regression'),
        ('B5 PR_SET_MEM_MODEL refused', ({'get': -1, 'set_tso': -1, 'get_after': -1}, mp_ok, mp_ctl), 'regression'),
        ('B5 litmus without output', (probe_ok, q.parse_mp(b'short'), mp_ctl), 'regression'),
    ]:
        e = q.eval_tso(*args)
        fx.check(name, e['status'] == want, want, e['problems'][:1])
    fx.check('B5 litmus output parsing', q.parse_mp(b'banner\n' + (5).to_bytes(8, 'little') + (9).to_bytes(8, 'little'))
             == {'violations': 5, 'samples': 9}, 'last 16 bytes')

    P = {'status': 'pass'}
    for name, steps, want in [
        ('B6 all pass', {'S0': P, 'S2-sys': P, 'S7': P}, ('pass', None)),
        ('B6 regression', {'S0': P, 'S2-sys': {'status': 'regression'}, 'S7': P}, ('regression', None)),
        ('B6 timeout beats regression', {'S2-sys': {'status': 'regression'}, 'S3-zink': {'status': 'safety-stop',
         'safety_kind': 'timeout'}}, ('safety-stop', 'timeout')),
        ('B6 kernel line found after the fact', {'S2-sys': P, 'S7': {'status': 'regression'}}, ('safety-stop', 'kernel')),
        ('B6 d14 refused', {'S2-sys': P, 'S2-d14': {'status': 'refused'}, 'S7': P}, ('unavailable', None)),
        ('B6 79 without a 58 record', {'S2-sys': {'status': 'no-reference'}, 'S7': P}, ('incomplete', None)),
        ('B6 nothing ran', {}, ('incomplete', None)),
    ]:
        got = q.verdict_of(steps)
        fx.check(name, got == want, f'{want[0]}', got)


def fake_sys(root, real_params, coresize, driver='aurora'):
    dev = root / 'devices/gpu'
    (dev / 'of_node').mkdir(parents=True)
    (dev / 'of_node/compatible').write_bytes(b'apple,agx-g17c\0apple,agx-g17s\0')
    drv = root / 'bus/platform/drivers' / driver
    drv.mkdir(parents=True)
    os.symlink(drv, dev / 'driver')
    node = root / 'class/drm/renderD128'
    node.mkdir(parents=True)
    os.symlink(dev, node / 'device')
    pd = root / 'module/aurora/parameters'
    pd.mkdir(parents=True)
    for n in real_params:
        (pd / n).write_text('')
    (root / 'module/aurora/coresize').write_text(coresize + '\n')
    return root


def group_c(q, fx, tmp):
    sys.path.insert(0, str(q.ROOT))
    import probe
    pins = q.load_pins()
    params = sorted(p.name for p in Path('/sys/module/aurora/parameters').iterdir())
    core = Path('/sys/module/aurora/coresize').read_text().strip()
    r79 = pins['kernels']['79']['release']
    r58 = pins['kernels']['58']['release']

    def run(name, want, **kw):
        out, code = probe.run(pins if 'pins' not in kw else kw.pop('pins'), **kw)
        fx.check(name, code == want, f'exit {want}', f'exit {code} {out.get("failed")} {out.get("runtime", {}).get("status")}')
        return out
    out = run('C1 probe on this machine', 0) if os.uname().release == r58 else None
    if out is not None:
        fx.check('C1 runtime label on 58', out['runtime']['status'] == 'reference', 'reference', out['runtime']['status'])
    blob79 = (Path('/usr/lib/modules') / pins['kernels']['79']['module']).read_bytes()
    params79 = [n for n in params if b'\0' + n.encode() + b'\0' in blob79 or b'\0' + n.encode() in blob79]
    s_ok = fake_sys(tmp / 'sys-ok', params, core)
    s79 = fake_sys(tmp / 'sys-79', params79, core)      # what the 79 module exports of 58's set (79 drops 20)
    s_none = tmp / 'sys-none'
    (s_none / 'class/drm').mkdir(parents=True)
    s_drm = fake_sys(tmp / 'sys-drm-aurora', params, core, driver='drm_aurora')
    ev = tmp / 'evid-empty'
    ev.mkdir()
    run('C2 no Apple AGX render node', 2, sysroot=s_none, release=r58, evidence=ev)
    run('C3 render node bound to drm_aurora', 1, sysroot=s_drm, release=r58, evidence=ev)
    run('C4 kernel 80 (not pinned)', 2, sysroot=s_ok, release='7.3.0-1-80-ARCH', evidence=ev)
    bad = copy.deepcopy(pins)
    bad['userspace']['files']['/usr/lib/libvulkan.so.1'] = '0' * 64
    run('C5 loader differs from the pin', 1, pins=bad, sysroot=s_ok, release=r58, evidence=ev)
    s_extra = fake_sys(tmp / 'sys-extra', params + ['not_a_real_param'], core)
    run('C6 loaded module exports an unknown parameter', 1, sysroot=s_extra, release=r58, evidence=ev)
    run('C6b the 58 module running under the 79 release name', 1, sysroot=s_ok, release=r79, evidence=ev)
    fx.check('C6b build 79 drops exported parameters', len(params) - len(params79) == 20, '20 fewer',
             f'{len(params)} -> {len(params79)}')
    out = run('C7 build 79, static pins only', 0, sysroot=s79, release=r79, evidence=ev)
    fx.check('C7 untested-hardware label', out['runtime']['status'] == 'untested' and out['hardware_tested'] is False,
             'untested, hardware_tested false', out['runtime'].get('label'))
    fp = q.fingerprint(pins)

    def evid(name, **v):
        d = tmp / name / 'r1'
        d.mkdir(parents=True)
        base = dict(release=r79, userspace=fp, gpu=True, finished='2026-12-21T15:00:00', subset='smoke', steps=11,
                    passed=11, verdict='pass')
        (d / 'verdict.json').write_text(json.dumps(dict(base, **v)))
        return d.parent
    run('C8 79 smoke run failed', 1, sysroot=s79, release=r79, evidence=evid('e-fail', verdict='regression'))
    out = run('C9 legacy smoke summary only', 0, sysroot=s79, release=r79, evidence=evid('e-pass'))
    fx.check('C9 no complete scope or steps', out['runtime']['status'] == 'untested', 'untested',
             out['runtime']['status'])
    out = run('C10 failed s2-d14 case only', 0, sysroot=s79, release=r79,
              evidence=evid('e-d14', subset='s2-d14', verdict='regression'))
    fx.check('C10 private driver does not decide the build', out['runtime']['status'] == 'untested', 'untested',
             out['runtime']['status'])
    run('C11 thermal stop only', 0, sysroot=s79, release=r79,
        evidence=evid('e-therm', verdict='safety-stop', safety_kind='thermal'))
    run('C12 kernel-line stop', 1, sysroot=s79, release=r79,
        evidence=evid('e-kern', verdict='safety-stop', safety_kind='kernel'))
    run('C13 CPU dry run is not a GPU result', 0, sysroot=s79, release=r79,
        evidence=evid('e-soft', gpu=False, verdict='regression'))


def group_d(q, fx, tmp):
    import uapi_abi as u
    h58 = q.ROOT / 'evidence/pins/uapi/asahi_drm.h@58-84734bd0'
    h79 = q.ROOT / 'vk/uapi/asahi_drm.h'
    text = h79.read_text()
    d79 = u.dump(str(h79))

    def mut(name, a, b):
        assert a in text, a
        p = tmp / name
        p.write_text(text.replace(a, b, 1))
        return u.dump(str(p))
    r = u.compare(d79, d79)
    fx.check('D1 79 header against itself', r['verdict'] == 'identical', 'identical', r['verdict'])
    r = u.compare(u.dump(str(h58)), d79)
    fx.check('D2 58 header used with the 79 kernel', r['verdict'] == 'compatible', 'compatible',
             f'{len(r["kernel_adds"])} additions')
    r = u.compare(mut('wide.h', '__u32 max_attachments;', '__u64 max_attachments;'), d79)
    fx.check('D3 a field widened', r['verdict'] == 'breaking', 'breaking', r['breaking'][:2])
    r = u.compare(mut('renum.h', 'DRM_ASAHI_GET_PARAMS = 0,', 'DRM_ASAHI_GET_PARAMS = 0,\n\tDRM_ASAHI_NEW_FIRST,'), d79)
    fx.check('D4 ioctl numbers shifted', r['verdict'] == 'breaking', 'breaking', r['breaking'][:2])
    r = u.compare(mut('bit.h', 'DRM_ASAHI_FEATURE_FRAGMENT_DEPENDENCY_COMPUTE = (1UL) << 7',
                      'DRM_ASAHI_FEATURE_FRAGMENT_DEPENDENCY_COMPUTE = (1UL) << 9'), d79)
    fx.check('D5 a feature bit moved onto another', r['verdict'] == 'breaking', 'breaking', r['breaking'][:2])


def group_e(q, ctx, fx):
    sub = 'copies,stencil_export,depth_clamp,varyings_16'
    s = q.run_glmatrix(ctx, 'E1-glmatrix-lavapipe', 'soft', scenes=sub)
    fx.check('E1 glmatrix subset on Zink/lavapipe', s['status'] == 'pass' and len(s['scenes']) == 4, 'pass, 4 scenes',
             s['problems'] or s.get('renderer'))
    s = q.run_glmatrix(ctx, 'E2-glmatrix-corrupt', 'soft', scenes=sub, corrupt=True)
    fx.check('E2 glmatrix --corrupt control', s['status'] == 'regression', 'regression', s['problems'][:2])


def group_g(q, fx, tmp):
    pins = q.load_pins()
    g = q.d14_guard(pins, env={})
    fx.check('G1 d14 guard on the pinned library', g['ok'], 'ok', g['problems'] or g['so_sha256'][:16])
    g = q.d14_guard(pins, env={'VK_ICD_FILENAMES': '/x', 'HOME': '/h'})
    fx.check('G2 an override variable is set', not g['ok'] and 'override' in str(g['problems']), 'refused',
             g['problems'])
    g = q.d14_guard(pins, env={}, release='7.3.0-1-80-ARCH')
    fx.check('G3 another kernel release', not g['ok'] and 'not a pinned build' in str(g['problems']), 'refused',
             g['problems'][:1])
    d = tmp / 'fake-d14'
    d.mkdir(mode=0o700)
    so = d / 'libvulkan_asahi.so'
    so.write_bytes(b'git-53d0ae50e0' + b'\0' * 100)
    so.chmod(0o400)
    g = q.d14_guard(pins, env={}, so=so, dirp=d, write_icd=False)
    fx.check('G4 a different library at mode 0400', not g['ok'] and 'size' in str(g['problems']), 'refused',
             [p for p in g['problems'] if 'library' in p])
    so.chmod(0o644)
    g = q.d14_guard(pins, env={}, so=so, dirp=d, write_icd=False)
    fx.check('G5 library mode 0644', not g['ok'] and 'mode 0644' in str(g['problems']), 'refused',
             [p for p in g['problems'] if 'mode' in p])
    ln = tmp / 'link-d14'
    ln.mkdir(mode=0o700)
    os.symlink(q.D14_SO, ln / 'libvulkan_asahi.so')
    g = q.d14_guard(pins, env={}, so=ln / 'libvulkan_asahi.so', dirp=ln, write_icd=False)
    fx.check('G6 a symlink to the real library', not g['ok'] and 'symlink' in str(g['problems']), 'refused',
             [p for p in g['problems'] if 'symlink' in p])
    d.chmod(0o750)
    g = q.d14_guard(pins, env={}, so=so, dirp=d, write_icd=False)
    fx.check('G7 directory open to the group', not g['ok'] and 'allows group' in str(g['problems']), 'refused',
             [p for p in g['problems'] if 'directory' in p])


def group_h(q, fx):
    for sub in q.PLANS:
        b = q.plan_bound(q.PLANS[sub])
        fx.check(f'H1 plan {sub} bound', 30 < b < 600, 'between 30 and 600 s', f'{b} s')
    soon = time.strftime('%H:%M:%S', time.localtime(time.time() + 30))
    with contextlib.redirect_stdout(io.StringIO()) as o:
        c1 = q.cmd_gpu(['s2-d14', '--until', soon])
        c2 = q.cmd_gpu(['s2-d14'])
        c3 = q.cmd_gpu(['bogus', '--until', soon])
    fx.check('H2 slot too short for the plan', c1 == 6, 'exit 6, no lock taken', o.getvalue().splitlines()[0][:100])
    fx.check('H2 no --until', c2 == 2, 'exit 2')
    fx.check('H2 unknown subset', c3 == 2, 'exit 2')


def group_i(q, ctx, fx):
    v = q.write_verdict(ctx, 'cpu')
    with contextlib.redirect_stdout(io.StringIO()) as o:
        q.cmd_compare([str(ctx.out)])
    c = json.loads(o.getvalue())
    diff = {k: (r['was'], r['status']) for k, r in c['steps'].items() if r['was'] != r['status']}
    fx.check('I1 compare re-evaluates this run identically', not diff and len(c['steps']) == v['steps'],
             'same status per step', diff or f'{len(c["steps"])} steps')


def main(q, argv):
    record = '--record' in argv
    os.nice(19 - os.nice(0)) if os.nice(0) < 19 else None
    pins = q.load_pins()
    build = q.build_of(pins) or 'none'
    stamp = time.strftime('%Y%m%d-%H%M%S')
    out = q.ROOT / 'evidence' / f'cpu-{stamp}'
    out.mkdir(parents=True)
    ctx = q.Ctx(out, build, pins, soft=True)
    q.lab()
    G = q._LAB['Guard']
    G.soft, G.kernel, G.deadline = True, None, None
    (q.ROOT / 'scratch').mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix='b79g-fx-', dir=str(q.ROOT / 'scratch')))
    fx = Fx()
    t0 = time.monotonic()
    try:
        groups = [('A', lambda: group_a(q, ctx, fx, record)), ('B', lambda: group_b(q, fx)),
                  ('C', lambda: group_c(q, fx, tmp)), ('D', lambda: group_d(q, fx, tmp)),
                  ('E', lambda: group_e(q, ctx, fx)),
                  ('F', lambda: fx.check('F1 tso-probe on this CPU', q.run_tso(ctx, 'F1-tso-probe', with_litmus=False)
                                         ['status'] == 'pass', 'TSO available')),
                  ('G', lambda: group_g(q, fx, tmp)), ('H', lambda: group_h(q, fx)), ('I', lambda: group_i(q, ctx, fx))]
        only = set(argv[argv.index('--groups') + 1]) if '--groups' in argv else None
        for g, fn in groups:
            if only and g not in only:
                continue
            try:
                fn()
            except Exception as e:      # a broken fixture group is a failure, never a skip
                import traceback
                fx.check(f'{g} group raised', False, 'no exception', f'{type(e).__name__}: {e}')
                traceback.print_exc()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    bad = [r['name'] for r in fx.rows if not r['ok']]
    q.dump(out / 'fixtures.json', {'schema': 1, 'build': build, 'release': os.uname().release,
                                   'elapsed_s': round(time.monotonic() - t0, 1), 'fixtures': fx.rows,
                                   'passed': len(fx.rows) - len(bad), 'failed': bad, 'tools': q.tool_hashes()})
    print(f'{len(fx.rows) - len(bad)}/{len(fx.rows)} fixtures as expected in {time.monotonic() - t0:.0f} s; '
          f'evidence {q.tilde(out)}')
    return 1 if bad else 0
